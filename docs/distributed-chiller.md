# Canonical distributed chiller reference

`chiller-network` models acquisition from five independent industrial instruments,
without access to a PLC. One existing chiller engine supplies instrument inputs;
the instruments retain their own sampling state and noise. A single simulated
Modbus TCP gateway exposes them all. There is no serial hardware or RTU translation.
Other supplied installations, including their PLC/RTU/OPC UA interfaces, are unchanged.

## Instruments and presentation

All maps use **FC04**, zero-based input register address **0**, **two registers**,
IEEE754 float32, big word order, scale 1. The default listener is
`127.0.0.1:5020`, interface `gateway_tcp`.

| Device.measurement | Unit ID | Model input / remote equipment value | Units | Sampling |
| --- | --- | --- | --- | --- |
| `supply_probe.temperature` | 11 | `supply_temperature` | °C | 0.5 s / 2 Hz |
| `return_probe.temperature` | 14 | `return_temperature` | °C | 0.5 s / 2 Hz |
| `power_meter.power` | 2 | `electrical_power` | kW | 0.5 s / 2 Hz |
| `pressure_probe.pressure` | 12 | `outlet_pressure` | bar | 1 s / 1 Hz |
| `flow_probe.flow` | 13 | `flow_rate` | m³/h | 0.2 s / 5 Hz |

Both temperature probes reuse the existing definition/map, with independent
bindings, deadlines, measurements and random streams. No PLC or unit 1 is present.

The installation's explicit `remote_presentation` field chooses the acquired source
for each equipment value:

```yaml
remote_presentation:
  supply_temperature: {device: supply_probe, measurement: temperature}
  return_temperature: {device: return_probe, measurement: temperature}
  electrical_power: {device: power_meter, measurement: power}
  outlet_pressure: {device: pressure_probe, measurement: pressure}
  flow_rate: {device: flow_probe, measurement: flow}
```

This optional v2 field defaults to empty. Targets must be equipment measurements;
sources must exist, have one unambiguous TCP register mapping, and match the target's
declared dtype/units. It performs no computation or unit conversion. Remote mode
requires one TCP interface, all devices attached, and explicit presentation bindings.
Existing installations without bindings remain valid in local mode and are shown
unavailable in the remote catalogue. There is no automatic PLC/alias fallback.

Local mode retains its model overview, equipment controls and independent device
cards. Remote equipment cards, schematic and four existing charts use acquired
instrument values and inherit their quality. There is no local engine, sample
generation or protocol listener on the receiver. Inlet pressure, operating hours,
compressor speed, setpoint, pump/compressor states and fault status are unavailable
remotely. Unknown state never means stopped or fault-free.

## Run two local instances

From the repository root, prepare the environment as described in README. In each
terminal activate `.venv`. Keep one ASGI worker. The application runs continuously
without a browser.

Simulation host (terminal 1):

```bash
SIMULATION_PATH=simulations/installations/chiller-network/simulation.yaml \
WEB_PORT=8000 industrial-simulator
```

Receiver (terminal 2):

```bash
MEASUREMENT_SOURCE=remote-modbus \
SIMULATION_PATH=simulations/installations/chiller-network/simulation.yaml \
REMOTE_MODBUS_HOST=127.0.0.1 REMOTE_MODBUS_PORT=5020 \
REMOTE_POLL_INTERVAL=0.2 REMOTE_STALE_AFTER=5 \
WEB_PORT=8001 industrial-simulator
```

Open the host at <http://127.0.0.1:8000> and receiver at
<http://127.0.0.1:8001>. The receiver is labelled **REMOTE ACQUISITION · read-only**.
Use Start/Stop acquisition to release/recreate its client. Pause/Reset, equipment
controls and server-interface toggles cannot operate remotely; direct API attempts
are rejected too. Host controls continue to work. Ctrl+C stops either application
and releases its owned resources; stop the receiver first for an orderly shutdown.

