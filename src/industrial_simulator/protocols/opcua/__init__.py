"""In-memory asyncua server; authoritative samples are published, never generated here."""
import asyncio
from datetime import datetime, timedelta, timezone
from asyncua import Server, ua

from industrial_simulator.protocols.base import ProtocolInterface
from industrial_simulator.protocols.opcua_values import scalar_value

class OpcuaInterface(ProtocolInterface):
    def __init__(self, config, devices, snapshot, epoch, readable=None):
        super().__init__(config.enabled, readable)
        self.config, self.devices = config, devices
        self.snapshot, self.epoch = snapshot, epoch
        self.server = None
        self.variables = []
        self.value_errors = {}
        self.lock = asyncio.Lock()
        # Candidate construction happens before the previous runtime is stopped.
        initial = snapshot()
        for attachment in config.devices:
            for mapping in attachment.nodes:
                scalar_value(initial['devices'][attachment.device]['measurements'][mapping.measurement]['value'],
                             devices[attachment.device].measurements[mapping.measurement].dtype)

    @property
    def endpoint(self):
        return f'opc.tcp://{self.config.host}:{self.config.port}{self.config.endpoint_path}'

    def status(self):
        return {'type': 'opcua', 'enabled': self.active, 'desired_enabled': self.desired_enabled,
                'ready': self.ready(), 'error': self.error, 'endpoint': self.endpoint,
                'namespace_uri': self.config.namespace_uri,
                'state': 'failed' if self.error else 'listening' if self.active else 'stopped',
                'devices': [{'device': a.device} for a in self.config.devices],
                'value_errors': self.value_errors.copy()}

    async def start(self):
        async with self.lock:
            if self.active:
                return
            if self.server is not None:
                raise RuntimeError('Previous OPC UA resources require cleanup before restart')
            self.error = None
            self.stopping = False
            server = Server()
            self.server = server
            self.variables = []
            self.value_errors.clear()
            try:
                await server.init()  # No shelf file, historian or persistent database.
                server.set_endpoint(self.endpoint)
                server.set_server_name('Nexus N3 Industrial Simulator')
                server.set_security_policy([ua.SecurityPolicyType.NoSecurity])
                server.set_identity_tokens([ua.AnonymousIdentityToken])
                server.iserver.allow_remote_admin = False
                namespace = await server.register_namespace(self.config.namespace_uri)
                types = {'bool': ua.VariantType.Boolean, 'int': ua.VariantType.Int64, 'float': ua.VariantType.Double}
                snapshot = self.snapshot()
                for attachment in self.config.devices:
                    definition = self.devices[attachment.device]
                    device = await server.nodes.objects.add_object(ua.NodeId(f'device:{attachment.device}', namespace),
                                                                 ua.QualifiedName(attachment.device, namespace))
                    for mapping in attachment.nodes:
                        metadata = definition.measurements[mapping.measurement]
                        reading = snapshot['devices'][attachment.device]['measurements'][mapping.measurement]
                        variant = types[metadata.dtype]
                        initial_value = scalar_value(reading['value'], metadata.dtype)
                        node = await device.add_variable(ua.NodeId(mapping.node_id, namespace),
                                  ua.QualifiedName(mapping.measurement, namespace), ua.Variant(initial_value, variant))
                        units = ua.EUInformation(NamespaceUri='urn:nexus-n3:units', UnitId=0,
                                                DisplayName=ua.LocalizedText(metadata.unit), Description=ua.LocalizedText(metadata.unit))
                        await node.add_property(ua.NodeId(mapping.node_id + '.units', namespace),
                                                ua.QualifiedName('EngineeringUnits', 0), units)
                        await node.write_value(ua.DataValue(ua.Variant(initial_value, variant),
                                               StatusCode_=ua.StatusCode(ua.StatusCodes.BadWaitingForInitialData)))
                        # Variables/properties are read-only to external sessions by default.
                        self.variables.append((attachment.device, mapping.measurement, node, variant))
                await server.start()
                self.active = True
                self.watch(self.publish())
            except BaseException:
                await server.stop()
                self.server = None
                raise

    async def publish(self):
        previous = {}
        while True:
            if self.ready():
                snapshot, epoch = self.snapshot(), self.epoch()
                for device, measurement, node, variant in self.variables:
                    reading = snapshot['devices'][device]['measurements'][measurement]
                    token = (epoch, reading['revision'])
                    if previous.get((device, measurement)) == token:
                        continue
                    key = f'{device}.{measurement}'
                    try:
                        scalar = scalar_value(reading['value'], self.devices[device].measurements[measurement].dtype)
                        payload, status = ua.Variant(scalar, variant), ua.StatusCodes.Good
                        self.value_errors.pop(key, None)
                    except ValueError as exc:
                        # A Null bad-quality value is serializable; keep other readings/interfaces alive.
                        self.value_errors[key] = str(exc)
                        payload, status = ua.Variant(None), ua.StatusCodes.BadOutOfRange
                    value = ua.DataValue(payload,
                        StatusCode_=ua.StatusCode(status),
                        SourceTimestamp=epoch + timedelta(seconds=reading['sampled_at']),
                        ServerTimestamp=datetime.now(timezone.utc))
                    await node.write_value(value)
                    previous[(device, measurement)] = token
            elif previous:
                await self.mark_unavailable()
                previous.clear()
            await asyncio.sleep(self.config.publish_interval)

    async def mark_unavailable(self):
        for _, _, node, _ in self.variables:
            await node.write_value(ua.DataValue(StatusCode_=ua.StatusCode(ua.StatusCodes.BadOutOfService)))

    async def stop(self):
        async with self.lock:
            await self.stop_worker()
            self.active = False
            if self.server is not None:
                try:
                    await self.mark_unavailable()
                except Exception:
                    # Even a failed status write must not prevent socket/session cleanup.
                    pass
                await self.server.stop()
                self.server = None
            self.variables = []
