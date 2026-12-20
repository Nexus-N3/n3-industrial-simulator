"""Remote runtime contract over real loopback Modbus, without an equipment engine."""
import asyncio
from pathlib import Path
import shutil
import struct
import threading

import httpx
import pytest
import yaml

from industrial_simulator.acquisition import remote as remote_module
from industrial_simulator.acquisition.remote import RemoteSettings
from industrial_simulator.runtime import SimulationManager, LifecycleError
from industrial_simulator.web.app import create_app

ROOT = Path(__file__).resolve().parents[2]


async def until(function, timeout=6):
    async with asyncio.timeout(timeout):
        while not function(): await asyncio.sleep(.02)


@pytest.fixture
async def pair(tmp_path, free_port):
    root = tmp_path/'simulations'; shutil.copytree(ROOT/'simulations', root)
    path = root/'installations/chiller-network/simulation.yaml'
    data = yaml.safe_load(path.read_text()); data['interfaces']['gateway_tcp']['port'] = free_port
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    host = SimulationManager(root, path)
    receiver = SimulationManager(root, path, remote=RemoteSettings(host='127.0.0.1',port=free_port,
                                                                 interval=.05,stale_after=.15))
    try:
        await host.initialize(); await receiver.initialize()
        assert host.phase == receiver.phase == 'running'
        await until(lambda: receiver.healthy)
        yield host, receiver
    finally:
        await receiver.shutdown(); await host.shutdown()
        assert not receiver._owned and not host._owned
        assert receiver.active._worker.done() and receiver.active.task.done()


async def test_real_wire_projection_controls_outage_and_recovery(pair):
    host, receiver = pair
    assert not hasattr(receiver.active, 'engine') and not receiver.active.interfaces
    await host.action('pause')
    before = receiver.active.snapshot()['revision']
    await until(lambda: receiver.active.snapshot()['revision'] >= before+5)
    state = receiver.state()
    assert state['read_only'] and state['source'] == 'remote-modbus'
    for target, binding in host.active.prepared.config.remote_presentation.items():
        expected = host.active.engine.device_values[binding.device][binding.measurement]
        expected = struct.unpack('>f', struct.pack('>f', expected))[0]
        assert state['values'][target] == expected
        reading = state['devices'][binding.device]['measurements'][binding.measurement]
        assert state['value_quality'][target] == reading
        assert reading['acquired_at'] and reading['age'] >= 0 and reading['quality'] == 'current'
    assert state['values']['supply_temperature'] != host.active.engine.values['supply_temperature']
    assert state['values']['supply_temperature'] != state['values']['return_temperature']
    for name in ('pump_running','compressor_running','fault_code','temperature_setpoint','inlet_pressure',
                 'compressor_speed','operating_hours'):
        assert state['values'][name] is None
    assert state['controls'] == {}
    for operation in (lambda: receiver.controls({'setpoint':9}), lambda: receiver.action('reset'),
                      lambda: receiver.action('pause'), lambda: receiver.set_interface('gateway_tcp',False),
                      lambda: receiver.modbus(False), lambda: receiver.select('chiller-modbus')):
        with pytest.raises(LifecycleError): await operation()
    assert receiver.active.prepared.config.id == 'chiller-network'
    await host.controls({'pump_enabled':False}); await host.action('start')
    await until(lambda: receiver.state()['values']['electrical_power'] is not None and
                receiver.state()['values']['electrical_power'] < 1)
    await host.set_interface('gateway_tcp', False)
    await until(lambda: not receiver.healthy)
    await until(lambda: all(not d['available'] for d in receiver.state()['devices'].values()))
    state = receiver.state()
    assert state['acquisition']['failures'] > 0
    assert state['values']['electrical_power'] is None
    assert state['devices']['power_meter']['measurements']['power']['last_value'] is not None
    await host.set_interface('gateway_tcp',True)
    await until(lambda: receiver.healthy)
    await receiver.action('stop')
    assert receiver.active.task.done() and receiver.active._worker.done()
    assert not receiver.healthy
    assert all(v is None for v in receiver.state()['values'].values())
    await receiver.action('start'); await until(lambda: receiver.healthy)
    # Unexpected supervisor cancellation still joins the independently owned I/O.
    receiver.active.task.cancel()
    await until(lambda: receiver.phase == 'failed' and receiver.active._worker.done())
    await receiver.action('stop'); await receiver.action('start')
    await until(lambda: receiver.healthy)


