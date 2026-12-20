"""One active v1 simulation and one owned transition; no task queue or protocol registry."""
import asyncio
from dataclasses import dataclass, field, replace
import hashlib
import logging
from typing import Callable

from industrial_simulator.configuration.catalogue import PreparedSimulation, SimulationCatalogue
from industrial_simulator.engine import Engine
from industrial_simulator.engine.instruments import InstrumentEngine
from industrial_simulator.protocols.opcua import OpcuaInterface
from industrial_simulator.protocols.modbus import ModbusInterface
from industrial_simulator.acquisition.remote import RemoteRuntime, validate_remote

log = logging.getLogger(__name__)


class LifecycleError(RuntimeError):
    def __init__(self, message, status_code=409):
        super().__init__(message)
        self.status_code = status_code


@dataclass(eq=False)
class ActiveRuntime:
    prepared: PreparedSimulation
    engine: Engine = field(init=False)
    interfaces: dict = field(init=False)
    task: asyncio.Task | None = None
    ready: bool = False
    stopping: bool = False
    unsafe: bool = False
    cleanup_timeout: float = 3.0
    cleanup_errors: set = field(default_factory=set)
    interface_failure: Callable = field(default=lambda *args: None)

    def __post_init__(self):
        config = self.prepared.config
        self.engine = InstrumentEngine(config) if hasattr(config, 'devices') else Engine(config)
        self.interfaces = {}
        if hasattr(config, 'interfaces'):
            for identity, definition in config.interfaces.items():
                if definition.type.startswith('modbus'):
                    adapter = ModbusInterface(config=definition,
                        readings=lambda device: self.engine.device_values[device], readable=lambda: self.ready)
                else:
                    adapter = OpcuaInterface(definition, config.devices, self.engine.snapshot,
                                             lambda: self.engine.epoch, readable=lambda: self.ready)
                self.interfaces[identity] = adapter
        else:
            self.interfaces['modbus'] = ModbusInterface(self.engine, readable=lambda: self.ready)
        for identity, adapter in self.interfaces.items():
            adapter.on_failure = lambda error, identity=identity: self.interface_failure(self, identity, error)

    def snapshot(self):
        return self.engine.snapshot()

    @property
    def interface(self):
        return next(iter(self.interfaces.values())) if len(self.interfaces) == 1 else None

    @property
    def desired_enabled(self):
        return self.interface.desired_enabled

    @desired_enabled.setter
    def desired_enabled(self, value):
        self.interface.desired_enabled = value

    async def open(self, done: Callable, *, running=True):
        self.ready = False
        self.engine.running = False
        self.stopping = False
        for adapter in self.interfaces.values():
            await adapter.set_enabled(adapter.desired_enabled)
        for identity, adapter in self.interfaces.items():
            if adapter.desired_enabled and (adapter.error or not adapter.active):
                raise RuntimeError(f'{identity}: {adapter.error or "interface did not start"}')
        self.engine.running = running
        self.task = asyncio.create_task(self.engine.run(), name=f'simulation:{self.prepared.config.id}')
        self.task.add_done_callback(lambda task: done(self, task))

    async def close(self):
        self.ready = False
        self.stopping = True
        self.engine.running = False
        errors = []
        self.unsafe = True
        self.cleanup_errors.clear()
        if self.task and not self.task.done():
            self.task.cancel()
            try:
                await asyncio.wait_for(asyncio.gather(self.task, return_exceptions=True), self.cleanup_timeout)
            except Exception as exc:
                self.cleanup_errors.add('engine')
                errors.append(f'engine shutdown: {str(exc) or type(exc).__name__}')
        elif self.task and not self.task.cancelled():
            self.task.exception()
        for identity, adapter in reversed(list(self.interfaces.items())):
            try:
                await asyncio.wait_for(adapter.set_enabled(False), self.cleanup_timeout)
            except Exception as exc:
                self.cleanup_errors.add(identity)
                errors.append(f'{identity} shutdown: {str(exc) or type(exc).__name__}')
        self.unsafe = bool(errors)
        if errors:
            raise LifecycleError('; '.join(errors), 503)


