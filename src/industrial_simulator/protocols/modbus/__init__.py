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
    def __init__(self, engine=None, readable=None, *, mappings=None, values=None):
        self.readable = readable or (lambda: True)
        self.mappings = engine.config.modbus.mappings if mappings is None else mappings
        self.values = values or (lambda: engine.values)

    def getValues(self, func_code, address, count=1):
        if not self.readable(): return ExcCodes.DEVICE_BUSY
        tables = {2: 'discrete', 3: 'holding', 4: 'input'}
        if func_code not in tables: return ExcCodes.ILLEGAL_FUNCTION
        values = self.values()  # Capture one authoritative revision per request.
        registers = {}
        try:
            for m in self.mappings:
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


from pymodbus.server import ModbusSerialServer
from industrial_simulator.protocols.base import ProtocolInterface

class ModbusInterface(ProtocolInterface):
    def __init__(self, engine=None, readable=None, *, config=None, readings=None):
        self.config = config or engine.config.modbus
        super().__init__(self.config.enabled, readable)
        self.engine = engine  # Legacy inspection only, never used in explicit adapter mode.
        self.readings = readings
        self.server = None
        self.lock = asyncio.Lock()
        self.connections = 0
        self._epoch = 0

    def status(self):
        c = self.config
        kind = getattr(c, 'type', 'modbus_tcp')
        result = {'type': kind, 'enabled': self.active, 'desired_enabled': self.desired_enabled,
                  'ready': self.ready(), 'error': self.error,
                  'state': 'failed' if self.error else 'listening' if self.active else 'stopped'}
        if kind == 'modbus_rtu':
            result.update(serial_device=c.serial_device, baudrate=c.baudrate, data_bits=c.data_bits,
                          parity=c.parity, stop_bits=c.stop_bits)
        else:
            result.update(host=c.host, port=c.port, connections=self.connections)
        if hasattr(c, 'devices'):
            result['devices'] = [{'device': a.device, 'unit_id': a.unit_id} for a in c.devices]
        else:
            result['unit_id'] = c.unit_id
        return result

    def connected(self, connected):
        self.connections = max(0, self.connections + (1 if connected else -1))

    async def start(self):
        async with self.lock:
            if self.active:
                return
            if self.server is not None:
                raise RuntimeError('Previous Modbus resources require cleanup before restart')
            c = self.config
            self.stopping = False
            self.error = None
            if hasattr(c, 'devices'):
                devices = {a.unit_id: ReadOnlyContext(readable=self.ready, mappings=a.mappings,
                           values=lambda device=a.device: self.readings(device)) for a in c.devices}
            else:
                devices = {c.unit_id: ReadOnlyContext(self.engine, self.ready)}
            context = ModbusServerContext(devices=devices, single=False)
            self._epoch += 1
            epoch = self._epoch
            def connected(value):
                if self._epoch == epoch:
                    self.connected(value)
            if getattr(c, 'type', 'modbus_tcp') == 'modbus_rtu':
                server = ModbusSerialServer(context, port=c.serial_device, baudrate=c.baudrate,
                         bytesize=c.data_bits, parity=c.parity, stopbits=c.stop_bits, reconnect_delay=0)
            else:
                server = ModbusTcpServer(context, address=(c.host, c.port), trace_connect=connected)
            self.server = server  # Keep ownership even when startup cleanup fails.
            try:
                await server.serve_forever(background=True)
            except BaseException:
                await server.shutdown()
                self.server = None
                self._epoch += 1
                self.connections = 0
                raise
            self.active = True
            async def monitor():
                while True:
                    await asyncio.sleep(.1)
                    transport = server.transport
                    serial_closed = hasattr(transport, 'sync_serial') and (transport.sync_serial is None or not transport.sync_serial.is_open)
                    if self.server is not server or transport is None or serial_closed:
                        raise RuntimeError('Modbus listener/serial transport closed unexpectedly')
            self.watch(monitor())
            log.info('Modbus %s started: %s', getattr(c, 'type', 'tcp'), self.status())

    async def stop(self):
        async with self.lock:
            await self.stop_worker()
            self.active = False
            if self.server is not None:
                await self.server.shutdown()
                self.server = None
            self._epoch += 1
            self.connections = 0
            log.info('Modbus interface stopped')
