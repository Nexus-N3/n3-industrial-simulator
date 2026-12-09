"""Lifecycle orchestration with actual PyModbus listeners and independent clients."""
import asyncio
from pathlib import Path
import shutil

import pytest
from pymodbus.client import AsyncModbusTcpClient

from industrial_simulator.runtime import ActiveRuntime, LifecycleError, SimulationManager

ROOT = Path(__file__).resolve().parents[2]


async def until(predicate):
    async with asyncio.timeout(3):
        while not predicate():
            await asyncio.sleep(.01)


@pytest.fixture
async def manager(tmp_path, free_port):
    root = tmp_path / 'simulations'
    shutil.copytree(ROOT / 'simulations', root)
    manager = SimulationManager(root, root / 'chiller/simulation.yaml',
                                overrides={'port': free_port, 'host': '127.0.0.1'})
    await manager.initialize()
    assert manager.phase == 'running', manager.error
    try:
        yield manager
    finally:
        await manager.shutdown()
    assert all(task.done() for task in [manager._operation] if task)
    assert not manager._owned


async def client(manager):
    port = manager.active.engine.config.modbus.port
    client = AsyncModbusTcpClient('127.0.0.1', port=port, timeout=.5, retries=0, reconnect_delay=0)
    assert await client.connect()
    return client


async def test_initial_activation_and_repeated_real_tcp_switches(manager):
    current = manager.active
    assert current.ready and current.task and not current.task.done()
    before = manager.generation
    await manager.select('water-chiller-01')
    assert manager.active is current and manager.generation == before
    for identity, words in [('test-bench', [0x40a0, 0]), ('water-chiller-01', [0x4140, 0])]*3:
        obsolete = await client(manager)
        old = manager.active
        try:
            state = await manager.select(identity)
            assert state['active_id'] == identity and state['generation'] > before
            assert old.task.done() and old.interface.server is None
            await until(lambda: not obsolete.connected)
            fresh = await client(manager)
            try:
                response = await fresh.read_input_registers(0, count=2, device_id=1)
                assert not response.isError() and response.registers == words
            finally:
                fresh.close()
            assert len(manager._owned) == 1
            before = state['generation']
        finally:
            obsolete.close()


async def test_pause_stop_start_reset_and_interface_intent(manager):
    runtime = manager.active
    connection = await client(manager)
    try:
        await manager.action('pause')
        frozen = runtime.engine.snapshot()
        await asyncio.sleep(.15)
        assert runtime.engine.snapshot() == frozen and connection.connected
        assert not (await connection.read_input_registers(0, count=2, device_id=1)).isError()
        await manager.controls({'setpoint': 9})
        assert runtime.engine.values['temperature_setpoint'] == 9 and not runtime.engine.running
        await manager.action('stop')
        assert manager.phase == 'stopped' and manager.healthy
        await until(lambda: not connection.connected)
        assert runtime.task.done() and runtime.interface.server is None
        elapsed = runtime.engine.elapsed
        await manager.action('start')
        assert runtime.engine.elapsed == elapsed and runtime.engine.controls['setpoint'] == 9
        await until(lambda: runtime.engine.elapsed > elapsed)
        await manager.modbus(False)
        await manager.action('stop')
        await manager.action('start')
        assert not runtime.desired_enabled and runtime.interface.server is None
        generation = manager.generation
        await manager.action('reset')
        assert runtime.engine.elapsed == 0 and runtime.engine.controls['setpoint'] == 7
        assert runtime.engine.running and runtime.interface.server is None
        assert manager.generation > generation
        await manager.modbus(True)
        fresh = await client(manager)
        try:
            assert (await fresh.read_holding_registers(0, count=2, device_id=1)).registers == [0x40e0, 0]
        finally:
            fresh.close()
    finally:
        connection.close()


