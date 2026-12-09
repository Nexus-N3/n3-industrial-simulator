import asyncio
from pathlib import Path
import shutil
import socket
from datetime import datetime

import pytest
import yaml
from pymodbus.client import AsyncModbusTcpClient, AsyncModbusSerialClient
from asyncua import Client, ua

from industrial_simulator.runtime import SimulationManager, LifecycleError
from virtual_serial import VirtualSerialPair

ROOT=Path(__file__).resolve().parents[2]/'simulations'

def free():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));return sock.getsockname()[1]

@pytest.fixture
async def expanded(tmp_path):
    root=tmp_path/'simulations';shutil.copytree(ROOT,root)
    ports={'plc_tcp':free(),'power_tcp':free(),'plc_ua':free()}
    for name in ['chiller-modbus','chiller-hybrid','chiller-opcua']:
        path=root/f'installations/{name}/simulation.yaml';data=yaml.safe_load(path.read_text())
        for key,interface in data['interfaces'].items():
            if key in ports: interface.update(host='127.0.0.1',port=ports[key])
        path.write_text(yaml.safe_dump(data,sort_keys=False))
    manager=SimulationManager(root,root/'installations/chiller-modbus/simulation.yaml')
    await manager.initialize()
    assert manager.phase=='running',manager.error
    try:yield manager,ports
    finally:await manager.shutdown()
    assert not manager._owned

async def until(function):
    async with asyncio.timeout(5):
        while not function():await asyncio.sleep(.02)

async def tcp(port):
    client=AsyncModbusTcpClient('127.0.0.1',port=port,timeout=.5,retries=0,reconnect_delay=0)
    assert await client.connect();return client

async def test_migrated_wire_compatibility_and_multiple_units(expanded):
    manager,ports=expanded
    await manager.action('pause')
    c=await tcp(ports['plc_tcp'])
    try:
        assert (await c.read_input_registers(0,count=16,device_id=1)).registers==[0x4140,0,0x4170,0,0x4190,0,0x4006,0x6666,0x404c,0xcccd,0x4113,0x3333,2900,0,0,0]
        assert (await c.read_discrete_inputs(0,count=2,device_id=1)).bits[:2]==[True,True]
        assert (await c.read_holding_registers(0,count=2,device_id=1)).registers==[0x40e0,0]
        assert (await c.write_register(0,0,device_id=1)).exception_code==1
        await manager.select('chiller-hybrid')
        await until(lambda:not c.connected)
    finally:c.close()
    c=await tcp(ports['plc_tcp']);power=await tcp(ports['power_tcp'])
    try:
        assert not (await c.read_input_registers(0,count=2,device_id=1)).isError()
        assert not (await c.read_input_registers(0,count=2,device_id=11)).isError()
        assert not (await power.read_input_registers(0,count=2,device_id=2)).isError()
        with pytest.raises(LifecycleError,match='ambiguous'):await manager.modbus(False)
        before=manager.active.engine.elapsed
        await manager.set_interface('plc_tcp',False)
        await until(lambda:not c.connected)
        await asyncio.sleep(.25)
        assert manager.active.engine.elapsed>before
        assert not (await power.read_input_registers(0,count=2,device_id=2)).isError()
        await manager.set_interface('plc_tcp',True)
    finally:c.close();power.close()

