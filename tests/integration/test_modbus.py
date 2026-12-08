import asyncio
import struct
import pytest
from pymodbus.client import AsyncModbusTcpClient
from industrial_simulator.protocols.modbus import ModbusInterface

@pytest.fixture
async def server(engine,free_port):
    engine.config.modbus.port=free_port
    interface=ModbusInterface(engine)
    await interface.set_enabled(True)
    try:yield interface
    finally:await interface.set_enabled(False)

async def client(server):
    c=AsyncModbusTcpClient('127.0.0.1',port=server.engine.config.modbus.port,timeout=.3,retries=0,reconnect_delay=0)
    assert await c.connect()
    return c

async def test_real_tcp_values_and_concurrency(server):
    clients=await asyncio.gather(*(client(server) for _ in range(4)))
    try:
        replies=await asyncio.gather(*(c.read_input_registers(0,count=16,device_id=1) for c in clients))
        for r in replies:
            assert not r.isError()
            assert r.registers[:2]==[0x4140,0]
            assert struct.unpack('>f',struct.pack('>HH',*r.registers[:2]))[0]==12.0
            assert r.registers[12]==2900
        r=await clients[0].read_discrete_inputs(0,count=2,device_id=1)
        assert r.bits[:2]==[True,True]
        r=await clients[0].read_holding_registers(0,count=2,device_id=1)
        assert r.registers==[0x40e0,0]
        server.engine.advance(1)
        r=await clients[0].read_input_registers(0,count=2,device_id=1)
        decoded=struct.unpack('>f',struct.pack('>HH',*r.registers))[0]
        assert decoded==pytest.approx(server.engine.values['supply_temperature'])
    finally:
        for c in clients:c.close()

async def test_reject_all_writes(server):
    c=await client(server);before=server.engine.snapshot()
    try:
        operations=[c.write_register(0,0,device_id=1),c.write_registers(0,[0,0],device_id=1),c.write_coil(0,True,device_id=1),c.write_coils(0,[True,False],device_id=1),c.mask_write_register(address=0,and_mask=0,or_mask=0,device_id=1),c.readwrite_registers(read_address=0,read_count=2,write_address=0,values=[0,0],device_id=1)]
        for op in operations:
            reply=await op
            assert reply.isError() and reply.exception_code==1
        assert server.engine.snapshot()==before
        r=await c.read_input_registers(16,count=1,device_id=1)
        assert r.isError() and r.exception_code==2
    finally:c.close()

async def test_connection_loss_recovery(server):
    c=await client(server)
    await server.set_enabled(False)
    await asyncio.sleep(.05)
    assert not c.connected
    c.close()
    server.engine.advance(2)
    await server.set_enabled(True)
    c=await client(server)
    try:
        r=await c.read_input_registers(0,count=2,device_id=1)
        assert not r.isError()
        assert struct.unpack('>f',struct.pack('>HH',*r.registers))[0]==pytest.approx(server.engine.values['supply_temperature'])
    finally:c.close()

async def test_unit_id_and_atomic_values_with_updates(server):
    c=await client(server)
    async def update():
        for i in range(100):
            # Alternate known binary values with distinct high/low words.
            server.engine.values={**server.engine.values,'supply_temperature':12.5 if i%2 else -123.125}
            await asyncio.sleep(.001)
    task=asyncio.create_task(update())
    try:
        for _ in range(80):
            r=await c.read_input_registers(0,count=2,device_id=1)
            decoded=struct.unpack('>f',struct.pack('>HH',*r.registers))[0]
            assert decoded in (12.0,12.5,-123.125)
    finally:
        await task;c.close()

async def test_configured_unit(engine,free_port):
    engine.config.modbus.port=free_port;engine.config.modbus.unit_id=7
    interface=ModbusInterface(engine);await interface.set_enabled(True)
    c=await client(interface)
    try:
        r=await c.read_input_registers(0,count=2,device_id=7)
        assert r.registers==[0x4140,0]
    finally:c.close();await interface.set_enabled(False)

async def test_busy_port_startup_failure(server,config):
    from industrial_simulator.engine import Engine
    config.modbus.port=server.engine.config.modbus.port
    other=ModbusInterface(Engine(config))
    with pytest.raises(RuntimeError,match='listen'):
        await other.set_enabled(True)
    assert other.server is None
    c=await client(server)
    try:assert not (await c.read_input_registers(0,count=2,device_id=1)).isError()
    finally:c.close()