async def test_invalid_selection_revalidates_without_interrupting(manager):
    runtime, generation = manager.active, manager.generation
    connection = await client(manager)
    path = manager.catalogue.root / 'test-bench/simulation.yaml'
    path.write_text('id: test-bench\nname: Invalid\n')
    try:
        for identity in ['test-bench', '../../outside/simulation.yaml']:
            with pytest.raises(LifecycleError):
                await manager.select(identity)
            assert manager.active is runtime and manager.generation == generation
            assert manager.phase == 'running' and not runtime.task.done() and connection.connected
    finally:
        connection.close()


@pytest.mark.parametrize('previous', ['running', 'paused', 'stopped'])
async def test_candidate_failure_restores_prior_state(manager, monkeypatch, previous):
    runtime = manager.active
    await manager.controls({'setpoint': 9})
    await manager.modbus(False)
    if previous != 'running':
        await manager.action('pause' if previous == 'paused' else 'stop')
    saved = runtime.engine.snapshot()
    rng = runtime.engine.rng.getstate()
    original_open = ActiveRuntime.open
    candidates = []
    async def fail_candidate(self, done, **kwargs):
        await original_open(self, done, **kwargs)
        if self.prepared.config.id == 'test-bench':
            candidates.append(self)
            raise RuntimeError('injected candidate activation failure')
    monkeypatch.setattr(ActiveRuntime, 'open', fail_candidate)
    with pytest.raises(LifecycleError, match='candidate activation failure'):
        await manager.select('test-bench')
    assert manager.active is runtime and manager.phase == previous
    assert runtime.engine.snapshot() == saved and runtime.engine.rng.getstate() == rng
    assert not runtime.desired_enabled and runtime.interface.server is None
    assert candidates[0].task.done() and candidates[0].interface.server is None
    assert len(manager._owned) == 1
    assert manager.healthy and manager.error and manager.generation > 1


async def test_failed_restoration_is_explicit_and_recoverable(manager, monkeypatch):
    original_open = ActiveRuntime.open
    async def fail(self, done, **kwargs):
        if self.prepared.config.id == 'test-bench':
            await original_open(self, done, **kwargs)
            raise RuntimeError('candidate rejected')
        raise RuntimeError('old endpoint could not be restored')
    with monkeypatch.context() as scoped:
        scoped.setattr(ActiveRuntime, 'open', fail)
        with pytest.raises(LifecycleError, match='restoration failed'):
            await manager.select('test-bench')
    assert manager.phase == 'failed' and not manager.healthy
    assert manager.state()['stale'] and not manager.state()['running']
    assert manager.active.interface.server is None and manager.active.task.done()
    await manager.select('water-chiller-01')
    assert manager.phase == 'running'


async def test_failed_candidate_cleanup_blocks_restoration_and_selection(manager, monkeypatch):
    original_open = ActiveRuntime.open
    failures = []
    async def fail(self, done, **kwargs):
        await original_open(self, done, **kwargs)
        if self.prepared.config.id == 'test-bench':
            original_toggle = self.interface.set_enabled
            async def cannot_close(enabled):
                if not enabled:
                    raise RuntimeError('injected close failure')
                await original_toggle(enabled)
            self.interface.set_enabled = cannot_close
            failures.append((self, original_toggle))
            raise RuntimeError('candidate activation failed')
    with monkeypatch.context() as scoped:
        scoped.setattr(ActiveRuntime, 'open', fail)
        with pytest.raises(LifecycleError, match='candidate cleanup failed'):
            await manager.select('test-bench')
    assert manager.phase == 'failed' and manager.resources_uncertain
    assert manager.active.interface.server is None
    with pytest.raises(LifecycleError, match='Resources may still be open'):
        await manager.select('water-chiller-01')
    candidate, toggle = failures[0]
    # Its socket is real but readiness-gated: it cannot serve apparent live data.
    port = candidate.engine.config.modbus.port
    connection = AsyncModbusTcpClient('127.0.0.1', port=port, timeout=.5, retries=0)
    assert await connection.connect()
    try:
        reply = await connection.read_input_registers(0, count=2, device_id=1)
        assert reply.isError() and reply.exception_code == 6
    finally:
        connection.close()
        candidate.interface.set_enabled = toggle
    await manager.action('stop')
    assert not manager.resources_uncertain and len(manager._owned) == 1
    await manager.select('test-bench')
    assert manager.phase == 'running'