async def test_opcua_browse_read_units_subscription_and_read_only(expanded):
    manager,ports=expanded
    await manager.select('chiller-opcua')
    endpoint=f'opc.tcp://127.0.0.1:{ports["plc_ua"]}/n3/'
    async with Client(endpoint) as client:
        ns=await client.get_namespace_index('urn:nexus-n3:chiller')
        obj=client.get_node(ua.NodeId('device:plc',ns))
        assert len(await obj.get_children())==12
        node=client.get_node(ua.NodeId('plc.supply_temperature',ns))
        for _ in range(50):
            value=await node.read_data_value(raise_on_bad_status=False)
            if value.StatusCode.is_good():break
            await asyncio.sleep(.02)
        assert value.StatusCode.is_good() and value.Value.VariantType==ua.VariantType.Double
        assert value.SourceTimestamp is not None
        units=await client.get_node(ua.NodeId('plc.supply_temperature.units',ns)).read_value()
        assert units.DisplayName.Text=='°C'
        with pytest.raises(ua.UaStatusCodeError):await node.write_value(1.,ua.VariantType.Double)
        updates=asyncio.Queue()
        class Handler:
            def datachange_notification(self,node,value,data):updates.put_nowait(value)
        subscription=await client.create_subscription(50,Handler())
        await subscription.subscribe_data_change(node)
        first=await asyncio.wait_for(updates.get(),3)
        await manager.controls({'setpoint':9})
        changed=await asyncio.wait_for(updates.get(),3)
        assert changed!=first
        await subscription.delete()
    await manager.set_interface('plc_ua',False)
    assert manager.active.interfaces['plc_ua'].server is None
    await manager.set_interface('plc_ua',True)
    async with Client(endpoint) as client:
        assert await client.get_namespace_index('urn:nexus-n3:chiller')>0

async def test_real_rtu_three_device_addresses_and_recovery(expanded):
    manager,ports=expanded
    await manager.select('chiller-hybrid')
    with VirtualSerialPair() as pair:
        definition=manager.active.interfaces['instruments_rtu'].config
        definition.serial_device=pair.server
        async def relay():
            while True:
                pair.relay_once(0);await asyncio.sleep(.001)
        task=asyncio.create_task(relay())
        c=AsyncModbusSerialClient(pair.client,baudrate=9600,timeout=.5,retries=0)
        try:
            await manager.set_interface('instruments_rtu',True)
            assert await c.connect()
            for unit in [11,12,13]:
                result=await c.read_input_registers(0,count=2,device_id=unit)
                assert not result.isError() and len(result.registers)==2
                result=await c.write_register(0,0,device_id=unit)
                assert result.isError() and result.exception_code==1
            await manager.set_interface('instruments_rtu',False)
            await manager.set_interface('instruments_rtu',True)
            assert not (await c.read_input_registers(0,count=2,device_id=11)).isError()
        finally:
            c.close();await manager.set_interface('instruments_rtu',False)
            task.cancel();await asyncio.gather(task,return_exceptions=True)

async def test_interface_failure_isolated_and_partial_start_rollback(expanded):
    manager,ports=expanded
    await manager.select('chiller-hybrid')
    adapter=manager.active.interfaces['power_tcp']
    await adapter.server.shutdown() # Actual unexpected listener loss.
    await until(lambda:manager.degraded and adapter.server is None)
    assert manager.phase=='running' and not manager.healthy
    c=await tcp(ports['plc_tcp'])
    try:assert not (await c.read_input_registers(0,count=2,device_id=1)).isError()
    finally:c.close()
    await manager.set_interface('power_tcp',True)
    assert not manager.degraded and manager.healthy
    await adapter.server.shutdown()
    await until(lambda:manager.degraded and adapter.server is None)
    await manager.action('stop')
    assert manager.phase=='stopped' and manager.healthy and not manager.degraded
    await manager.action('start')
    assert manager.healthy and not manager.degraded
    # An enabled missing serial resource must unwind the preceding real TCP listeners.
    await manager.select('chiller-modbus')
    path=manager.catalogue.root/'installations/chiller-hybrid/simulation.yaml'
    data=yaml.safe_load(path.read_text());data['interfaces']['instruments_rtu']['enabled']=True
    data['interfaces']['instruments_rtu']['serial_device']='/does/not/exist'
    path.write_text(yaml.safe_dump(data,sort_keys=False))
    with pytest.raises(LifecycleError):await manager.select('chiller-hybrid')
    assert manager.active.prepared.config.id=='chiller-modbus' and manager.phase=='running'


