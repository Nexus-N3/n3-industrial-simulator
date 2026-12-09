"""Configuration-driven external Modbus reads; no simulator implementation imports."""
import argparse
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
import struct
import sys
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pymodbus.client import ModbusTcpClient, ModbusSerialClient
from pymodbus.exceptions import ModbusException
import yaml

DEFAULT_SIMULATION = Path(__file__).resolve().parents[1] / 'simulations/chiller/simulation.yaml'


class Definition(BaseModel):
    # Only client-relevant fields are loaded. Behaviours and SVG assets are irrelevant.
    model_config = ConfigDict(strict=True, allow_inf_nan=False)


class Measurement(Definition):
    label: str
    dtype: Literal['bool', 'int', 'float']
    unit: str = ''


class Mapping(Definition):
    measurement: str
    table: Literal['input', 'holding', 'discrete']
    address: int = Field(ge=0, le=65535)
    encoding: Literal['bool', 'uint16', 'int16', 'uint32', 'float32']
    scale: float = Field(default=1, gt=0)
    word_order: Literal['big', 'little'] = 'big'

    @property
    def width(self):
        return 2 if self.encoding in ('uint32', 'float32') else 1

    @model_validator(mode='after')
    def valid(self):
        if (self.table == 'discrete') != (self.encoding == 'bool'):
            raise ValueError('discrete inputs require bool; registers require numeric encoding')
        if self.address + self.width > 65536:
            raise ValueError('mapping exceeds address 65535')
        return self


class ModbusDefinition(Definition):
    transport: Literal['tcp', 'rtu'] = 'tcp'
    serial_device: str | None = None
    baudrate: int = 9600
    data_bits: int = 8
    parity: str = 'N'
    stop_bits: int = 1
    host: str = '127.0.0.1'
    port: int = Field(default=5020, ge=1, le=65535)
    unit_id: int = Field(default=1, ge=1, le=247)
    mappings: list[Mapping] = Field(min_length=1)


class ReaderConfiguration(Definition):
    measurements: dict[str, Measurement]
    modbus: ModbusDefinition

    @model_validator(mode='after')
    def valid(self):
        used = set()
        for mapping in self.modbus.mappings:
            if mapping.measurement not in self.measurements:
                raise ValueError(f'unknown measurement: {mapping.measurement}')
            for address in range(mapping.address, mapping.address + mapping.width):
                key = (mapping.table, address)
                if key in used:
                    raise ValueError(f'overlapping mapping: {key}')
                used.add(key)
        return self


@dataclass(frozen=True)
class MeasurementReading:
    measurement: str
    label: str
    dtype: str
    unit: str
    value: bool | int | float
    raw: tuple[int | bool, ...]  # Original wire order, before word reordering/scaling.
    table: str
    address: int
    encoding: str
    acquired_at: str | None = None


class AcquisitionError(RuntimeError):
    """A complete acquisition could not be obtained."""


def load_configuration(path=DEFAULT_SIMULATION, interface=None, device=None, root=None) -> ReaderConfiguration:
    """Load only measurement metadata and mappings; never load runtime state/assets."""
    try:
        from industrial_simulator.configuration.yaml_io import read_yaml
        data = read_yaml(path)
        if 'schema_version' not in data:
            if interface not in (None, 'modbus') or device not in (None, 'legacy'):
                raise ValueError('Legacy configurations expose interface modbus, device legacy')
            return ReaderConfiguration.model_validate(data)
        from industrial_simulator.configuration.clients import select_attachment
        config, _, selected, attachment = select_attachment(path, 'modbus', interface, device, root)
        return ReaderConfiguration.model_validate({
            'measurements': {key: value.model_dump() for key, value in config.devices[attachment.device].measurements.items()},
            'modbus': {**selected.model_dump(exclude={'devices'}), 'transport': 'rtu' if selected.type == 'modbus_rtu' else 'tcp',
                       'unit_id': attachment.unit_id, 'mappings': [m.model_dump() for m in attachment.mappings]}})
    except (OSError, ValueError, yaml.YAMLError) as exc:
        raise ValueError(f'Configuration {path}: {exc}') from exc


def decode_measurement(raw, mapping: Mapping):
    """Decode Modbus words independently using standard binary formats."""
    if len(raw) != mapping.width:
        raise ValueError(f'{mapping.measurement}: expected {mapping.width} raw values')
    if mapping.encoding == 'bool':
        return bool(raw[0])
    words = list(raw)
    if mapping.word_order == 'little':
        words.reverse()
    payload = struct.pack('>' + 'H' * len(words), *words)
    value = struct.unpack({'uint16': '>H', 'int16': '>h', 'uint32': '>I',
                           'float32': '>f'}[mapping.encoding], payload)[0]
    return value if mapping.scale == 1 else value * mapping.scale


def group_reads(mappings):
    """Group adjacent mappings by table, respecting FC02/03/04 request limits.

    Never span unmapped gaps or split a multi-word value between requests.
    """
    groups = []
    for mapping in sorted(mappings, key=lambda m: (m.table, m.address)):
        limit = 2000 if mapping.table == 'discrete' else 125
        if groups:
            group = groups[-1]
            start, end = group[0].address, group[-1].address + group[-1].width
            if (group[0].table == mapping.table and end == mapping.address
                    and mapping.address + mapping.width - start <= limit):
                group.append(mapping)
                continue
        groups.append([mapping])
    return groups


