"""One owned, sequential Modbus acquisition worker and read-only snapshots."""
import asyncio
from copy import deepcopy
from datetime import datetime, timezone
import logging
import threading
import time

from pydantic import Field, model_validator
from industrial_simulator.configuration import Model
from industrial_simulator.acquisition.modbus import (
    AcquisitionError, AcquisitionStopped, TransportAcquisitionError,
    attachment_configuration, make_client, read_measurements,
)

log = logging.getLogger(__name__)


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


class RemoteSettings(Model):
    host: str = Field(min_length=1)
    port: int = Field(default=5020, ge=1, le=65535)
    interval: float = Field(default=1.0, gt=0)
    stale_after: float = Field(default=5.0, gt=0)

    @model_validator(mode='after')
    def valid(self):
        if not self.host.strip() or self.host in ('0.0.0.0', '::'):
            raise ValueError('Remote host must be an explicit destination')
        if self.stale_after < self.interval:
            raise ValueError('Remote stale interval must be at least the poll interval')
        return self


def validate_remote(config):
    interfaces = getattr(config, 'interfaces', {})
    if len(interfaces) != 1 or next(iter(interfaces.values())).type != 'modbus_tcp':
        raise ValueError('Remote acquisition requires one Modbus TCP interface')
    interface = next(iter(interfaces.values()))
    if {a.device for a in interface.devices} != set(config.devices):
        raise ValueError('Remote acquisition requires every device attached to the TCP interface')
    if not config.remote_presentation:
        raise ValueError('Remote acquisition requires explicit remote_presentation bindings')


