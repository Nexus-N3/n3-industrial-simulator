"""Persistent external Modbus monitor using the single-read acquisition utilities."""
import argparse
from datetime import datetime, timezone
import math
import sys
import time

from pymodbus.client import ModbusTcpClient, ModbusSerialClient
from pymodbus.exceptions import ModbusException

if __package__:
    from .read_modbus import (AcquisitionError, connection_arguments, connection_settings,
                              format_reading, load_configuration, read_measurements, make_client)
else:
    from read_modbus import (AcquisitionError, connection_arguments, connection_settings,
                             format_reading, load_configuration, read_measurements, make_client)


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


def monitor(client, config, *, unit=None, interval=1.0, raw=False):
    """Own the connection until Ctrl+C; reconnect after a failed acquisition.

    Poll starts are at least interval seconds apart. Slow reads skip deadlines
    rather than causing catch-up bursts. A failed poll waits a full interval.
    """
    if not math.isfinite(interval) or interval <= 0:
        raise ValueError('interval must be a finite positive number')
    try:
        while True:
            started = time.monotonic()
            failed = False
            try:
                if not client.connected:
                    if not client.connect():
                        raise AcquisitionError('connection failed')
                    print(f'{timestamp()} Connected', file=sys.stderr, flush=True)
                readings = read_measurements(client, config, unit)
                print(timestamp(), flush=True)
                for reading in readings:
                    print('  ' + format_reading(reading, include_raw=raw), flush=True)
            except (AcquisitionError, ModbusException, OSError) as exc:
                failed = True
                print(f'{timestamp()} Acquisition error: {exc}; reconnecting after {interval:g}s',
                      file=sys.stderr, flush=True)
                client.close()
            duration = time.monotonic() - started
            # After an overrun, wait a full interval instead of polling in a busy loop.
            time.sleep(interval if failed or duration >= interval else interval - duration)
    except KeyboardInterrupt:
        print(f'{timestamp()} Monitor stopped', file=sys.stderr, flush=True)
    finally:
        client.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description='Continuously monitor configured Modbus measurements.')
    connection_arguments(parser)
    parser.add_argument('--interval', type=float, default=1.0, help='poll interval in seconds (default: 1.0)')
    parser.add_argument('--raw', action='store_true', help='include raw registers/bits in wire order')
    args = parser.parse_args(argv)
    if not math.isfinite(args.interval) or args.interval <= 0:
        parser.error('--interval must be a finite positive number')
    try:
        config = load_configuration(args.simulation, args.interface, args.device, args.simulation_root)
        settings = connection_settings(config, args)
    except ValueError as exc:
        parser.error(str(exc))
    client = make_client(settings, tcp_class=ModbusTcpClient, serial_class=ModbusSerialClient)
    print(f'Monitoring {settings.serial_device if settings.transport == "rtu" else str(settings.host)+":"+str(settings.port)}, unit {settings.unit_id}', file=sys.stderr)
    monitor(client, config, unit=settings.unit_id, interval=args.interval, raw=args.raw)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