async def test_old_cleanup_failure_never_activates_candidate(manager, monkeypatch):
    old = manager.active
    original = old.interface.set_enabled
    async def fail(enabled):
        if not enabled:
            raise RuntimeError('old listener cleanup failed')
        await original(enabled)
    with monkeypatch.context() as scoped:
        scoped.setattr(old.interface, 'set_enabled', fail)
        with pytest.raises(LifecycleError, match='old listener cleanup failed'):
            await manager.select('test-bench')
        assert manager.active is old and manager.phase == 'failed' and manager.resources_uncertain
        assert old.task.done() and old.interface.server is not None
    await manager.action('stop')
    assert old.interface.server is None and not manager.resources_uncertain


async def test_conflicting_operations_and_cancelled_request(manager, monkeypatch):
    entered, release = asyncio.Event(), asyncio.Event()
    original = ActiveRuntime.open
    async def delayed(self, done, **kwargs):
        if self.prepared.config.id == 'test-bench':
            entered.set()
            await release.wait()
        await original(self, done, **kwargs)
    monkeypatch.setattr(ActiveRuntime, 'open', delayed)
    request = asyncio.create_task(manager.select('test-bench'))
    await entered.wait()
    assert manager.state()['active_id'] == 'water-chiller-01' and manager.phase == 'switching'
    for conflict in [manager.select('water-chiller-01'), manager.action('reset'), manager.controls({'setpoint': 9})]:
        with pytest.raises(LifecycleError, match='in progress'):
            await conflict
    request.cancel()
    with pytest.raises(asyncio.CancelledError):
        await request
    assert manager.busy  # The manager-owned transition is still alive.
    release.set()
    await until(lambda: not manager.busy)
    assert manager.active.prepared.config.id == 'test-bench' and manager.phase == 'running'


async def test_stale_generation_and_obsolete_task_callbacks(manager):
    old, generation, task = manager.active, manager.generation, manager.active.task
    await manager.select('test-bench')
    for operation in [manager.controls({'enabled': False}, generation), manager.action('reset', generation),
                      manager.modbus(False, generation), manager.select('water-chiller-01', generation)]:
        with pytest.raises(LifecycleError, match='Obsolete'):
            await operation
    before = manager.phase, manager.generation, manager.error
    manager._engine_done(old, task)
    assert (manager.phase, manager.generation, manager.error) == before
    assert manager.active.engine.controls['enabled'] is True


async def test_engine_failure_closes_real_clients_and_recovers(manager, monkeypatch):
    old = manager.active
    connection = await client(manager)
    def fail(dt):
        raise RuntimeError('injected engine failure')
    monkeypatch.setattr(old.engine, 'advance', fail)
    try:
        await until(lambda: manager.phase == 'failed' and old.interface.server is None)
        await until(lambda: not connection.connected)
        assert old.task.done() and not manager.state()['running'] and manager.state()['stale']
        assert 'injected engine failure' in manager.error and not manager.healthy
        await manager.select('water-chiller-01')
        assert manager.active is not old and manager.healthy
    finally:
        connection.close()


async def test_shutdown_waits_for_in_progress_selection(manager, monkeypatch):
    entered, release = asyncio.Event(), asyncio.Event()
    original = ActiveRuntime.open
    async def delay(self, done, **kwargs):
        if self.prepared.config.id == 'test-bench':
            entered.set()
            await release.wait()
        await original(self, done, **kwargs)
    monkeypatch.setattr(ActiveRuntime, 'open', delay)
    request = asyncio.create_task(manager.select('test-bench'))
    await entered.wait()
    shutdown = asyncio.create_task(manager.shutdown())
    release.set()
    await asyncio.gather(request, shutdown)
    assert manager.active.task.done() and manager.active.interface.server is None and not manager._owned


