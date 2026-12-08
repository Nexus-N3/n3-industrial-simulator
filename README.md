# Nexus N3 Industrial Simulator

A standalone, YAML-driven simulator for developing industrial data acquisition interfaces. It runs continuously in Python with a real, read-only PyModbus TCP server and a FastAPI browser observer/controller. It does not depend on or modify Nexus N3 Core.

The included water chiller uses representative operating values, not validated engineering measurements or thermodynamics. Intended for trusted development networks; do not expose these unauthenticated interfaces publicly.

## Run locally

Python 3.11+ (validated on Python 3.12):

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.lock
pip install --no-deps --no-build-isolation -e .
industrial-simulator
```

Open <http://127.0.0.1:8000>. Modbus TCP listens at `127.0.0.1:5020`, unit **1**. Chart.js is vendored; the browser needs no internet connection. Stop with Ctrl+C.

```bash
pytest -q
python scripts/read_modbus.py --host 127.0.0.1 --port 5020 --unit 1
```

## External Modbus client utilities

Both utilities read measurement metadata and mappings from the simulation YAML and
communicate only through Modbus TCP. They do not use simulator runtime state or the
web API. Start the simulator first, then run either utility in another terminal
with the virtual environment activated.

Read all mapped measurements once (including units and raw registers/bits):

```bash
python scripts/read_modbus.py
python scripts/read_modbus.py --simulation simulations/test-bench/simulation.yaml --host 127.0.0.1 --port 5020 --unit 1
```

Continuously monitor using one persistent connection:

```bash
python scripts/monitor_modbus.py
python scripts/monitor_modbus.py --interval 0.2 --raw
python scripts/monitor_modbus.py --simulation simulations/chiller/simulation.yaml --host 127.0.0.1 --port 5021 --unit 1 --interval 1.0
```

Select the YAML used by the running simulator; `--simulation` does not change
the server configuration. Both default to the bundled chiller YAML, with host,
port and unit ID taken from that file unless overridden. The monitor defaults to a 1-second polling interval,
prints acquisition-completion timestamps in UTC and decoded values with units,
and includes original wire-order raw values with `--raw`. Connection/acquisition
errors go to stderr; a failed acquisition closes the connection and retries after
the polling interval. Successful polls retain the connection. Press Ctrl+C to
close it and exit. Slow acquisitions skip deadlines instead of catching up in
bursts; the connection timeout is 3 seconds per request.

The reader exposes `load_configuration(path)`, `read_measurements(client, config,
unit=None)` and `decode_measurement(raw, mapping)` for reuse with an existing
connected synchronous PyModbus client. `read_measurements` returns a list of
`MeasurementReading` records in YAML mapping order, including measurement name,
label, declared data type, decoded value, unit, raw values, table, address and
encoding. A measurement mapped more than once produces one record per mapping;
unmapped measurements cannot be acquired through Modbus. A failed/short response
raises `AcquisitionError` rather than returning a partial acquisition.

Reads group adjacent mappings within each table without crossing unmapped gaps
or splitting multi-register values, respecting protocol request limits. Decoding
covers discrete booleans, uint16, int16, uint32 and float32, scale factors and
high/low word order. Scaling preserves fractional engineering values even for
integer register encodings. Each request observes a consistent value snapshot;
separate requests can observe different revisions. Polling faster than a
measurement's update rate repeats values; slower polling skips intermediate
samples. Neither utility changes the simulation's update frequency.

## Run in Docker

```bash
docker compose up --build -d
docker compose logs -f
docker compose down
```

Compose publishes both ports on loopback and mounts `./simulations` read-only. Host ports can be changed with `WEB_PORT=8001 MODBUS_PORT=5021 docker compose up --build -d`.

## Documentation

- [Architecture](docs/architecture.md)
- [Simulation configuration](docs/configuration.md)
- [Creating equipment](docs/new-equipment.md)
- [Chiller behaviour](docs/chiller.md)
- [Complete Modbus register map](docs/modbus-register-map.md)
- [Local development](docs/development.md)
- [Docker deployment](docs/docker.md)
- [Independent client testing](docs/client-testing.md)
- [Implementation report and review limitations](docs/implementation-report.md)
- [Dependency licences](docs/dependencies.md)

The backend auto-starts the simulation. Pause freezes simulated time and all scheduled measurements; equipment controls remain available. Reset restores initial controls, measurements, elapsed time and random seed, and resumes execution. The Modbus interface can be disabled independently for connection recovery tests.
