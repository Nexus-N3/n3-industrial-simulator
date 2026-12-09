"""Regression cases from the independent integrated review; real protocol clients."""
import asyncio
import shutil
from pathlib import Path

import pytest
import yaml
from asyncua import Client, ua

from industrial_simulator.configuration.catalogue import prepare
from industrial_simulator.runtime import ActiveRuntime, LifecycleError
from test_expanded_protocols import expanded, until, tcp


def change(path, function):
    data = yaml.safe_load(path.read_text())
    function(data)
    path.write_text(yaml.safe_dump(data, sort_keys=False))


@pytest.mark.parametrize('initial', [2900, 2900.0, -(2**63), 2**63-1])
async def test_paused_initial_integer_read_and_subscription(expanded, initial):
    manager, ports = expanded
    change(manager.catalogue.root/'models/chiller/model.yaml',
           lambda d: d['signals']['compressor_speed'].update(initial=initial))
    await manager.select('chiller-opcua')
    await manager.action('pause')
    assert manager.active.engine.elapsed == 0
    assert type(manager.active.engine.values['compressor_speed']) is type(initial)
    async with Client(f'opc.tcp://127.0.0.1:{ports["plc_ua"]}/n3/') as client:
        ns = await client.get_namespace_index('urn:nexus-n3:chiller')
        node = client.get_node(ua.NodeId('plc.compressor_speed', ns))
        reading = await node.read_data_value()
        assert reading.Value.VariantType == ua.VariantType.Int64
        assert type(reading.Value.Value) is int and reading.Value.Value == initial
        updates = asyncio.Queue()
        class Handler:
            def datachange_notification(self, node, value, data):
                updates.put_nowait((value, data.monitored_item.Value.StatusCode))
        subscription = await client.create_subscription(50, Handler())
        try:
            await subscription.subscribe_data_change(node)
            value, status = await asyncio.wait_for(updates.get(), 3)
            assert status.is_good() and type(value) is int and value == initial
        finally:
            await subscription.delete()


@pytest.mark.parametrize('initial', [1.5, -(2**63)-1, 2**63])
async def test_invalid_ua_initial_rejected_before_interruption(expanded, initial):
    manager, ports = expanded
    old, generation = manager.active, manager.generation
    client = await tcp(ports['plc_tcp'])
    try:
        change(manager.catalogue.root/'models/chiller/model.yaml',
               lambda d: d['signals']['compressor_speed'].update(initial=initial))
        with pytest.raises(LifecycleError):
            await manager.select('chiller-opcua')
        assert manager.active is old and manager.generation == generation
        assert manager.phase == 'running' and old.ready and client.connected
        assert not (await client.read_input_registers(0, count=2, device_id=1)).isError()
    finally:
        client.close()


async def test_bounded_instrument_mapping_real_tcp(expanded):
    manager, ports = expanded
    root = manager.catalogue.root
    change(root/'devices/power-meter.yaml',
           lambda d: d['measurements']['power'].update(noise=0., maximum=1.))
    change(root/'mappings/power-meter-modbus.yaml',
           lambda d: d['mappings'][0].update(encoding='uint16', scale=.0001))
    await manager.select('chiller-hybrid')
    await manager.action('pause')
    assert manager.active.engine.values['electrical_power'] == 9.2
    assert manager.active.engine.device_values['power_meter']['power'] == 1.
    client = await tcp(ports['power_tcp'])
    try:
        assert (await client.read_input_registers(0, count=1, device_id=2)).registers == [10000]
    finally:
        client.close()


def add_hybrid_ua(root, *, first=False):
    ua_interface = yaml.safe_load((root/'installations/chiller-opcua/simulation.yaml').read_text())['interfaces']['plc_ua']
    def add(data):
        data['interfaces'] = ({'plc_ua': ua_interface, **data['interfaces']} if first
                              else {**data['interfaces'], 'plc_ua': ua_interface})
    change(root/'installations/chiller-hybrid/simulation.yaml', add)