async def test_real_candidate_bind_failure_restores_old_listener(manager):
    import socket
    import yaml
    old = manager.active
    await manager.action('pause')
    await manager.controls({'setpoint': 9})
    frozen = old.engine.snapshot()
    with socket.socket() as occupied:
        occupied.bind(('127.0.0.1', 0))
        occupied.listen()
        path = manager.catalogue.root / 'test-bench/simulation.yaml'
        data = yaml.safe_load(path.read_text())
        data['modbus']['port'] = occupied.getsockname()[1]
        path.write_text(yaml.safe_dump(data, sort_keys=False))
        manager.overrides.pop('port')
        with pytest.raises(LifecycleError, match='Could not start listen'):
            await manager.select('test-bench')
    assert manager.active is old and manager.phase == 'paused' and old.ready
    assert old.engine.snapshot() == frozen and not manager.resources_uncertain
    connection = await client(manager)
    try:
        reply = await connection.read_holding_registers(0, count=2, device_id=1)
        assert reply.registers == [0x4110, 0]  # 9.0, independently defined IEEE754 words
    finally:
        connection.close()


async def test_cleanup_timeout_is_explicit_and_retryable(manager, monkeypatch):
    old = manager.active
    old.cleanup_timeout = .02
    original = old.interface.set_enabled
    async def blocked(enabled):
        if not enabled:
            await asyncio.Event().wait()
        else:
            await original(enabled)
    with monkeypatch.context() as scoped:
        scoped.setattr(old.interface, 'set_enabled', blocked)
        with pytest.raises(LifecycleError):
            await manager.action('stop')
        assert manager.phase == 'failed' and manager.resources_uncertain and not manager.healthy
        assert 'TimeoutError' in manager.error
        assert old.task.done() and not old.ready
    await manager.action('stop')
    assert manager.phase == 'stopped' and not manager.resources_uncertain


async def test_unexpected_task_cancellation_is_supervised(manager):
    old = manager.active
    old.task.cancel()
    await until(lambda: manager.phase == 'failed' and old.interface.server is None)
    assert not old.engine.running and manager.state()['stale']


async def test_engine_failure_during_interface_change_remains_visible(manager, monkeypatch):
    runtime = manager.active
    entered, release = asyncio.Event(), asyncio.Event()
    original = runtime.interface.set_enabled
    async def delayed(enabled):
        entered.set()
        await release.wait()
        await original(enabled)
    monkeypatch.setattr(runtime.interface, 'set_enabled', delayed)
    operation = asyncio.create_task(manager.modbus(False))
    await entered.wait()
    def fail(dt):
        raise RuntimeError('engine failed during interface change')
    monkeypatch.setattr(runtime.engine, 'advance', fail)
    await until(lambda: manager.phase == 'failed')
    release.set()
    await operation
    await until(lambda: runtime.interface.server is None)
    assert 'engine failed during interface change' in manager.error
    assert manager.phase == 'failed' and not manager.healthy


async def test_candidate_engine_preparation_error_never_interrupts_active(manager, monkeypatch):
    old, generation = manager.active, manager.generation
    original = ActiveRuntime.__post_init__
    def invalid(self):
        if self.prepared.config.id == 'test-bench':
            raise ValueError('initial behaviour could not be evaluated')
        original(self)
    monkeypatch.setattr(ActiveRuntime, '__post_init__', invalid)
    with pytest.raises(LifecycleError, match='preparation failed') as failure:
        await manager.select('test-bench')
    assert failure.value.status_code == 422
    assert manager.active is old and not old.task.done() and old.interface.server is not None
    assert manager.generation == generation and manager.phase == 'running'
