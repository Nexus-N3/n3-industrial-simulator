"""Compatible command-line entry point for the packaged Modbus reader."""
import argparse
import sys
from pathlib import Path
from pymodbus.client import ModbusTcpClient, ModbusSerialClient
from pymodbus.exceptions import ModbusException
from industrial_simulator.acquisition.modbus import (
    AcquisitionError, MeasurementReading, Mapping, ReaderConfiguration,
    ModbusDefinition, Measurement, Definition,
    read_measurements, decode_measurement, group_reads,
    format_reading, connection_settings,
)
from industrial_simulator.acquisition.modbus import make_client as _make_client
from industrial_simulator.acquisition.modbus import load_configuration as _load_configuration
from industrial_simulator.acquisition.modbus import connection_arguments as _connection_arguments

DEFAULT_SIMULATION = Path(__file__).resolve().parents[1] / 'simulations/chiller/simulation.yaml'


def load_configuration(path=DEFAULT_SIMULATION, interface=None, device=None, root=None):
    return _load_configuration(path, interface, device, root)


def connection_arguments(parser):
    _connection_arguments(parser)
    parser.set_defaults(simulation=DEFAULT_SIMULATION)


def make_client(settings, tcp_class=None, serial_class=None):
    return _make_client(settings, tcp_class or ModbusTcpClient, serial_class or ModbusSerialClient)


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