async def test_device_exception_isolated_without_losing_other_instruments(pair):
    host, receiver = pair
    context = host.active.interfaces['gateway_tcp'].server.context
    original = context[14].mappings
    context[14].mappings = []  # Real exception 02 for only the return probe.
    try:
        await until(lambda: receiver.state()['devices']['return_probe']['failures'] > 0)
        state = receiver.state()
        assert state['values']['return_temperature'] is None
        assert all(state['devices'][name]['available'] for name in state['devices'] if name != 'return_probe')
        assert state['values']['supply_temperature'] is not None
    finally:
        context[14].mappings = original
    await until(lambda: receiver.healthy)


async def test_api_configuration_start_absent_and_recovery(tmp_path, free_port, monkeypatch):
    root = tmp_path/'simulations'; shutil.copytree(ROOT/'simulations',root)
    path = root/'installations/chiller-network/simulation.yaml'
    data = yaml.safe_load(path.read_text()); data['interfaces']['gateway_tcp']['port'] = free_port
    path.write_text(yaml.safe_dump(data))
    monkeypatch.setenv('MEASUREMENT_SOURCE','remote-modbus')
    monkeypatch.setenv('REMOTE_MODBUS_HOST','127.0.0.1')
    monkeypatch.setenv('REMOTE_MODBUS_PORT',str(free_port))
    monkeypatch.setenv('REMOTE_POLL_INTERVAL','.05')
    app = create_app(path, root)
    host = SimulationManager(root,path)
    try:
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
                assert app.state.engine is None
                await until(lambda: app.state.manager.state()['acquisition']['failures'] > 0)
                assert (await client.get('/health')).status_code == 503
                assert (await client.get('/api/state')).json()['lifecycle'] == 'running'
                for route,body in [('/api/controls',{'pump_enabled':False}),('/api/modbus',{'enabled':True}),
                    ('/api/interfaces/gateway_tcp',{'enabled':True}),('/api/simulation',{'action':'reset'}),
                    ('/api/simulation',{'action':'pause'})]:
                    assert (await client.post(route,json=body)).status_code == 409
                entries = (await client.get('/api/simulations')).json()['entries']
                assert [e['id'] for e in entries if e['available']] == ['chiller-network']
                await host.initialize(); await until(lambda: app.state.manager.healthy)
                assert (await client.get('/health')).status_code == 200
                await client.post('/api/simulation',json={'action':'stop'})
                assert (await client.get('/health')).json()['status'] == 'stopped'
                assert host.phase == 'running'
                await client.post('/api/simulation',json={'action':'start'})
                await until(lambda: app.state.manager.healthy)
    finally: await host.shutdown()
    assert not app.state.manager._owned


async def test_blocked_unit_fairness_freshness_and_stop_join(pair, monkeypatch):
    host, receiver = pair
    await receiver.action('stop')
    entered, release = threading.Event(), threading.Event()
    original = remote_module.read_measurements
    attempts = []
    def blocking(client, config, **kwargs):
        attempts.append(config.modbus.unit_id)
        if config.modbus.unit_id == 11:
            entered.set()
            release.wait(2)
            if not release.is_set():
                raise remote_module.TransportAcquisitionError('silent unit timeout')
        return original(client, config, **kwargs)
    monkeypatch.setattr(remote_module, 'read_measurements', blocking)
    try:
        await receiver.action('start')
        await until(entered.is_set)
        # ASGI loop and freshness stay responsive while the synchronous request blocks.
        await asyncio.sleep(.2)
        assert all(v is None for v in receiver.state()['values'].values())
        await until(lambda: 14 in attempts, timeout=4)
        assert attempts[:2] == [11,14]
        await until(lambda: receiver.state()['devices']['flow_probe']['available'])
        # Block a subsequent attempt and stop; it must wait for actual worker exit.
        entered.clear()
        await until(entered.is_set)
        stopping = asyncio.create_task(receiver.action('stop'))
        await asyncio.sleep(.05)
        assert not stopping.done()
        count = len(attempts)
        release.set(); await stopping
        assert len(attempts) == count
        assert receiver.active._worker.done()
    finally:
        release.set()
