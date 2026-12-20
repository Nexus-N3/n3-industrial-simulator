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

## Select and manage simulations

The web selector lists the chiller installations, Endress+Hauser topology and generic test bench. Choose a
simulation and click **Load simulation** to switch without restarting the web
application. Only one simulation is active. Its measurements, controls, schematic,
charts and register map replace the previous presentation. Equipment start/stop
controls change simulated operation; the lifecycle buttons control execution.

- **Pause** freezes time/measurements while keeping Modbus connections open.
- **Stop** releases the runner, listener and client connections, retaining state.
- **Start** resumes a paused/stopped simulation and recreates its interface if enabled.
- **Reset** restores initial values, controls, time and random seed, then resumes.
  It preserves an intentionally disabled Modbus interface.

Switching starts the selected simulation from its initial state and disconnects
old Modbus clients. Selecting the active unchanged definition does nothing.
Validation errors leave the old simulation intact; activation failures attempt
to restore its state and prior lifecycle. Failed/uncertain cleanup is shown
explicitly: use **Stop** to retry cleanup before selecting again. Engine failures
close the interface and leave diagnostic last values, with the web catalogue
available for recovery.

`SIMULATION_ROOT` defaults to `./simulations`. Entry files must be named
`simulation.yaml`; selection uses their YAML `id`. Invalid or duplicate identities
are shown as unavailable. **Refresh catalogue** rescans files without changing the
active simulation. Selecting a definition revalidates it and explicitly loads
any changed content; there are no watchers or automatic hot reload. The startup
`SIMULATION_PATH` and Modbus host/port/unit environment overrides still work.
See [lifecycle and API details](docs/development.md).

## Composed installations and industrial interfaces

The default is **Chiller — PLC / Modbus TCP** (`chiller-modbus`). The catalogue also
provides `chiller-opcua`, `chiller-hybrid`, `chiller-network`, `endress-hauser-topology`, `test-bench`, and the retained
`water-chiller-01` v1 compatibility fixture. All chiller installations share one
equipment model and the existing schematic. Primary ports are web **8000**, PLC
Modbus TCP **5020**, independent power-meter TCP **5021**, and OPC UA **4840**.
Only interfaces in the selected installation are started.

The hybrid has PLC unit 1 and a temperature probe at unit 11 on port 5020, a power
meter at unit 2 on port 5021, and RTU temperature/pressure/flow instruments at
addresses 11/12/13. Its RTU interface starts disabled until a serial pair is supplied.
Each interface has an independent web toggle. Failed interfaces are shown as
degraded; equipment and unaffected interfaces continue running. Every interface
configured enabled must start for a new selection to succeed.

[Version 2 YAML](docs/configuration-v2.md) uses direct model/device/mapping/presentation
references, explicit aliases, validated source bindings and independent instrument
sampling. Unversioned configurations and the legacy chiller map remain supported.
Local network binds default to loopback; Docker explicitly overrides bind addresses
only with `INTERFACE_BIND_HOST=0.0.0.0` and publishes host ports on loopback.
Ambiguous global Modbus port/unit overrides are rejected for multi-interface installs.

## Distributed independent-instrument chiller

`chiller-network` is the canonical five-instrument industrial reference: supply
temperature (unit 11), return temperature (14), power (2), outlet pressure (12)
and flow (13) share one `gateway_tcp` listener on port **5020**, without a PLC.
It reuses the chiller model, independent sampling and existing dashboard assets.

Run the host using `SIMULATION_PATH=simulations/installations/chiller-network/simulation.yaml industrial-simulator`.
In a second terminal run the receiver on a different web port:

```bash
MEASUREMENT_SOURCE=remote-modbus \
SIMULATION_PATH=simulations/installations/chiller-network/simulation.yaml \
REMOTE_MODBUS_HOST=127.0.0.1 REMOTE_MODBUS_PORT=5020 \
REMOTE_POLL_INTERVAL=0.2 WEB_PORT=8001 industrial-simulator
```

Open <http://127.0.0.1:8001>. Remote mode acquires actual Modbus measurements,
starts no local engine/listener and is read-only. Missing/stale values stay
unavailable; connection recovery is automatic. Equipment states unexposed by the
five instruments are unknown. See [operation, configuration, local verification
and Analytics correspondence](docs/distributed-chiller.md) and the separate
[human-led Pi deployment guide](docs/deployment/chiller-network-raspberry-pi.md).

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

## OPC UA and RTU clients

After selecting `chiller-opcua`:

```bash
python scripts/read_opcua.py
python scripts/monitor_opcua.py --interval 0.2
```

For the hybrid's independent network power meter:

```bash
python scripts/read_modbus.py --simulation simulations/installations/chiller-hybrid/simulation.yaml --interface power_tcp --device power_meter
python scripts/monitor_modbus.py --simulation simulations/installations/chiller-hybrid/simulation.yaml --interface plc_tcp --device supply_probe --interval 0.2 --raw
```

For RTU, run `python scripts/virtual_serial.py` in another terminal, select the
hybrid and enable `instruments_rtu`, then:

```bash
python scripts/read_modbus.py --simulation simulations/installations/chiller-hybrid/simulation.yaml --interface instruments_rtu --device supply_probe --serial /tmp/n3-rtu-client
```

See [OPC UA](docs/opcua.md), [virtual serial/RTU](docs/serial.md) and
[complete interface maps](docs/interface-maps.md). The utilities use real external
protocol connections and share acquisition logic, not server encoders or runtime
state. Ambiguous interface/device choices require explicit arguments. Ctrl+C
terminates monitors and releases their connections.

## Run in Docker

```bash
docker compose up --build -d
docker compose logs -f
docker compose down
```

Compose publishes web, both TCP listeners and OPC UA on loopback and mounts `./simulations` read-only. Host ports can be changed with `WEB_PORT=8001 MODBUS_PORT=5021 docker compose up --build -d`.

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
- [Version 2 configuration](docs/configuration-v2.md)
- [Supplied interface maps](docs/interface-maps.md)
- [OPC UA](docs/opcua.md)
- [RTU and virtual serial](docs/serial.md)
- [Distributed chiller engineering report](docs/reviews/2026-12-20-distributed-chiller-implementation-report.md)
- [Distributed chiller independent acceptance](docs/reviews/2026-12-20-distributed-chiller-final-acceptance.md)
- [Consolidated implementation report](docs/reviews/2026-12-08-multi-simulation-protocol-expansion-implementation-report.md)
- [Stage 1 implementation report](docs/reviews/2026-12-08-stage-01-simulation-selection-implementation-report.md)

The backend auto-starts the selected startup simulation and continues without a browser. Pause freezes simulated time and all scheduled measurements; equipment controls remain available. Reset restores initial controls, measurements, elapsed time and random seed, and resumes execution. The Modbus interface can be disabled independently for connection recovery tests.

## Endress+Hauser instrumentation topology

The selectable `endress-hauser-topology` installation exposes six independent Modbus TCP
endpoints on loopback ports 5030–5035, with 34 measurements and no active PLC.
See [topology, complete maps and acquisition instructions](docs/endress-hauser.md).