async def test_independent_opcua_reader_source_times_and_live_disable(expanded):
    from read_opcua import load_configuration, read_measurements
    manager,ports=expanded
    await manager.select('chiller-opcua')
    definition=load_configuration(manager.catalogue.root/'installations/chiller-opcua/simulation.yaml')
    c=Client(definition.endpoint,timeout=1)
    await c.connect()
    try:
        for _ in range(50):
            readings=await read_measurements(c,definition)
            if all(r['status']=='Good' for r in readings):break
            await asyncio.sleep(.02)
        assert len(readings)==12 and all(r['status']=='Good' for r in readings)
        assert {r['measurement']:r for r in readings}['compressor_speed']['variant_type']=='Int64'
        await manager.action('pause')
        first=await read_measurements(c,definition)
        await asyncio.sleep(.15)
        second=await read_measurements(c,definition)
        assert [r['source_timestamp'] for r in first]==[r['source_timestamp'] for r in second]
        await manager.set_interface('plc_ua',False)
        with pytest.raises((OSError,ua.UaError,asyncio.TimeoutError)):
            await read_measurements(c,definition)
    finally:
        await c.disconnect()
    await manager.set_interface('plc_ua',True)
    bad=Client(definition.endpoint,timeout=1);bad.set_user('admin');bad.set_password('admin')
    with pytest.raises((ua.UaError,OSError)):
        await bad.connect()


async def test_rtu_known_raw_values_and_shared_instrument_snapshot(expanded):
    import struct
    manager,ports=expanded
    root=manager.catalogue.root
    for name in ['temperature-probe','pressure-sensor','flow-meter']:
        path=root/f'devices/{name}.yaml';data=yaml.safe_load(path.read_text())
        for m in data['measurements'].values():m['noise']=0.
        path.write_text(yaml.safe_dump(data,sort_keys=False))
    with VirtualSerialPair() as pair:
        path=root/'installations/chiller-hybrid/simulation.yaml';data=yaml.safe_load(path.read_text())
        data['interfaces']['instruments_rtu'].update(enabled=True,serial_device=pair.server)
        path.write_text(yaml.safe_dump(data,sort_keys=False))
        async def relay():
            while True:pair.relay_once(0);await asyncio.sleep(.001)
        relay_task=asyncio.create_task(relay())
        serial=AsyncModbusSerialClient(pair.client,baudrate=9600,timeout=.5,retries=0)
        connection=None
        try:
            await manager.select('chiller-hybrid');await manager.action('pause')
            assert await serial.connect()
            expected={11:[0x4140,0],12:[0x404c,0xcccd],13:[0x4190,0]}
            for unit,words in expected.items():
                result=await serial.read_input_registers(0,count=2,device_id=unit)
                assert result.registers==words
                assert struct.unpack('>f',struct.pack('>HH',*result.registers))[0]>0
            connection=await tcp(ports['plc_tcp'])
            network=await connection.read_input_registers(0,count=2,device_id=11)
            assert network.registers==expected[11]
            assert (await serial.read_input_registers(0,count=2,device_id=99)).isError()
        finally:
            if connection:connection.close()
            serial.close();await manager.set_interface('instruments_rtu',False)
            relay_task.cancel();await asyncio.gather(relay_task,return_exceptions=True)


async def test_real_serial_loss_is_degraded_without_stopping_tcp(expanded,tmp_path):
    manager,ports=expanded
    link=tmp_path/'serial'
    pair=VirtualSerialPair();link.symlink_to(pair.server)
    path=manager.catalogue.root/'installations/chiller-hybrid/simulation.yaml'
    data=yaml.safe_load(path.read_text());data['interfaces']['instruments_rtu'].update(enabled=True,serial_device=str(link))
    path.write_text(yaml.safe_dump(data,sort_keys=False))
    await manager.select('chiller-hybrid')
    adapter=manager.active.interfaces['instruments_rtu']
    pair.close()
    await until(lambda:manager.degraded and adapter.server is None)
    assert manager.phase=='running' and manager.active.interfaces['plc_tcp'].active
    with VirtualSerialPair() as replacement:
        link.unlink();link.symlink_to(replacement.server)
        async def relay():
            while True:replacement.relay_once(0);await asyncio.sleep(.001)
        task=asyncio.create_task(relay())
        c=AsyncModbusSerialClient(replacement.client,baudrate=9600,timeout=.5,retries=0)
        try:
            await manager.set_interface('instruments_rtu',True)
            assert await c.connect()
            assert not (await c.read_input_registers(0,count=2,device_id=11)).isError()
            assert not manager.degraded
        finally:
            c.close();await manager.set_interface('instruments_rtu',False)
            task.cancel();await asyncio.gather(task,return_exceptions=True)