class RemoteRuntime:
    """No equipment engine or protocol listener exists in this runtime.

    A single to_thread call owns the entire client lifetime. Closing shields and
    joins that call rather than cancelling an asyncio wrapper around live I/O.
    Only small snapshot updates hold the mutex; network I/O never holds it.
    """
    cleanup_timeout = 5.0
    interface = None

    def __init__(self, prepared, settings):
        self.prepared, self.settings = prepared, settings
        validate_remote(prepared.config)
        self.interfaces = {}
        self.task = None
        self._worker = None
        self.ready = self.stopping = self.unsafe = False
        self.cleanup_errors = set()
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._running = self._connected = False
        self._revision = self._cursor = 0
        self._started = time.monotonic()
        self._error = None
        interface = next(iter(prepared.config.interfaces.values()))
        self.configurations = {a.device: attachment_configuration(prepared.config, interface, a)
                               for a in interface.devices}
        self._devices = {identity: {'unit_id': cfg.modbus.unit_id, 'successes': 0, 'failures': 0,
                         'last_attempt': None, 'last_success': None, 'success_monotonic': None,
                         'response_ms': None, 'error': None, 'skipped': False, 'readings': {}}
                         for identity, cfg in self.configurations.items()}

    async def open(self, done, *, running=True):
        if self.task and not self.task.done():
            raise RuntimeError('Acquisition worker is still owned')
        self._stop.clear()
        self.stopping = False
        with self._lock:
            self._running = True
            for device in self._devices.values():
                device['error'] = 'Awaiting fresh acquisition'
        self._worker = asyncio.create_task(asyncio.to_thread(self._poll), name='remote-modbus-io')
        async def watch():
            await asyncio.shield(self._worker)
        self.task = asyncio.create_task(watch(), name='remote-modbus-worker')
        self.task.add_done_callback(lambda task: done(self, task))

    async def close(self):
        self.ready = False
        self.stopping = True
        self._stop.set()
        with self._lock:
            self._running = False
        try:
            if self._worker:
                # The I/O future is independent of the supervisor's cancellation.
                # Join actual work, also when the supervisor has already failed.
                await asyncio.wait_for(asyncio.shield(asyncio.gather(self._worker, return_exceptions=True)),
                                       self.cleanup_timeout)
            if self.task:
                await asyncio.gather(self.task, return_exceptions=True)
        except Exception:
            self.unsafe = True
            self.cleanup_errors.add('acquisition')
            raise
        self.cleanup_errors.clear()
        self.unsafe = False

    def _poll(self):
        first = next(iter(self.configurations.values())).modbus
        settings = first.model_copy(update={'host': self.settings.host, 'port': self.settings.port})
        client = make_client(settings)
        identities = list(self.configurations)
        previous_error = None
        try:
            while not self._stop.is_set():
                started = time.monotonic()
                failed = False
                attempted = set()
                for _ in identities:
                    if self._stop.is_set():
                        break
                    identity = identities[self._cursor]
                    attempted.add(identity)
                    self._cursor = (self._cursor + 1) % len(identities)
                    request_started = time.monotonic()
                    with self._lock:
                        self._devices[identity]['last_attempt'] = utc_now()
                        self._devices[identity]['skipped'] = False
                    try:
                        if not client.connected and not client.connect():
                            raise TransportAcquisitionError('Connection failed')
                        if self._stop.is_set():
                            break
                        with self._lock:
                            self._connected = True
                        readings = read_measurements(client, self.configurations[identity], stopped=self._stop.is_set)
                        if self._stop.is_set():
                            break
                        with self._lock:
                            device = self._devices[identity]
                            device.update(readings={r.measurement: r for r in readings},
                                          last_success=readings[0].acquired_at,
                                          success_monotonic=time.monotonic(), error=None,
                                          response_ms=(time.monotonic()-request_started)*1000)
                            device['successes'] += 1
                            self._revision += 1
                            self._error = None
                    except AcquisitionStopped:
                        break
                    except (AcquisitionError, OSError) as exc:
                        failed = True
                        transport_lost = isinstance(exc, (TransportAcquisitionError, OSError)) or not client.connected
                        with self._lock:
                            device = self._devices[identity]
                            device['failures'] += 1
                            device.update(error=str(exc), response_ms=(time.monotonic()-request_started)*1000)
                            self._error = str(exc)
                            if transport_lost:
                                self._connected = False
                                for other_id, other in self._devices.items():
                                    if other_id not in attempted:
                                        other['skipped'] = True
                        if transport_lost:
                            client.close()
                            break
                with self._lock:
                    error = next((d['error'] for d in self._devices.values() if d['error']), None)
                    self._error = error
                if error != previous_error:
                    if error:
                        log.warning('Remote acquisition: %s', error)
                    elif previous_error:
                        log.info('Remote acquisition connected; readings recovering')
                    previous_error = error
                duration = time.monotonic() - started
                self._stop.wait(self.settings.interval if failed or duration >= self.settings.interval
                                else self.settings.interval-duration)
        finally:
            client.close()
            with self._lock:
                self._connected = self._running = False

    def snapshot(self):
        now = time.monotonic()
        with self._lock:
            devices = deepcopy(self._devices)
            running, connected, revision, error = self._running, self._connected, self._revision, self._error
        config = self.prepared.config
        result = {'elapsed': now-self._started, 'running': running, 'revision': revision,
                  'values': {name: None for name in config.measurements}, 'controls': {},
                  'devices': {}, 'value_quality': {name: {'quality': 'unavailable'} for name in config.measurements}}
        for identity, definition in config.devices.items():
            device = devices[identity]
            stamp = device.pop('success_monotonic')
            age = None if stamp is None else max(0, now-stamp)
            available = running and stamp is not None and not device['error'] and age <= self.settings.stale_after
            quality = 'current' if available else 'stale' if stamp is not None else 'unavailable'
            readings = device.pop('readings')
            measurements = {}
            for name, metadata in definition.measurements.items():
                reading = readings.get(name)
                measurements[name] = {'value': reading.value if available and reading else None,
                    'last_value': reading.value if reading else None,
                    'unit': metadata.unit, 'dtype': metadata.dtype, 'quality': quality if reading else 'unavailable',
                    'acquired_at': device['last_success'], 'age': age,
                    'error': device['error'], 'source': {'device': identity, 'measurement': name},
                    'acquisition': device['successes']}
            result['devices'][identity] = {**device, 'name': definition.name, 'available': bool(available),
                                          'quality': quality, 'age': age, 'measurements': measurements}
        for target, binding in config.remote_presentation.items():
            reading = result['devices'][binding.device]['measurements'][binding.measurement]
            result['values'][target] = reading['value']
            result['value_quality'][target] = dict(reading)
        complete = all(d['available'] for d in result['devices'].values())
        status = ('stopped' if not running else 'acquiring' if complete else
                  'connecting' if not any(d['last_attempt'] for d in devices.values()) else
                  'disconnected' if not connected else 'degraded')
        result['acquisition'] = {'host': self.settings.host, 'port': self.settings.port,
            'interval': self.settings.interval, 'stale_after': self.settings.stale_after,
            'connected': connected, 'status': status, 'error': error,
            'successes': sum(d['successes'] for d in devices.values()),
            'failures': sum(d['failures'] for d in devices.values())}
        return result