| Environment option | Default / behavior |
| --- | --- |
| `MEASUREMENT_SOURCE` | `local` or `remote-modbus`, fixed for process lifetime |
| `SIMULATION_PATH` | Explicit compatible installation required in remote mode |
| `REMOTE_MODBUS_HOST` | Required destination in remote mode |
| `REMOTE_MODBUS_PORT` | 5020 |
| `REMOTE_POLL_INTERVAL` | 1.0 seconds; finite and positive |
| `REMOTE_STALE_AFTER` | 5.0 seconds; finite, positive, at least poll interval |
| `WEB_HOST`, `WEB_PORT` | Existing web bind; 127.0.0.1 and 8000 |
| `INTERFACE_BIND_HOST` | Existing simulation-host industrial listener override |

Remote mode rejects `MODBUS_HOST`, `MODBUS_PORT`, `MODBUS_UNIT_ID` and
`INTERFACE_BIND_HOST`; use remote options for destinations, not server binds.
The server listener port can be changed in the installation YAML. Existing global
Modbus overrides still require one listener and one device and do not apply to
this five-device installation. Use a disposable simulation-tree copy with a
changed listener port and `SIMULATION_ROOT`/`SIMULATION_PATH` when testing conflicts.

## Acquisition health, timing and recovery

The receiver displays the effective endpoint, connection/acquisition status, poll
and freshness intervals, per-device successes/failures, last attempt/success UTC
acquisition timestamps, age and request/acquisition response duration. Successful
polls reuse a connection. A failed device acquisition invalidates that device's
current values immediately; its last value remains diagnostic only. Values also
expire at the configured monotonic age limit, including while another read blocks.
A transport outage may take a request timeout plus the freshness interval to be
fully visible across devices. A skipped device is not counted as a failed request.
`/api/state` exposes the same metadata, including `skipped`, diagnostic `last_value`,
source device/measurement and current-value `null` fields.
`skipped` marks only devices not reached in a transport-interrupted polling cycle;
it clears when that device is next attempted. Already attempted successes and
failures in that cycle are not marked skipped.

Missing values are labelled unavailable/stale, schematic states become unknown,
and charts have gaps. They are never replaced with locally generated values.
Stop invalidates retained values; Start waits for fresh acquisitions. WebSocket
loss clears the presentation and identifies the dashboard as disconnected.

A single sequential worker owns all client I/O. There is no overlapping polling
or catch-up burst. The request timeout is 3 seconds, client retries are disabled,
and failures/overruns wait a full polling interval. The next-device cursor survives
reconnects so a silent unit cannot permanently starve later devices. Slow/missing
devices therefore reduce achievable polling rates. Stop checks between requests
and waits for the actual worker (5-second cleanup deadline); uncertain cleanup is
reported and prevents replacement until Stop succeeds.

`/health` returns 200 only while remote acquisition runs with fresh success for
all devices. Connecting, degraded, disconnected and intentionally stopped receivers
return 503 with their status; this is readiness, not proof the HTTP process crashed.
The dashboard and APIs remain available, and communication errors recover
automatically without restarting the application.

Acquisition times are host observations, not remote instrument timestamps or
simulation time. Ordinary Modbus returns the latest value without source revision,
source timestamp or history. Polls do not drive instrument sampling, and equality
of successive values does not prove that no new sample was generated. The default
1-second poll undersamples several instruments. Polling at 0.2 seconds helps observe
flow updates but cannot guarantee every sample or cross-device simultaneity.

## Local verification

With the host running, explicitly verify each device (same endpoint):

```bash
python scripts/read_modbus.py --simulation simulations/installations/chiller-network/simulation.yaml --interface gateway_tcp --device supply_probe --host 127.0.0.1 --port 5020
python scripts/read_modbus.py --simulation simulations/installations/chiller-network/simulation.yaml --interface gateway_tcp --device return_probe --host 127.0.0.1 --port 5020
python scripts/read_modbus.py --simulation simulations/installations/chiller-network/simulation.yaml --interface gateway_tcp --device power_meter --host 127.0.0.1 --port 5020
python scripts/read_modbus.py --simulation simulations/installations/chiller-network/simulation.yaml --interface gateway_tcp --device pressure_probe --host 127.0.0.1 --port 5020
python scripts/read_modbus.py --simulation simulations/installations/chiller-network/simulation.yaml --interface gateway_tcp --device flow_probe --host 127.0.0.1 --port 5020
```

