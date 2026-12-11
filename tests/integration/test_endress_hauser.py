"""Configuration composition and real independent TCP acquisition of the topology."""
import asyncio
from pathlib import Path
import shutil
import socket
import xml.etree.ElementTree as ET

import pytest
import yaml
from pymodbus.client import ModbusTcpClient

from industrial_simulator.configuration.catalogue import SimulationCatalogue
from industrial_simulator.engine.instruments import InstrumentEngine
from industrial_simulator.runtime import SimulationManager
from read_modbus import load_configuration, read_measurements

ROOT = Path(__file__).resolve().parents[2] / 'simulations'
IDENTITY = 'endress-hauser-topology'
PATH = ROOT / 'installations' / IDENTITY / 'simulation.yaml'


def test_configuration_sampling_totals_and_presentation():
    catalogue = SimulationCatalogue(ROOT)
    entry = next(e for e in catalogue.entries if e['id'] == IDENTITY)
    assert entry['available'] and entry['name'] == 'Endress+Hauser'
    prepared = catalogue.resolve(IDENTITY)
    config = prepared.config
    assert len(config.interfaces) == 6 and len(config.devices) == 21
    assert not config.controls
    assert {i.type for i in config.interfaces.values()} == {'modbus_tcp'}
    assert {a.unit_id for a in config.interfaces['rtu_tcp'].devices} == {11, 12, 13}
    mapped = {(a.device, m.measurement) for i in config.interfaces.values()
              for a in i.devices for m in a.mappings}
    assert mapped == {(d, m) for d, device in config.devices.items() for m in device.measurements}
    assert len(mapped) == 34
    assert not any('plc' in d.lower() for d in config.devices)
    svg = ET.fromstring(prepared.svg)
    text = ' '.join(svg.itertext())
    labels = [element.text for element in svg.findall('{http://www.w3.org/2000/svg}text')]
    for identity, interface in config.interfaces.items():
        assert labels.count(identity) == 1
        assert interface.host not in text
        assert f':{interface.port}' not in text
    for label in ('RH33', 'RSG45', 'HART-TCP Gateway', 'Pulse-TCP Gateway', 'RTU-TCP Gateway',
                  'c/w MUX', 'Industrial', 'Ethernet Switch', 'Edge Device', 'Data Out',
                  'BMS/PLC/SCADA', 'Allen-Bradley', 'CompactLogix L2', 'Heat measurement',
                  'Modbus TCP', 'Modbus RTU', 'Pulses', 'HART', 'JSON'):
        assert label in text
    engine = InstrumentEngine(config)
    initial = engine.snapshot()
    engine.advance(.2)
    assert engine.device_revisions['rh33_water']['flow'] == 1
    assert engine.device_revisions['rh33_supply']['temperature'] == 0
    assert engine.device_revisions['pulse_source']['pulse_count'] == 0
    totals = [k for k,m in config.measurements.items() if m.behaviour.kind == 'counter']
    previous = engine.snapshot()
    for _ in range(100):
        engine.advance(.1)
        current = engine.snapshot()
        for k in totals:
            assert current['values'][k] >= previous['values'][k]
        for d, device in config.devices.items():
            for k, m in device.measurements.items():
                if m.source in totals:
                    assert current['devices'][d]['measurements'][k]['value'] >= previous['devices'][d]['measurements'][k]['value']
        previous = current
    assert all(current['values'][k] > initial['values'][k] for k in totals)
    engine.reset()
    assert engine.snapshot()['values'] == initial['values']
    assert engine.snapshot()['devices'] == initial['devices']