@pytest.mark.parametrize('bad_value', [2900.5, -(2**63)-1, 2**63])
async def test_later_ua_bad_scalar_is_diagnostic_and_recovers(expanded, bad_value):
    manager, ports = expanded
    add_hybrid_ua(manager.catalogue.root)
    await manager.select('chiller-hybrid')
    await manager.action('pause')
    engine = manager.active.engine
    async with Client(f'opc.tcp://127.0.0.1:{ports["plc_ua"]}/n3/') as client:
        ns = await client.get_namespace_index('urn:nexus-n3:chiller')
        node = client.get_node(ua.NodeId('plc.compressor_speed', ns))
        updates = asyncio.Queue()
        class Handler:
            def datachange_notification(self, node, value, data):
                updates.put_nowait(data.monitored_item.Value)
        sub = await client.create_subscription(50, Handler())
        try:
            await sub.subscribe_data_change(node)
            assert (await asyncio.wait_for(updates.get(), 3)).StatusCode.is_good()
            # Fault injection at the authoritative observation boundary, not a fake UA response.
            engine.device_values['plc']['compressor_speed'] = bad_value
            engine.device_revisions['plc']['compressor_speed'] += 1
            bad = await asyncio.wait_for(updates.get(), 3)
            assert bad.StatusCode.value == ua.StatusCodes.BadOutOfRange
            bad_read = await node.read_data_value(raise_on_bad_status=False)
            assert bad_read.StatusCode.value == ua.StatusCodes.BadOutOfRange
            assert bad_read.Value.Value is None
            assert manager.active.interfaces['plc_ua'].status()['value_errors']['plc.compressor_speed']
            good = client.get_node(ua.NodeId('plc.supply_temperature', ns))
            assert isinstance(await good.read_value(), float)
            connection = await tcp(ports['power_tcp'])
            try:
                assert not (await connection.read_input_registers(0, count=2, device_id=2)).isError()
            finally:
                connection.close()
            assert manager.phase == 'paused' and manager.active.interfaces['plc_ua'].ready()
            engine.device_values['plc']['compressor_speed'] = 3000.0
            engine.device_revisions['plc']['compressor_speed'] += 1
            recovered = await asyncio.wait_for(updates.get(), 3)
            assert recovered.StatusCode.is_good() and recovered.Value.Value == 3000
            assert not manager.active.interfaces['plc_ua'].status()['value_errors']
        finally:
            await sub.delete()


async def test_uncommitted_candidate_ua_never_serves_good_data(expanded, monkeypatch):
    from industrial_simulator.protocols.modbus import ModbusInterface
    manager, ports = expanded
    add_hybrid_ua(manager.catalogue.root, first=True)
    old = manager.active
    suspended, release = asyncio.Event(), asyncio.Event()
    start = ModbusInterface.start
    async def hold_candidate(interface):
        await start(interface)
        if len(interface.config.devices) == 2:
            suspended.set()
            await release.wait()
    monkeypatch.setattr(ModbusInterface, 'start', hold_candidate)
    selection = asyncio.create_task(manager.select('chiller-hybrid'))
    try:
        await asyncio.wait_for(suspended.wait(), 5)
        assert manager.active is old and manager.phase == 'switching'
        async with Client(f'opc.tcp://127.0.0.1:{ports["plc_ua"]}/n3/') as client:
            ns = await client.get_namespace_index('urn:nexus-n3:chiller')
            node = client.get_node(ua.NodeId('plc.compressor_speed', ns))
            for _ in range(3):
                reading = await node.read_data_value(raise_on_bad_status=False)
                assert reading.StatusCode.value == ua.StatusCodes.BadWaitingForInitialData
                await asyncio.sleep(.06)
            updates = asyncio.Queue()
            class Handler:
                def datachange_notification(self, node, value, data):
                    updates.put_nowait(data.monitored_item.Value.StatusCode)
            sub = await client.create_subscription(50, Handler())
            try:
                await sub.subscribe_data_change(node)
                assert not (await asyncio.wait_for(updates.get(), 3)).is_good()
                release.set()
                await selection
                assert (await asyncio.wait_for(updates.get(), 3)).is_good()
                assert (await node.read_data_value()).StatusCode.is_good()
            finally:
                await sub.delete()
    finally:
        release.set()
        await selection


async def test_modbus_later_overflow_is_protocol_diagnostic(expanded):
    manager, ports = expanded
    root = manager.catalogue.root
    change(root/'devices/power-meter.yaml', lambda d:d['measurements']['power'].update(noise=0.))
    change(root/'mappings/power-meter-modbus.yaml', lambda d:d['mappings'][0].update(encoding='uint16', scale=.001))
    await manager.select('chiller-hybrid')
    await manager.action('pause')
    client = await tcp(ports['power_tcp'])
    plc = await tcp(ports['plc_tcp'])
    try:
        assert (await client.read_input_registers(0,count=1,device_id=2)).registers == [9200]
        engine = manager.active.engine
        engine.values['electrical_power'] = 100.
        engine._sample('power_meter', 'power', engine.config.devices['power_meter'].measurements['power'])
        assert (await client.read_input_registers(0,count=1,device_id=2)).exception_code == 4
        assert not (await plc.read_input_registers(0,count=2,device_id=1)).isError()
        engine.values['electrical_power'] = 9.2
        engine._sample('power_meter', 'power', engine.config.devices['power_meter'].measurements['power'])
        assert (await client.read_input_registers(0,count=1,device_id=2)).registers == [9200]
    finally:
        client.close(); plc.close()