class SimulationManager:
    def __init__(self, root, initial_path, *, overrides=None, bind_host=None, remote=None):
        self.remote = remote
        if remote and (overrides or bind_host is not None):
            raise ValueError('Remote mode uses REMOTE_MODBUS_HOST/PORT; remove server bind/Modbus overrides')
        self.catalogue = SimulationCatalogue(root)
        self.initial_path = initial_path
        self.overrides = overrides or {}
        self.bind_host = bind_host
        self.active = None
        self.initial = None
        self.generation = 0
        self.sequence = 0
        self.phase = 'empty'
        self.requested_id = None
        self.error = None
        self.busy = False
        self.closing = False
        self._lock = asyncio.Lock()
        self._operation = None
        self._supervisors = set()
        self._owned = set()
        self.on_change = lambda: None
        # Preserve pre-lifespan inspection of the legacy app.state.engine in tests/tools.
        try:
            identity = self.catalogue.identity_for_path(initial_path)
            self.initial = self._build(self._prepare(identity))
        except (ValueError, OSError, ArithmeticError, TypeError) as exc:
            self.error = str(exc)

    def _prepare(self, identity):
        prepared = self.catalogue.resolve(identity)
        config = prepared.config.model_copy(deep=True)
        if self.remote:
            validate_remote(config)
            return prepared
        if hasattr(config, 'interfaces'):
            if self.bind_host is not None:
                for interface in config.interfaces.values():
                    if interface.type != 'modbus_rtu':
                        interface.host = self.bind_host
            if self.overrides:
                if len(config.interfaces) != 1:
                    raise ValueError('Global Modbus overrides are ambiguous for multiple interfaces')
                identity, interface = next(iter(config.interfaces.items()))
                if interface.type != 'modbus_tcp' or len(interface.devices) != 1:
                    raise ValueError('Global Modbus overrides require one TCP listener and one device')
                data = interface.model_dump()
                for key in ('host', 'port'):
                    if key in self.overrides:
                        data[key] = self.overrides[key]
                if 'unit_id' in self.overrides:
                    data['devices'][0]['unit_id'] = self.overrides['unit_id']
                config.interfaces[identity] = type(interface).model_validate(data)
                config.modbus = type(config.modbus).model_validate({**config.modbus.model_dump(), **self.overrides})
            from industrial_simulator.configuration.installation import validate_endpoints
            validate_endpoints(config.interfaces, prepared.path)
            if len(config.interfaces) == 1:
                interface = next(iter(config.interfaces.values()))
                if interface.type == 'modbus_tcp':
                    config.modbus.host = interface.host
        else:
            overrides = ({'host': self.bind_host} if self.bind_host is not None else {}) | self.overrides
            config.modbus = type(config.modbus).model_validate({**config.modbus.model_dump(), **overrides})
        fingerprint = hashlib.sha256(config.model_dump_json().encode() + (prepared.svg or b'')).hexdigest()
        return replace(prepared, config=config, fingerprint=fingerprint)

    def _build(self, prepared):
        runtime = RemoteRuntime(prepared, self.remote) if self.remote else ActiveRuntime(prepared)
        if not self.remote:
            runtime.interface_failure = self._interface_failed
        self._owned.add(runtime)
        return runtime

    @property
    def resources_uncertain(self):
        return any(runtime.unsafe for runtime in self._owned)

    @property
    def healthy(self):
        if self.remote:
            return bool(self.active and self.phase == 'running' and not self.resources_uncertain
                        and self.active.snapshot()['acquisition']['status'] == 'acquiring')
        return self.phase != 'failed' and not self.resources_uncertain and not self.degraded

    @property
    def degraded(self):
        if self.remote:
            return bool(self.active and self.phase == 'running' and
                        self.active.snapshot()['acquisition']['status'] != 'acquiring')
        return bool(self.active and self.phase in ('running', 'paused')
                    and any(a.desired_enabled and a.error for a in self.active.interfaces.values()))

    def _changed(self, *, generation=False):
        if generation:
            self.generation += 1
        self.on_change()

    def state(self):
        self.sequence += 1
        runtime = self.active
        snapshot = runtime.snapshot() if runtime else {
            'elapsed': 0, 'running': False, 'revision': 0, 'values': {}, 'controls': {}}
        interfaces = {key: adapter.status() for key, adapter in runtime.interfaces.items()} if runtime else {}
        status = None
        if runtime and runtime.interface and isinstance(runtime.interface, ModbusInterface):
            candidate = runtime.interface.status()
            if candidate['type'] == 'modbus_tcp' and len(candidate.get('devices', [None])) == 1:
                status = candidate
                if 'devices' in status:
                    status['unit_id'] = status['devices'][0]['unit_id']
        return {**snapshot, 'source': 'remote-modbus' if self.remote else 'local',
                'read_only': bool(self.remote), 'running': snapshot['running'] and self.phase == 'running',
                'active_id': runtime.prepared.config.id if runtime else None,
                'name': runtime.prepared.config.name if runtime else None,
                'generation': self.generation, 'sequence': self.sequence, 'lifecycle': self.phase, 'busy': self.busy,
                'requested_id': self.requested_id, 'error': self.error,
                'resources_uncertain': self.resources_uncertain,
                'stale': self.phase not in ('running', 'paused'), 'modbus': status,
                'interfaces': interfaces, 'degraded': self.degraded}

    def catalogue_snapshot(self):
        snapshot = self.catalogue.snapshot()
        if self.remote:
            for entry in snapshot['entries']:
                if entry['available']:
                    try:
                        self._prepare(entry['id'])
                    except (ValueError, OSError, ArithmeticError, TypeError) as exc:
                        entry.update(available=False, error=str(exc))
        return snapshot

    def check_generation(self, generation):
        if generation is not None and generation != self.generation:
            raise LifecycleError('Obsolete runtime generation; refresh the current simulation')

    def definition(self, generation=None):
        self.check_generation(generation)
        if self.active is None:
            raise LifecycleError('No simulation is active')
        return {**self.active.prepared.config.model_dump(), 'generation': self.generation,
                'fingerprint': self.active.prepared.fingerprint}

    async def initialize(self):
        try:
            self.catalogue.refresh()
            identity = self.catalogue.identity_for_path(self.initial_path)
            await self.select(identity)
        except (ValueError, LifecycleError, OSError) as exc:
            self.phase = 'failed'
            self.error = f'Initial activation failed: {exc}'
            self._changed()
            log.error(self.error)
        finally:
            if self.initial and self.initial is not self.active:
                self._owned.discard(self.initial)
            self.initial = None

    async def _submit(self, operation, generation=None):
        if self.closing:
            raise LifecycleError('Application is shutting down')
        if self.busy or self._lock.locked():
            raise LifecycleError('A lifecycle operation is already in progress')
        expected = self.generation if generation is None else generation
        self.check_generation(expected)
        self.busy = True

        async def run():
            try:
                async with self._lock:
                    self.check_generation(expected)
                    await operation()
            finally:
                self.busy = False
                self._changed()
            return self.state()

        task = asyncio.create_task(run(), name='simulation-transition')
        self._operation = task
        # Retrieve failures even if the requesting HTTP client disappears.
        task.add_done_callback(lambda done: None if done.cancelled() else done.exception())
        return await asyncio.shield(task)

    async def select(self, identity, generation=None):
        return await self._submit(lambda: self._select(identity), generation)

    async def _select(self, identity):
        if self.resources_uncertain:
            raise LifecycleError('Resources may still be open; stop to retry cleanup before selecting', 503)
        try:
            prepared = self._prepare(identity)
        except (ValueError, OSError, ArithmeticError, TypeError) as exc:
            self.error = f'Selection rejected: {exc}'
            raise LifecycleError(self.error, 422) from exc
        old = self.active
        if (old and old.prepared.fingerprint == prepared.fingerprint
                and old.prepared.config.id == identity and self.phase in ('running', 'paused', 'stopped')):
            self.error = None
            self.requested_id = None
            return
        try:
            candidate = self._build(prepared)
        except (ValueError, ArithmeticError, TypeError) as exc:
            self.error = f'Selection preparation failed: {exc}'
            raise LifecycleError(self.error, 422) from exc
        previous_phase = self.phase
        self.requested_id = identity
        self.phase = 'switching' if old else 'loading'
        self.error = None
        self._changed()
        try:
            if old:
                await old.close()
            await candidate.open(self._engine_done)
        except BaseException as exc:
            # Never restore while a candidate socket/task may still own the endpoint.
            failure = f'Activation of {identity} failed: {exc}'
            try:
                await candidate.close()
                self._owned.discard(candidate)
            except Exception as cleanup:
                failure += f'; candidate cleanup failed: {cleanup}'
            if self.resources_uncertain:
                self.phase = 'failed'
            elif old and previous_phase in ('running', 'paused', 'stopped'):
                try:
                    if previous_phase != 'stopped':
                        await old.open(self._engine_done, running=previous_phase == 'running')
                        old.ready = True
                    self.phase = previous_phase
                except Exception as restore:
                    failure += f'; restoration failed: {restore}'
                    self.phase = 'failed'
                    try:
                        await old.close()
                    except Exception as cleanup:
                        failure += f'; restoration cleanup failed: {cleanup}'
            else:
                self.phase = 'failed'
            self.error = failure
            self._changed(generation=True)
            if isinstance(exc, asyncio.CancelledError):
                raise
            raise LifecycleError(failure, 503) from exc
        self.active = candidate
        candidate.ready = True
        self.phase = 'running'
        self.requested_id = None
        self.error = None
        if old:
            self._owned.discard(old)
        self._changed(generation=True)
        log.info('Active simulation %s; generation=%s', identity, self.generation)

    async def action(self, action, generation=None):
        return await self._submit(lambda: self._action(action), generation)

    async def _action(self, action):
        runtime = self.active
        if action == 'stop':
            errors = []
            for owned in list(self._owned):
                try:
                    await owned.close()
                    if owned is not runtime:
                        self._owned.discard(owned)
                except Exception as exc:
                    errors.append(str(exc))
            self.phase = 'failed' if errors else 'stopped' if runtime else 'empty'
            self.error = '; '.join(errors) or None
            if errors:
                raise LifecycleError(self.error, 503)
            return
        if runtime is None:
            raise LifecycleError('Select a simulation first')
        if self.phase == 'failed' or self.resources_uncertain:
            raise LifecycleError('Runtime failed; stop to clean up and select a simulation for recovery', 503)
        if self.remote:
            if action != 'start':
                raise LifecycleError('Remote acquisition supports Start/Stop only; equipment is read-only')
            if self.phase == 'stopped':
                await runtime.open(self._engine_done)
                runtime.ready = True
                self.phase = 'running'
                self.error = None
            return
        if action == 'pause':
            if self.phase == 'running':
                runtime.engine.running = False
                self.phase = 'paused'
        elif action in ('start', 'reset'):
            try:
                if self.phase == 'stopped':
                    # Bind first; a failed start must not reset the retained state.
                    await runtime.open(self._engine_done, running=False)
                if action == 'reset':
                    runtime.engine.reset()
                    self._changed(generation=True)
                runtime.engine.running = True
                runtime.ready = True
                self.phase = 'running'
                self.error = None
            except Exception as exc:
                self.phase = 'failed'
                self.error = f'{action} failed: {exc}'
                try:
                    await runtime.close()
                except Exception as cleanup:
                    self.error += f'; cleanup failed: {cleanup}'
                raise LifecycleError(self.error, 503) from exc
        else:
            raise LifecycleError(f'Unknown action: {action}', 422)

    async def controls(self, changes, generation=None):
        async def update():
            if self.remote:
                raise LifecycleError('Remote acquisition is read-only')
            if self.active is None or self.phase == 'failed':
                raise LifecycleError('No usable simulation is active')
            try:
                self.active.engine.set_controls(changes)
            except ValueError as exc:
                raise LifecycleError(str(exc), 422) from exc
        return await self._submit(update, generation)

    async def modbus(self, enabled, generation=None):
        if self.remote:
            raise LifecycleError('Remote acquisition has no local protocol server')
        runtime = self.active
        choices = [key for key, adapter in runtime.interfaces.items()
                   if isinstance(adapter, ModbusInterface) and getattr(adapter.config, 'type', 'modbus_tcp') == 'modbus_tcp'] if runtime else []
        if len(choices) != 1:
            raise LifecycleError('Modbus action is ambiguous; select an interface ID')
        return await self.set_interface(choices[0], enabled, generation)

    async def set_interface(self, identity, enabled, generation=None):
        async def update():
            if self.remote:
                raise LifecycleError('Remote acquisition has no local protocol server')
            runtime = self.active
            if runtime is None or self.phase == 'failed':
                raise LifecycleError('No usable simulation is active')
            if identity not in runtime.interfaces:
                raise LifecycleError(f'Unknown interface {identity}', 404)
            adapter = runtime.interfaces[identity]
            try:
                if self.phase != 'stopped':
                    # Recover only this interface. Other interfaces and sampling continue.
                    if enabled and adapter.error:
                        await asyncio.wait_for(adapter.stop(), runtime.cleanup_timeout)
                    await asyncio.wait_for(adapter.set_enabled(enabled), runtime.cleanup_timeout)
                adapter.desired_enabled = enabled
                if not enabled:
                    adapter.error = None
                runtime.cleanup_errors.discard(identity)
                runtime.unsafe = bool(runtime.cleanup_errors)
                if self.phase != 'failed':
                    self.error = None
            except Exception as exc:
                adapter.error = f'{identity} interface change failed: {exc}'
                adapter.desired_enabled = enabled
                self.error = adapter.error
                try:
                    await asyncio.wait_for(adapter.stop(), runtime.cleanup_timeout)
                except Exception as cleanup:
                    runtime.cleanup_errors.add(identity)
                    runtime.unsafe = True
                    self.error += f'; cleanup failed: {cleanup}'
                raise LifecycleError(self.error, 503) from exc
        return await self._submit(update, generation)

    def _interface_failed(self, runtime, identity, error):
        if runtime is not self.active or runtime.stopping or self.closing:
            return
        self.error = f'Interface {identity} failed: {error}'
        self._changed()
        adapter = runtime.interfaces[identity]
        async def supervise():
            async with self._lock:
                if runtime is not self.active or runtime.stopping or adapter.error != error:
                    return
                try:
                    await asyncio.wait_for(adapter.stop(), runtime.cleanup_timeout)
                except Exception as exc:
                    runtime.cleanup_errors.add(identity)
                    runtime.unsafe = True
                    self.error = f'{identity} cleanup failed: {exc}'
                self._changed()
        task = asyncio.create_task(supervise(), name='interface-failure-cleanup')
        self._supervisors.add(task)
        task.add_done_callback(self._supervisors.discard)

    def _engine_done(self, runtime, task):
        error = None if task.cancelled() else task.exception()
        if (runtime is not self.active or runtime.task is not task
                or runtime.stopping or self.closing):
            return
        runtime.ready = False
        if not self.remote:
            runtime.engine.running = False
        self.phase = 'failed'
        failure = f'{"Acquisition" if self.remote else "Engine"} failed: {error or "unexpected termination"}'
        self.error = failure
        self._changed(generation=True)
        log.error(self.error)

        async def supervise():
            async with self._lock:
                if runtime is not self.active or runtime.task is not task or runtime.stopping:
                    return
                self.phase = 'failed'
                self.error = failure
                try:
                    await runtime.close()
                except Exception as exc:
                    self.error += f'; cleanup failed: {exc}'
                self._changed()
        supervisor = asyncio.create_task(supervise(), name='simulation-failure-cleanup')
        self._supervisors.add(supervisor)
        supervisor.add_done_callback(self._supervisors.discard)

    async def shutdown(self):
        self.closing = True
        if self._operation and not self._operation.done():
            try:
                await asyncio.wait_for(asyncio.shield(self._operation), 10)
            except asyncio.TimeoutError:
                self._operation.cancel()
                await asyncio.gather(self._operation, return_exceptions=True)
            except Exception:
                pass
        if self._supervisors:
            await asyncio.gather(*self._supervisors, return_exceptions=True)
        errors = []
        for runtime in list(self._owned):
            try:
                await runtime.close()
                self._owned.discard(runtime)
            except Exception as exc:
                errors.append(str(exc))
        self.phase = 'failed' if errors else 'stopped' if self.active else 'empty'
        self.error = '; '.join(errors) or self.error
        self._changed()
        if errors:
            raise LifecycleError(f'Application cleanup failed: {self.error}', 503)
