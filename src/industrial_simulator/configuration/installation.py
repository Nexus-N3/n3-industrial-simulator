"""V2 static composition. No runtime, server or client dependencies."""
from pathlib import Path
from typing import Literal
from pydantic import Field, model_validator
from industrial_simulator.configuration import (Model, Simulation, Control, Measurement, Mapping,
                                               Visualisation, Modbus, Behaviour, validate_encoding)
from industrial_simulator.configuration.yaml_io import read_yaml
from industrial_simulator.measurement_values import initial_values
from industrial_simulator.protocols.opcua_values import scalar_value

class Document(Model):
    schema_version: Literal[2]
    kind: str

class Equipment(Document):
    kind: Literal['equipment']
    interval: float = Field(ge=.01, le=10)
    seed: int
    controls: dict[str, Control]
    signals: dict[str, Measurement]

class Source(Model):
    dtype: Literal['bool', 'int', 'float']
    unit: str = ''

class InstrumentMeasurement(Source):
    label: str
    source: str
    interval: float = Field(gt=0)
    noise: float = Field(default=0, ge=0)
    minimum: float | None = None
    maximum: float | None = None

class DeviceDefinition(Document):
    kind: Literal['device']
    name: str
    aliases: dict[str, str] = Field(default_factory=dict)
    inputs: dict[str, Source] = Field(default_factory=dict)
    measurements: dict[str, InstrumentMeasurement] = Field(default_factory=dict)

class DeviceInstance(Model):
    definition: str
    bindings: dict[str, str] = Field(default_factory=dict)
    seed: int | None = None

class DeviceMeasurement(Source):
    label: str
    source: str
    alias: bool
    interval: float | None
    noise: float = 0
    minimum: float | None = None
    maximum: float | None = None

class Device(Model):
    name: str
    seed: int | None = None
    measurements: dict[str, DeviceMeasurement]

class NodeMapping(Model):
    measurement: str
    node_id: str = Field(min_length=1)

class ModbusMap(Document):
    kind: Literal['modbus_mapping']
    mappings: list[Mapping] = Field(min_length=1)

class NodeMap(Document):
    kind: Literal['opcua_mapping']
    mappings: list[NodeMapping] = Field(min_length=1)

class Attachment(Model):
    device: str
    unit_id: int | None = Field(default=None, ge=1, le=247)
    mappings: str

class Interface(Model):
    type: Literal['modbus_tcp', 'modbus_rtu', 'opcua']
    enabled: bool = True
    host: str = '127.0.0.1'
    port: int = Field(default=5020, ge=1, le=65535)
    serial_device: str | None = None
    baudrate: int = Field(default=9600, ge=300, le=115200)
    data_bits: Literal[7, 8] = 8
    parity: Literal['N', 'E', 'O'] = 'N'
    stop_bits: Literal[1, 2] = 1
    namespace_uri: str = 'urn:nexus-n3:industrial-simulator'
    endpoint_path: str = '/n3/'
    publish_interval: float = Field(default=.05, ge=.01, le=10)

    @model_validator(mode='after')
    def valid(self):
        if self.type == 'modbus_rtu' and not self.serial_device:
            raise ValueError('RTU requires serial_device')
        if self.type != 'modbus_rtu' and self.serial_device is not None:
            raise ValueError('serial_device only applies to RTU')
        if self.type == 'opcua' and (not self.namespace_uri or not self.endpoint_path.startswith('/')):
            raise ValueError('OPC UA requires namespace_uri and an absolute endpoint_path')
        return self

class InterfaceDefinition(Interface):
    devices: list[Attachment] = Field(min_length=1)

class ResolvedAttachment(Model):
    device: str
    unit_id: int | None = None
    mappings: list[Mapping] = Field(default_factory=list)
    nodes: list[NodeMapping] = Field(default_factory=list)

class ResolvedInterface(Interface):
    devices: list[ResolvedAttachment]

class RemoteBinding(Model):
    device: str
    measurement: str


class Installation(Document):
    kind: Literal['installation']
    id: str = Field(min_length=1)
    name: str
    description: str
    model: str
    devices: dict[str, DeviceInstance] = Field(min_length=1)
    interfaces: dict[str, InterfaceDefinition] = Field(min_length=1)
    presentation: str | None = None
    remote_presentation: dict[str, RemoteBinding] = Field(default_factory=dict)

class Presentation(Document, Visualisation):
    kind: Literal['presentation']

class ResolvedInstallation(Simulation):
    schema_version: Literal[2] = 2
    devices: dict[str, Device]
    interfaces: dict[str, ResolvedInterface]
    remote_presentation: dict[str, RemoteBinding] = Field(default_factory=dict)


def contained(path, root):
    path = Path(path).resolve()
    if not path.is_relative_to(Path(root).resolve()):
        raise ValueError(f'{path}: reference escapes simulation root')
    return path