The printed unit IDs must be 11, 14, 2, 12 and 13, with their engineering units.
The existing monitor accepts the same selection arguments plus `--interval 0.2`.
Change host pump/setpoint/fault controls and observe instrument values propagate
to the receiver. Receiver operating states must stay unavailable. Disable the
host's `gateway_tcp` interface, observe failure counts and stale readings/chart gaps,
then re-enable and verify fresh recovery. Stop/restart the host to test initial
connection refusal and reconnect. Do not use web snapshots as the acquisition path.

Automated verification:

```bash
pytest -q tests/unit/test_remote_configuration.py tests/integration/test_remote_acquisition.py
pytest -q tests/browser/test_remote_browser.py
pytest -q
```

The browser test uses existing Chrome/CDP infrastructure, separate host/receiver
processes, temporary configuration copies and real loopback Modbus TCP. Set
`REMOTE_EVIDENCE_DIR=/absolute/path` to retain screenshots and received snapshots.
A machine without Chrome skips browser tests; this is a verification limitation.

## N3 Analytics correspondence

Based on the locally inspected `n3-analytics/config/chiller.yaml` and archive/sensor
metadata contracts (wire schema 1.0); not a claim of completed interoperability.
Keep simulator internal names; map explicitly in subsequent adapter/recording work.

| Simulator source | Canonical stream | Demo sensor ID / channel | Simulator unit → archive token | Nominal rate |
| --- | --- | --- | --- | --- |
| `supply_probe.temperature` | `supply-temperature` | `temperature-001` / `temperature` | °C → `degC` | 2 Hz |
| `return_probe.temperature` | `return-temperature` | `temperature-002` / `temperature` | °C → `degC` | 2 Hz |
| `power_meter.power` | `electrical-power` | `power-001` / `power` | kW → `kW` | 2 Hz |
| `pressure_probe.pressure` | `outlet-pressure` | `pressure-001` / `pressure` | bar → `bar` | 1 Hz |
| `flow_probe.flow` | `water-flow` | `flow-001` / `flow` | m³/h → `m3/h` | 5 Hz |

Unit token differences do not require numeric rescaling. Unit IDs and FC04/address
0/float32/big word order agree. The Analytics demo currently assigns the power
meter port **5021**; this reference uses **5020 for all five**. Future connection
metadata/adapter configuration must reflect that difference. Analytics quantities
are `temperature`, `temperature`, `electrical_power`, `pressure`, `volumetric_flow`.

Sensor/profile, stream, channel, asset, location and acquisition node identities
are separate concepts. Demo context `demo-site` / `n3-master` / `chiller-001` is not
automatically the simulator installation ID or Pi hostname; deployed contexts and
versions require explicit definition. Nominal instrument rates agree, but equipment
supply/return/power inputs update at 1 Hz and independently sampled probes add noise.
Remote polling cadence is another distinct rate.

Modbus float32 loses precision relative to directly generated Analytics float64
CSV values rounded to six decimals. Demo trajectories, seeds, scenarios and clock
offsets differ. Do not expect value parity or reuse demo ground truth for live polls.
Host completion times are not ClockMesh-synchronized source times. Future recording
must define exact integer `timeline_ns`, provenance/uncertainty and missing samples;
source timestamps must remain absent when unavailable. Millisecond timestamp text
does not establish nanosecond timing accuracy.

The Analytics archive contract also requires UTC five-minute windows, manifests,
per-sensor CSV/metadata, context versions, stable identities, diagnostics, synthetic
provenance and atomic immutable publication. This simulator does not produce those
archives, implement Core adapters/plugins, record to a database, publish a graph or
integrate Analytics. Those are subsequent activities requiring their own contract
verification. Matching stream names alone does not establish compatibility.

## Remaining physical validation

Local loopback verification does not establish Pi 5/ARM64 dependency installation,
Ubuntu behavior, Ethernet/VLAN reachability/performance, physical cable recovery,
reboot persistence or long-duration hardware operation. See the separate
[human deployment guide](deployment/chiller-network-raspberry-pi.md). No deployment
or physical validation is performed by the engineering activity.