async def test_multiple_opcua_devices_shared_state_and_publication_failure(expanded,monkeypatch):
    import struct
    manager,ports=expanded
    root=manager.catalogue.root
    power_map=root/'mappings/power-opcua.yaml'
    power_map.write_text(yaml.safe_dump({'schema_version':2,'kind':'opcua_mapping','mappings':[{'measurement':'power','node_id':'power_meter.power'}]},sort_keys=False))
    path=root/'installations/chiller-hybrid/simulation.yaml';data=yaml.safe_load(path.read_text())
    ua_interface=yaml.safe_load((root/'installations/chiller-opcua/simulation.yaml').read_text())['interfaces']['plc_ua']
    ua_interface['devices'].append({'device':'power_meter','mappings':'../../mappings/power-opcua.yaml'})
    data['interfaces']['plc_ua']=ua_interface
    path.write_text(yaml.safe_dump(data,sort_keys=False))
    await manager.select('chiller-hybrid');await manager.action('pause')
    adapter=manager.active.interfaces['plc_ua']
    async with Client(f'opc.tcp://127.0.0.1:{ports["plc_ua"]}/n3/') as ua_client:
        namespace=await ua_client.get_namespace_index('urn:nexus-n3:chiller')
        node=ua_client.get_node(ua.NodeId('power_meter.power',namespace))
        for _ in range(50):
            value=await node.read_data_value(raise_on_bad_status=False)
            if value.StatusCode.is_good():break
            await asyncio.sleep(.02)
        c=await tcp(ports['power_tcp'])
        try:
            words=(await c.read_input_registers(0,count=2,device_id=2)).registers
            assert struct.unpack('>f',struct.pack('>HH',*words))[0]==pytest.approx(value.Value.Value)
        finally:c.close()
    async def fail(*args,**kwargs):raise RuntimeError('injected UA publication failure')
    target=next(node for _,name,node,_ in adapter.variables if name=='supply_temperature')
    monkeypatch.setattr(target,'write_value',fail)
    await manager.action('start')
    await until(lambda:manager.degraded and adapter.server is None)
    assert manager.phase=='running' and manager.active.interfaces['power_tcp'].active
    assert 'publication failure' in adapter.error
    await manager.set_interface('plc_ua',True)
    assert not manager.degraded


async def test_external_subscription_monitor_recovers(expanded,capsys):
    from monitor_opcua import monitor
    from read_opcua import load_configuration
    manager,ports=expanded
    await manager.select('chiller-opcua')
    definition=load_configuration(manager.catalogue.root/'installations/chiller-opcua/simulation.yaml')
    task=asyncio.create_task(monitor(definition,.1))
    output,error='', ''
    async def capture_until(predicate):
        nonlocal output,error
        async with asyncio.timeout(8):
            while not predicate():
                if task.done():await task
                await asyncio.sleep(.05)
                captured=capsys.readouterr();output+=captured.out;error+=captured.err
    try:
        await capture_until(lambda:'Good' in output)
        await manager.set_interface('plc_ua',False)
        await capture_until(lambda:'reconnecting' in error)
        await manager.set_interface('plc_ua',True)
        await capture_until(lambda:error.count('Connected')>=2)
        assert 'source=' in output
    finally:
        task.cancel();await asyncio.gather(task,return_exceptions=True)
