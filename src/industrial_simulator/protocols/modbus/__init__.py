"""PyModbus TCP adapter over the authoritative engine snapshot."""
import asyncio
import logging
import struct
from pymodbus.constants import ExcCodes
from pymodbus.datastore import ModbusDeviceContext, ModbusServerContext
from pymodbus.server import ModbusTcpServer

log = logging.getLogger(__name__)

def encode(value, mapping):
    if mapping.encoding == 'bool': return [bool(value)]
    raw = value / mapping.scale
    formats = {'uint16': '>H', 'int16': '>h', 'uint32': '>I', 'float32': '>f'}
    data = struct.pack(formats[mapping.encoding], raw if mapping.encoding == 'float32' else round(raw))
    words = list(struct.unpack('>' + 'H'*(len(data)//2), data))
    return words if mapping.word_order == 'big' else words[::-1]

class ReadOnlyContext(ModbusDeviceContext):
    def __init__(self, engine):
        # Override all access paths; no PyModbus datastore offset translation.
        self.engine = engine

    def getValues(self, func_code, address, count=1):
        tables = {2: 'discrete', 3: 'holding', 4: 'input'}
        if func_code not in tables: return ExcCodes.ILLEGAL_FUNCTION
        values = self.engine.values  # one immutable-by-convention revision per request
        registers = {}
        try:
            for m in self.engine.config.modbus.mappings:
                if m.table == tables[func_code]:
                    registers.update({m.address+i: v for i, v in enumerate(encode(values[m.measurement], m))})
            if any(a not in registers for a in range(address, address+count)):
                return ExcCodes.ILLEGAL_ADDRESS
            return [registers[a] for a in range(address, address+count)]
        except (OverflowError, struct.error):
            log.exception('Value exceeds configured Modbus encoding')
            return ExcCodes.DEVICE_FAILURE

    def setValues(self, func_code, address, values):
        return ExcCodes.ILLEGAL_FUNCTION

    async def async_getValues(self, func_code, address, count=1):
        return self.getValues(func_code, address, count)

    async def async_setValues(self, func_code, address, values):
        return self.setValues(func_code, address, values)

class ModbusInterface:
    def __init__(self, engine):
        self.engine = engine
        self.server = None
        self.lock = asyncio.Lock()
        self.connections = 0

    def status(self):
        c = self.engine.config.modbus
        return {'enabled': self.server is not None, 'host': c.host, 'port': c.port,
                'unit_id': c.unit_id, 'connections': self.connections}

    def connected(self, connected):
        self.connections = max(0, self.connections + (1 if connected else -1))

    async def set_enabled(self, enabled):
        async with self.lock:
            if enabled and self.server is None:
                c = self.engine.config.modbus
                context = ModbusServerContext(devices={c.unit_id: ReadOnlyContext(self.engine)}, single=False)
                server = ModbusTcpServer(context, address=(c.host, c.port), trace_connect=self.connected)
                try:
                    await server.serve_forever(background=True)
                except BaseException:
                    await server.shutdown()
                    raise
                self.server = server
                log.info('Modbus TCP listening on %s:%s unit=%s (read only)', c.host, c.port, c.unit_id)
            elif not enabled and self.server is not None:
                await self.server.shutdown()
                self.server = None
                self.connections = 0
                log.info('Modbus TCP stopped')