def load_document(path, root, cls):
    path = contained(path, root)
    try:
        return cls.model_validate(read_yaml(path))
    except (ValueError, ArithmeticError, TypeError) as exc:
        raise ValueError(f'{path}: {exc}') from exc


def validate_mappings(mappings, device, model):
    readings = {name: initial_values(model.measurements[m.source].initial, m)
                for name, m in device.measurements.items()}
    metadata = {name: Measurement(label=m.label, dtype=m.dtype, unit=m.unit,
                initial=readings[name][0], interval=None,
                behaviour=Behaviour(kind='constant', value=readings[name][0]))
                for name, m in device.measurements.items()}
    for mapping in mappings:
        if mapping.measurement not in metadata:
            raise ValueError(f'unknown device measurement: {mapping.measurement}')
        if (mapping.encoding == 'bool') != (metadata[mapping.measurement].dtype == 'bool'):
            raise ValueError(f'incompatible bool/numeric encoding for {mapping.measurement}')
        for value in readings[mapping.measurement]:
            validate_encoding(value, mapping)
    # Reuse the established register validation, not an encoder or runtime.
    Simulation(id='mapping-check', name='mapping-check', description='', controls={},
               measurements=metadata, modbus=Modbus(mappings=mappings))


def resolve(path, root):
    path = contained(path, root)
    manifest = load_document(path, root, Installation)
    equipment_path = contained(path.parent / manifest.model, root)
    equipment = load_document(equipment_path, root, Equipment)
    try:
        model = Simulation(id=manifest.id, name=manifest.name, description=manifest.description,
                           interval=equipment.interval, seed=equipment.seed, controls=equipment.controls,
                           measurements=equipment.signals, modbus=Modbus(enabled=False, mappings=[]))
    except (ValueError, ArithmeticError, TypeError) as exc:
        raise ValueError(f'{equipment_path}: {exc}') from exc
    devices = {}
    for identity, instance in manifest.devices.items():
        source_path = path.parent / instance.definition
        try:
            definition = load_document(source_path, root, DeviceDefinition)
            if set(definition.aliases) & set(definition.measurements):
                raise ValueError('alias and sampled measurement names overlap')
            if set(instance.bindings) != set(definition.inputs):
                raise ValueError('bindings must exactly match declared inputs')
            for key, expected in definition.inputs.items():
                source = model.measurements.get(instance.bindings[key])
                if source is None or (source.dtype, source.unit) != (expected.dtype, expected.unit):
                    raise ValueError(f'incompatible source binding: {key}')
            measurements = {}
            for name, signal in definition.aliases.items():
                if signal not in model.measurements:
                    raise ValueError(f'unknown aliased model signal: {signal}')
                source = model.measurements[signal]
                measurements[name] = DeviceMeasurement(label=source.label, dtype=source.dtype,
                    unit=source.unit, source=signal, alias=True, interval=source.interval)
            for name, measurement in definition.measurements.items():
                if measurement.source not in instance.bindings:
                    raise ValueError(f'unknown measurement input: {measurement.source}')
                signal = instance.bindings[measurement.source]
                source = model.measurements[signal]
                if (source.dtype, source.unit) != (measurement.dtype, measurement.unit):
                    raise ValueError(f'incompatible measurement type/units: {name}')
                if measurement.interval < model.interval:
                    raise ValueError(f'{name}: sampling interval faster than model tick')
                if measurement.dtype == 'bool' and measurement.noise:
                    raise ValueError('boolean instrument cannot have noise')
                if (measurement.minimum is not None and measurement.maximum is not None
                        and measurement.minimum > measurement.maximum):
                    raise ValueError('minimum exceeds maximum')
                measurements[name] = DeviceMeasurement(**measurement.model_dump(exclude={'source'}), source=signal, alias=False)
            if not measurements:
                raise ValueError('device requires explicit aliases or measurements')
            devices[identity] = Device(name=definition.name, seed=instance.seed, measurements=measurements)
        except (ValueError, ArithmeticError, TypeError) as exc:
            raise ValueError(f'{path}: device {identity}, definition {source_path}: {exc}') from exc
    interfaces = {}
    for identity, interface in manifest.interfaces.items():
        attachments, addresses, attached_devices, node_ids = [], set(), set(), set()
        for attachment in interface.devices:
            map_path = path.parent / attachment.mappings
            try:
                if attachment.device not in devices:
                    raise ValueError(f'unknown device {attachment.device}')
                if attachment.device in attached_devices:
                    raise ValueError('device attached twice to one interface')
                attached_devices.add(attachment.device)
                device = devices[attachment.device]
                if interface.type.startswith('modbus'):
                    if attachment.unit_id is None or attachment.unit_id in addresses:
                        raise ValueError('missing or duplicate unit identifier')
                    addresses.add(attachment.unit_id)
                    mappings = load_document(map_path, root, ModbusMap).mappings
                    validate_mappings(mappings, device, model)
                    attachments.append(ResolvedAttachment(device=attachment.device, unit_id=attachment.unit_id, mappings=mappings))
                else:
                    if attachment.unit_id is not None:
                        raise ValueError('OPC UA has no Modbus unit identifier')
                    nodes = load_document(map_path, root, NodeMap).mappings
                    identifiers = [f'device:{attachment.device}']
                    seen_measurements = set()
                    for node in nodes:
                        if node.measurement not in device.measurements or node.measurement in seen_measurements:
                            raise ValueError(f'unknown/duplicate OPC UA measurement {node.measurement}')
                        seen_measurements.add(node.measurement)
                        metadata = device.measurements[node.measurement]
                        for value in initial_values(model.measurements[metadata.source].initial, metadata):
                            scalar_value(value, metadata.dtype)
                        identifiers.extend([node.node_id, node.node_id + '.units'])
                    if len(set(identifiers)) != len(identifiers) or node_ids.intersection(identifiers):
                        raise ValueError('duplicate OPC UA node identifier')
                    node_ids.update(identifiers)
                    attachments.append(ResolvedAttachment(device=attachment.device, nodes=nodes))
            except (ValueError, ArithmeticError, TypeError) as exc:
                raise ValueError(f'{path}: interface {identity}, mapping {map_path}: {exc}') from exc
        interfaces[identity] = ResolvedInterface(**interface.model_dump(exclude={'devices'}), devices=attachments)
    validate_endpoints(interfaces, path)
    for target, binding in manifest.remote_presentation.items():
        try:
            if target not in model.measurements:
                raise ValueError('target must be an equipment measurement')
            source = devices[binding.device].measurements[binding.measurement]
            destination = model.measurements[target]
            if (source.dtype, source.unit) != (destination.dtype, destination.unit):
                raise ValueError('incompatible remote presentation type/units')
            mappings = [m for interface in interfaces.values() if interface.type == 'modbus_tcp'
                        for a in interface.devices if a.device == binding.device
                        for m in a.mappings if m.measurement == binding.measurement]
            if len(mappings) != 1:
                raise ValueError('remote presentation requires one unambiguous TCP mapping')
        except (KeyError, ValueError) as exc:
            raise ValueError(f'{path}: remote presentation {target}, device {binding.device}, '
                             f'measurement {binding.measurement}: {exc}') from exc
    visualisation = Visualisation()
    asset_origin = path
    if manifest.presentation:
        asset_origin = contained(path.parent / manifest.presentation, root)
        presentation = load_document(asset_origin, root, Presentation)
        visualisation = Visualisation(**presentation.model_dump(exclude={'schema_version', 'kind'}))
    # Legacy view is available only for one unambiguous TCP interface/device.
    compat = Modbus(enabled=False, mappings=[])
    if len(interfaces) == 1:
        interface = next(iter(interfaces.values()))
        if (interface.type == 'modbus_tcp' and len(interface.devices) == 1
                and all(devices[interface.devices[0].device].measurements[m.measurement].alias
                        for m in interface.devices[0].mappings)):
            attachment = interface.devices[0]
            # This compatibility map uses model names; protocols use explicit device maps.
            compat = Modbus(host=interface.host, port=interface.port, unit_id=attachment.unit_id,
                            enabled=interface.enabled, mappings=[m.model_copy(update={'measurement': devices[attachment.device].measurements[m.measurement].source}) for m in attachment.mappings])
    try:
        result = ResolvedInstallation(**model.model_dump(exclude={'visualisation', 'modbus'}),
                  visualisation=visualisation, modbus=compat, devices=devices, interfaces=interfaces,
                  remote_presentation=manifest.remote_presentation)
    except (ValueError, ArithmeticError, TypeError) as exc:
        raise ValueError(f'{asset_origin}: {exc}') from exc
    return result, asset_origin


def infer_root(path):
    path = Path(path).resolve()
    for parent in path.parents:
        if parent.name == 'simulations' or (parent / 'models').is_dir():
            return parent
    return path.parent


def validate_endpoints(interfaces, context='configuration'):
    endpoints, serial_paths = [], set()
    for interface in interfaces.values():
        if interface.type == 'modbus_rtu':
            serial = str(Path(interface.serial_device).resolve())
            if serial in serial_paths:
                raise ValueError(f'{context}: duplicate serial resource {serial}')
            serial_paths.add(serial)
        else:
            host = '127.0.0.1' if interface.host.lower() == 'localhost' else interface.host.lower()
            for other_host, port in endpoints:
                if port == interface.port and (host == other_host or host in ('0.0.0.0', '::') or other_host in ('0.0.0.0', '::')):
                    raise ValueError(f'{context}: colliding network endpoint {host}:{port}')
            endpoints.append((host, interface.port))