@pytest.fixture
async def topology(tmp_path):
    root = tmp_path / 'simulations'
    shutil.copytree(ROOT, root)
    # Hold all reserved sockets until ports have been assigned, avoiding duplicates.
    sockets = []
    try:
        for path in (root / 'installations').rglob('simulation.yaml'):
            data = yaml.safe_load(path.read_text())
            for interface in data['interfaces'].values():
                if interface['type'] == 'modbus_tcp':
                    sock = socket.socket(); sock.bind(('127.0.0.1', 0)); sockets.append(sock)
                    interface.update(host='127.0.0.1', port=sock.getsockname()[1])
            path.write_text(yaml.safe_dump(data, sort_keys=False))
    finally:
        for sock in sockets: sock.close()
    path = root / 'installations' / IDENTITY / 'simulation.yaml'
    manager = SimulationManager(root, path)
    await manager.initialize()
    try:
        assert manager.phase == 'running', manager.error
        yield manager, path
    finally:
        await manager.shutdown()


def acquire(path, interface, device):
    config = load_configuration(path, interface, device)
    with ModbusTcpClient(config.modbus.host, port=config.modbus.port, timeout=.5, retries=0) as client:
        assert client.connect()
        return read_measurements(client, config)


async def all_readings(manager, path):
    config = manager.active.engine.config
    tasks = [asyncio.to_thread(acquire, path, i, a.device)
             for i, iface in config.interfaces.items() for a in iface.devices]
    result = await asyncio.gather(*tasks)
    return {(i, a.device): readings for (i,a), readings in zip(
        [(i,a) for i,iface in config.interfaces.items() for a in iface.devices], result)}


async def test_external_reads_concurrent_units_sampling_and_lifecycle(topology):
    manager, path = topology
    engine = manager.active.engine
    assert all(i.server is not None for i in manager.active.interfaces.values())
    before = await all_readings(manager, path)
    assert sum(map(len, before.values())) == 34
    # No client polls during this interval; sampling continues in the backend.
    await asyncio.sleep(1.2)
    after = await all_readings(manager, path)
    assert before[('rtu_tcp', 'rtu_instrument_1')][0].value != after[('rtu_tcp', 'rtu_instrument_1')][0].value
    for key in before:
        for old, new in zip(before[key], after[key]):
            if old.measurement in ('energy', 'consumption', 'pulse_count'):
                assert new.value > old.value
    # A persistent TCP client is disconnected, then reconnects after enable.
    pulse = load_configuration(path, 'pulse_tcp', 'pulse_source')
    connection = ModbusTcpClient('127.0.0.1', port=pulse.modbus.port, timeout=.3, retries=0)
    assert await asyncio.to_thread(connection.connect)
    try:
        revision = engine.device_revisions['pulse_source']['pulse_count']
        await manager.set_interface('pulse_tcp', False)
        with socket.socket() as probe:
            assert probe.connect_ex(('127.0.0.1', pulse.modbus.port)) != 0
        for i, iface in engine.config.interfaces.items():
            if i != 'pulse_tcp':
                assert manager.active.interfaces[i].server is not None
                for a in iface.devices:
                    assert await asyncio.to_thread(acquire, path, i, a.device)
        await asyncio.sleep(1.1)
        assert engine.device_revisions['pulse_source']['pulse_count'] > revision
        await manager.set_interface('pulse_tcp', True)
        connection.close()
        assert await asyncio.to_thread(connection.connect)
        readings = await asyncio.to_thread(read_measurements, connection, pulse)
        assert readings[0].value > before[('pulse_tcp', 'pulse_source')][0].value
    finally:
        connection.close()
    await manager.action('pause')
    frozen = await all_readings(manager, path)
    await asyncio.sleep(.2)
    assert [[r.value for r in v] for v in frozen.values()] == [[r.value for r in v] for v in (await all_readings(manager,path)).values()]
    await manager.action('reset')
    assert engine.elapsed == 0
    assert engine.device_values['pulse_source']['pulse_count'] == 10000
    await manager.action('stop')
    assert all(i.server is None for i in manager.active.interfaces.values())
    await manager.action('start')
    assert sum(map(len, (await all_readings(manager,path)).values())) == 34
    for identity in ('chiller-modbus', IDENTITY, 'test-bench', IDENTITY, 'chiller-hybrid', IDENTITY):
        await manager.select(identity)
        assert manager.phase == 'running' and manager.state()['active_id'] == identity
    assert sum(map(len, (await all_readings(manager,path)).values())) == 34