def read_measurements(client, config: ReaderConfiguration, unit=None) -> list[MeasurementReading]:
    """Acquire all mapped measurements using an already connected synchronous client.

    Does not open/close connections or poll. Raises AcquisitionError on failed or
    short responses, returning no partial acquisition. Each request is consistent;
    separate requests can observe different simulation revisions.
    """
    unit = config.modbus.unit_id if unit is None else unit
    methods = {'input': client.read_input_registers, 'holding': client.read_holding_registers,
               'discrete': client.read_discrete_inputs}
    readings = {}
    for group in group_reads(config.modbus.mappings):
        first, last = group[0], group[-1]
        count = last.address + last.width - first.address
        context = f'{first.table} address={first.address} count={count} unit={unit}'
        try:
            response = methods[first.table](first.address, count=count, device_id=unit)
            if response.isError():
                raise AcquisitionError(f'{context}: {response}')
            raw = response.bits if first.table == 'discrete' else response.registers
            if len(raw) < count:
                raise AcquisitionError(f'{context}: short response ({len(raw)} values)')
            for mapping in group:
                offset = mapping.address - first.address
                words = tuple(raw[offset:offset + mapping.width])
                definition = config.measurements[mapping.measurement]
                readings[(mapping.table, mapping.address)] = MeasurementReading(
                    mapping.measurement, definition.label, definition.dtype, definition.unit,
                    decode_measurement(words, mapping), words, mapping.table, mapping.address,
                    mapping.encoding)
        except (ModbusException, OSError, ValueError, struct.error) as exc:
            raise AcquisitionError(f'{context}: {exc}') from exc
    acquired = datetime.now(timezone.utc).isoformat(timespec='milliseconds')
    return [replace(readings[(m.table, m.address)], acquired_at=acquired) for m in config.modbus.mappings]


def format_reading(reading, include_raw=False):
    value = str(reading.value) if isinstance(reading.value, (bool, int)) else f'{reading.value:.6g}'
    text = f'{reading.label} [{reading.measurement}]: {value}'
    if reading.unit:
        text += f' {reading.unit}'
    if include_raw:
        text += f'; raw={list(reading.raw)} ({reading.table}@{reading.address})'
    return text


def connection_arguments(parser):
    parser.add_argument('--simulation', type=Path, default=DEFAULT_SIMULATION,
                        help='simulation YAML (default: bundled chiller)')
    parser.add_argument('--interface', help='installation interface ID (required if ambiguous)')
    parser.add_argument('--device', help='logical device ID (required if ambiguous)')
    parser.add_argument('--simulation-root', type=Path, help='trusted root for composed configuration references')
    parser.add_argument('--serial', help='override configured serial path for RTU')
    parser.add_argument('--host', help='override configured host')
    parser.add_argument('--port', type=int, help='override configured TCP port')
    parser.add_argument('--unit', type=int, help='override configured device ID')


def connection_settings(config, args):
    """Validate CLI overrides using the same client configuration constraints."""
    overrides = {name: getattr(args, arg) for name, arg in
                 [('host', 'host'), ('port', 'port'), ('unit_id', 'unit')]
                 if getattr(args, arg) is not None}
    serial = getattr(args, 'serial', None)
    if config.modbus.transport == 'rtu' and (args.host is not None or args.port is not None):
        raise ValueError('--host/--port apply to TCP; use --serial for RTU')
    if serial is not None:
        if config.modbus.transport != 'rtu':
            raise ValueError('--serial requires a Modbus RTU interface')
        overrides['serial_device'] = serial
    return ModbusDefinition.model_validate({**config.modbus.model_dump(), **overrides})


def make_client(settings, tcp_class=None, serial_class=None):
    if settings.transport == 'rtu':
        return (serial_class or ModbusSerialClient)(settings.serial_device, baudrate=settings.baudrate,
            bytesize=settings.data_bits, parity=settings.parity, stopbits=settings.stop_bits, timeout=3, retries=0)
    return (tcp_class or ModbusTcpClient)(settings.host, port=settings.port, timeout=3, retries=0)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Read all configured Modbus measurements once.')
    connection_arguments(parser)
    args = parser.parse_args(argv)
    try:
        config = load_configuration(args.simulation, args.interface, args.device, args.simulation_root)
        settings = connection_settings(config, args)
    except ValueError as exc:
        parser.error(str(exc))
    try:
        with make_client(settings) as client:
            if not client.connect():
                raise AcquisitionError(f'cannot connect to {settings.host}:{settings.port}')
            readings = read_measurements(client, config, settings.unit_id)
            print(f'{readings[0].acquired_at} · unit {settings.unit_id}')
            for reading in readings:
                print(format_reading(reading, include_raw=True))
    except (AcquisitionError, ModbusException, OSError) as exc:
        print(f'Acquisition error: {exc}', file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
