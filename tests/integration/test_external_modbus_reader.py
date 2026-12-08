"""Independent synchronous utility reads against the real TCP server."""
import asyncio
from pymodbus.client import ModbusTcpClient
from industrial_simulator.protocols.modbus import ModbusInterface
from read_modbus import load_configuration, read_measurements


async def test_reader_real_tcp(engine, free_port):
    engine.config.modbus.port = free_port
    server = ModbusInterface(engine)
    await server.set_enabled(True)
    def acquire():
        with ModbusTcpClient('127.0.0.1', port=free_port, timeout=1, retries=0) as client:
            assert client.connect()
            return read_measurements(client, load_configuration())
    try:
        readings = await asyncio.to_thread(acquire)
        values = {r.measurement: r for r in readings}
        assert len(values) == 12
        assert values['supply_temperature'].raw == (0x4140, 0)
        assert values['supply_temperature'].value == 12.0
        assert values['compressor_speed'].value == 2900
        assert values['pump_running'].value is True
        assert values['temperature_setpoint'].value == 7.0
    finally:
        await server.set_enabled(False)
