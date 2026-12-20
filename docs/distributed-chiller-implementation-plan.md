# Distributed chiller: implementation plan

Date: 2026-12-20. Revision 2: canonical independent-instrument reference.
Status: revision 2 independently reviewed and explicitly approved by the human
on 2026-12-20. Implementation is recorded in the
[implementation report](reviews/2026-12-20-distributed-chiller-implementation-report.md).

This document records the approved plan. Independent plan review and explicit human
approval were completed before implementation. Implementation review, corrections
and independent acceptance are separate gates, recorded in their own reports.
The [original planning review](reviews/2026-12-20-distributed-chiller-plan-review.md)
is historical and does not approve this revision.
The [revision 2 independent review](reviews/2026-12-20-distributed-chiller-revised-plan-review.md)
finds this revised plan ready for explicit human approval, with no blocking findings.

## Changes from the previous reviewed plan

`chiller-network` becomes the canonical industrial reference environment for
end-to-end Nexus N3 development, aligned with the five-stream N3 Analytics chiller
demonstration. Industrial acquisition does not require PLC access. This activity
prepares the simulator and documents the correspondence; N3 Core adapter/plugin,
recording, knowledge graph and analytics integration remain subsequent work.

- Replace `plc`/unit 1 with `return_probe`/unit 14. The installation has exactly
  five independent instruments, sharing the existing chiller model and TCP listener.
- Replace PLC-alias-only remote projection with a small explicit installation
  `remote_presentation` map. Preserve internal model/device names, presentation
  assets and local dashboard behavior. No implicit alias fallback is proposed.
- Leave unacquirable states, setpoint and other values unavailable in remote mode.
- Add an Analytics correspondence table and identify units, endpoint, timing,
  identity, precision and archive-contract differences.
- Revise new-installation tests to require no PLC, independent temperature probes,
  instrument-based projection and missing operating states. Existing PLC regression
  tests remain. Preserve the prior fairness and shutdown review corrections.

The only additional architectural change is a backward-compatible optional field
in v2 installation/resolved configuration plus static validation. Sampling engine,
protocol server and shared presentation assets still require no changes.

## Baseline and inspected components

- Repository: `n3-industrial-simulator`; branch `feature/endress-hauser-topology`;
  HEAD `802d023cb85d78ae7d47c485b33d90aafcc4205d` (`example topology sim`).
- Working tree was clean at inspection start. No applicable `AGENTS.md` was found
  in the repository or ancestor directories. The workflow in the activity request
  supplies the approval gates.
- At revision 2 start, only the previous plan and planning review were untracked;
  no implementation changes were present. Existing baseline tests below were run
  during initial planning and are not represented as a new revision-2 test run.
- Existing environment: Python 3.12.13 in `.venv`; Google Chrome is installed.
  Baseline `.venv/bin/pytest -q`: **200 passed, 1 warning in 144.09 seconds**.
  The warning is the existing Starlette/AnyIO `BlockingPortal` deprecation.
  No failures or skips; this includes existing Chrome, loopback Modbus TCP,
  virtual serial RTU and OPC UA checks. This is baseline verification only.
- Reviewed README, architecture/development/configuration and client documentation,
  prior review reports, packaging, entry point, configuration resolver/catalogue,
  lifecycle manager, equipment/instrument engine, Modbus server and client tools,
  dashboard HTML/JavaScript, supplied chiller compositions, model, devices and maps,
  and relevant unit/integration/browser tests.
- Revision 2 also inspected the local sibling `../n3-analytics/config/chiller.yaml`,
  `specifications/sensor-metadata-contract.md`, `specifications/archive-contract.md`
  and `src/n3_analytics/generator.py` read-only. That directory has no Git metadata;
  these are inspected local files, not a verified upstream revision. No Core or
  Analytics modification is proposed or performed.

| Existing capability | Evidence | Consequence |
| --- | --- | --- |
| Multiple logical devices on one TCP listener | `protocols/modbus/__init__.py`: one `ModbusServerContext(single=False)`, context per attachment unit ID | No server/gateway implementation needed |
| Shared equipment, instruments and presentation | `configuration/installation.py`, `chiller-hybrid/simulation.yaml` | Reuse four device definitions and maps; instantiate the temperature definition twice |
| Independent sampling/noise | `engine/instruments.py`, composition tests | Keep this exclusively on the simulation host; no sampling changes |
| Headless continuous execution | FastAPI lifespan starts manager/engine independently of WebSocket clients | Existing application already satisfies headless execution |
| Explicit network binding | `INTERFACE_BIND_HOST`, `WEB_HOST`, YAML interface host/port | Reuse binding; default listener port remains 5020 |
| External acquisition/decoding | `scripts/read_modbus.py`, `monitor_modbus.py`, configuration client selector | Reuse reader records, grouped reads, decoder and client factory |
| Serialised lifecycle, ownership, rollback and generations | `runtime.py`, manager/API tests | Retain one manager; add a concrete alternative runtime |
| Equipment/device cards, SVG and bounded charts | `web/static/app.js`, chiller presentation | Adapt snapshot quality/rendering; retain visual design |

Remote acquisition is not currently an application mode. `ActiveRuntime` always
constructs an equipment engine and server adapters. Manager actions and web
compatibility aliases directly reference that engine. The client reader currently
selects one attachment and returns a complete device acquisition or raises; it
does not provide an application snapshot or multi-device health. The monitor owns
a persistent connection/retry loop but is a blocking command-line utility.

Two details constrain the change: current global Modbus overrides require one TCP
listener **and one device**, and dashboard numeric formatting turns `null` into
zero. The plan avoids relying on those overrides for the new multi-device server
and explicitly changes remote quality rendering.

## Minimum implementation

### 1. Independent-instrument installation (revised FR-01/02/07)

Add `simulations/installations/chiller-network/simulation.yaml` using the chiller
model/presentation, existing instrument definitions and explicit source bindings:

| Device identity | Existing definition | Model process binding | Unit ID |
| --- | --- | --- | --- |
| `supply_probe` | `temperature-probe.yaml` | `supply_temperature` | 11 |
| `return_probe` | `temperature-probe.yaml` | `return_temperature` | 14 |
| `power_meter` | `power-meter.yaml` | `electrical_power` | 2 |
| `pressure_probe` | `pressure-sensor.yaml` | `outlet_pressure` | 12 |
| `flow_probe` | `flow-meter.yaml` | `flow_rate` | 13 |

There is no PLC device, alias measurement or unit 1 attachment. Both probes reuse
`temperature-probe-modbus.yaml`; the other instruments reuse their existing maps.
Every device exposes one float32 input measurement using FC04 at zero-based
registers 0–1, scale 1, big word order. Unit IDs scope these identical addresses.
The temperature instances have separate deadlines, values and RNG streams keyed
by device identity in the existing `InstrumentEngine`. Equal nominal intervals
do not imply shared state; no sampling-engine change is needed.

Attach all five existing Modbus maps to one `gateway_tcp` interface at
`127.0.0.1:5020`. No RTU interface, serial resource, translation layer or new device
definition is needed. Leave existing installations, default selection, maps,
sampling, model and presentation assets unchanged. Use `INTERFACE_BIND_HOST` to
bind the simulation listener to the acquisition address. A nondefault server port
can be set in this installation YAML; do not broaden existing override semantics
solely for this activity.
Add only the installation-local remote presentation bindings described in section
5. Simulation-host model values and controls retain their existing behavior.

### 2. Package the existing client implementation (FR-03/07)

Move reusable reader configuration/records, decoding, grouped reads and transport
factory into a small module under `src/industrial_simulator/acquisition/`.
Keep `scripts/read_modbus.py` and `monitor_modbus.py` as compatible entry points,
retaining documented imports, options, output, TCP/RTU support and connection
behavior. Preserve existing utility tests, including their injection seams.

Add a helper to construct per-attachment reader configurations from an already
resolved installation, avoiding repeated YAML resolution and any dependency on
server encoders or runtime state. Both CLI loading and remote mode use it.
The monitor's scheduling/retry policy is retained for the application poller;
do not embed the CLI's infinite loop or copy the decoder.
Add an optional stop predicate checked between grouped requests in
`read_measurements`, with unchanged behavior when omitted by existing callers.

### 3. Alternative runtime within the existing application (FR-02/03/05/07)

Add a concrete remote acquisition runtime selected by startup mode. It loads
static definitions and SVG through the existing catalogue but never constructs
`Engine`, `InstrumentEngine`, Modbus/RTU servers or OPC UA servers. Avoid a general
plugin/source framework. Adapt only manager operations that currently depend
directly on engine state: snapshot, lifecycle actions, control dispatch, runtime
construction and compatibility state aliases. Local runtime behavior is retained.

Proposed new environment options, subject to plan approval:

| Option | Proposed meaning/default |
| --- | --- |
| `MEASUREMENT_SOURCE` | `local` (existing default) or `remote-modbus` |
| `REMOTE_MODBUS_HOST` | Required explicit remote hostname/address in remote mode |
| `REMOTE_MODBUS_PORT` | 5020 |
| `REMOTE_POLL_INTERVAL` | 1.0 seconds; finite, positive |
| `REMOTE_STALE_AFTER` | 5.0 seconds; finite, positive and at least poll interval |

Use the existing factory/environment style and `SIMULATION_PATH`; require an
explicit compatible installation path in remote mode to avoid a misleading default
map. For this scope a compatible definition is a v2 installation with a single
Modbus TCP interface, all defined devices attached, and a nonempty validated
`remote_presentation` map referencing acquired measurements. Neither a PLC device
nor PLC aliases are required. Reject unsupported/ambiguous definitions before changing
the active runtime. Do not silently skip RTU/OPC UA or select a local source.
Keep the catalogue/selection mechanism; in remote mode identify incompatible
entries and reject their activation. Mode is fixed for the process lifetime, so
selection cannot accidentally start a local simulation.

Remote host/port override only the acquisition target, never a local bind. Reject
conflicting legacy server override options in remote mode with an actionable error.
Keep existing connection timeout (3 seconds) and retries=0; no new dependencies.

Remote Start/Stop start and stop acquisition only. Pause, Reset, equipment changes,
and server-interface toggles are unavailable and rejected by the backend, including
legacy routes and direct HTTP requests. Preserve generation guards, serialized
transitions, cleanup ownership and local lifecycle semantics. Endpoint absence at
startup is a recoverable acquisition state, not failed application activation.

### 4. Bounded acquisition and quality (FR-03/06)

Use one persistent synchronous PyModbus client in one owned worker, executing
device acquisitions sequentially away from the ASGI event loop. There is only one
poll in flight, no growing queue and no per-tick executor creation. All client I/O,
including close, has consistent worker ownership. Stop signals the worker, prevents
further requests and joins the in-flight bounded request before releasing runtime
ownership. Cancellation of an asyncio waiter must not leave a worker using a
closed/replaced client. Failed cleanup remains visible under existing manager rules.
The remote cleanup deadline must exceed the 3-second request timeout with a
scheduling margin (proposed 5 seconds); do not inherit the local 3-second cleanup
deadline unchanged. Check the stop predicate before every grouped read so Stop
during a request cannot trigger later groups or device requests. Retain a generic
multi-group reader fixture to verify this contract; no PLC is needed in this installation.

Acquire all five units with existing `read_measurements`. Publish completed device
results atomically; one failed device does not erase another device's successful
readings or stop future attempts. Distinguish protocol/device errors from transport
loss. On transport loss close the connection, mark remaining devices unacquired for
that cycle, and reconnect on a later scheduled poll. Device errors must not starve
other devices. No reconnect spin or burst catch-up: poll starts are at least the
configured interval apart and failures/overruns wait an interval before retry.
Retain the next-device cursor across reconnects and advance it after every attempt,
including a timeout. Resume at the next unit after reconnect, ensuring a silent
unit that disconnects the TCP client cannot starve later devices. Distinguish units
skipped due to transport failure from units actually attempted in diagnostics.

Snapshot additions are additive: source mode/read-only capabilities, effective
endpoint, connection/acquisition state, per-device unit ID/status/error, cumulative
success/failure counts, last attempt/success UTC timestamps, monotonic acquisition
age and response duration in milliseconds. Use bounded diagnostics and rate-limited
or transition-based logs. `/health` reflects remote readiness/degradation while
the observer and acquisition loop remain available during outages.
In remote mode `/health` returns 200 only while acquisition is running with fresh
successful readings for all configured devices; initial connecting, stopped,
degraded and disconnected acquisition return 503 with an explanatory status.
A stopped receiver is intentionally not ready, rather than a crashed process;
`/api/state` and the dashboard remain available in all these normal states.

Before a successful read, values are unavailable. A failed device acquisition
immediately makes its previous readings diagnostic/stale. Successful values also
expire when monotonic age exceeds `REMOTE_STALE_AFTER`, even while a later request
is blocked. Stop marks retained readings stale immediately. Retain last values and
success times only as labelled diagnostics; current-value fields become `null`.
Freshness is per device/measurement, not merely a global lifecycle flag.

These timestamps represent acquisition, not remote instrument sampling: ordinary
Modbus mappings expose no source timestamp/revision. Do not infer sample changes
from equal values or present locally counted polls as remote sample revisions.

### 5. Dashboard projection and controls (FR-04/05/06)

Retain the existing state envelope, equipment `values`, device measurements,
definition and schematic routes, WebSocket cadence and bounded Chart.js histories.
Existing `Visualisation` binds equipment variable names to SVG elements and charts;
it has no acquired-device projection. `DeviceMeasurement.source` describes simulation
sampling input, not a remote display contract. Inferring projection from that field
would create ambiguity for multiple instruments and hide the source choice.

Add an optional `remote_presentation` dictionary to v2 `Installation` and
`ResolvedInstallation`, defaulting to empty for existing definitions. Each key is
an existing equipment measurement name; each value is a strict pair `{device,
measurement}`. Keep the existing `Visualisation`, presentation YAML, SVG and model
definitions unchanged. Proposed manifest fragment (planning example only):

```yaml
remote_presentation:
  supply_temperature: {device: supply_probe, measurement: temperature}
  return_temperature: {device: return_probe, measurement: temperature}
  electrical_power: {device: power_meter, measurement: power}
  outlet_pressure: {device: pressure_probe, measurement: pressure}
  flow_rate: {device: flow_probe, measurement: flow}
```

The resolver validates target membership in equipment measurements (not controls),
device and measurement existence, a Modbus mapping on the selected TCP attachment,
and matching declared dtype/engineering units between source and target. Existing
duplicate-key YAML rejection ensures a target cannot have competing bindings;
reject ambiguous multiple wire mappings for a projected source. Report errors with
installation/target/device context before activation. Empty maps remain valid for
local installations but make them incompatible with remote presentation until
explicitly configured. No alias inference, formulas, arithmetic, unit conversion,
stream renaming, fallback priorities or general mapping framework is introduced.

Remote snapshots project only acquired source readings. Each equipment reading
inherits its instrument's freshness, timestamps, error and source identity, with
no second quality clock. Device cards keep all five identities and their own quality
metadata. Supply/return cards, existing four charts, and corresponding SVG text use
the bound instrument values; outlet pressure populates its existing card/SVG text.
Do not add a pressure chart unless already configured. In this installation,
inlet pressure, compressor/pump states, fault code, setpoint, speed and operating
hours have no acquisition source and remain `null`/unavailable, even when a value
could be guessed from flow/power. Do not populate remote controls from YAML initial
values. An unknown fault code is not an all-clear indication.

Local runtime ignores `remote_presentation` when producing measurements and retains
the existing equipment model overview, independently sampled instrument cards and
equipment controls. No PLC behavior or tests in other installations are removed.

Show remote mode/read-only state, effective endpoint, aggregate status and per-device
diagnostics in the current layout. Render unavailable/stale values as explicit text
or a labelled dash, never zero or a false stopped state. Remove active/fault styling
for unknown Boolean/status values and visibly indicate unknown state. Insert chart
gaps for missing/stale values, disable gap spanning, and append only new acquisition
results rather than duplicating every WebSocket refresh. Use observer elapsed time
or UTC acquisition time with a clear label; do not claim remote simulation time.
Hide/disable unsupported controls and relabel Start/Stop for acquisition. A browser
disconnect must also make the visible readings noncurrent while reconnecting.

## Expected files

- Add the `chiller-network` installation and acquisition package (shared reader
  code plus remote polling/snapshot implementation).
- Extend `configuration/installation.py` with the optional strict remote projection
  pair/map, resolved propagation and cross-reference validation. Do not change
  existing `Visualisation` semantics or schema version.
- Modify `runtime.py`, `web/app.py` and the existing Modbus scripts narrowly for
  runtime selection, ownership, configuration, guards and reusable client imports.
- Modify `web/static/app.js`, `index.html` and, if needed, a few status styles in
  `style.css`. Reuse existing model/presentation/SVG files unchanged.
- Extend existing composition/catalogue, reader, lifecycle/API and browser tests;
  add focused remote unit/integration tests. Update fixed catalogue counts for the
  additional installation rather than weakening assertions.
- Update README, architecture, development, client-testing and interface-map docs;
  add `docs/distributed-chiller.md` for local operation and
  `docs/deployment/chiller-network-raspberry-pi.md` for subsequent human deployment.
- Add implementation, independent review/corrections and acceptance reports under
  `docs/reviews/`. No changes to dependencies, Core, deployment automation or
  Analytics or existing installation protocol configurations are expected.

## Explicit Analytics correspondence and integration boundary

The correspondence below is based on the inspected local Analytics demo files,
not an archive interoperability test. Preserve underscore equipment/device names
inside the simulator and document the hyphenated canonical streams separately.
Canonical sensor IDs are Analytics context identities, not Modbus unit IDs and
not new physical sensor identities established by this simulator activity.

| Device.measurement | Equipment presentation | Canonical stream | Analytics sensor/channel | Simulator unit → Analytics token | Instrument interval/rate (both demos) |
| --- | --- | --- | --- | --- | --- |
| `supply_probe.temperature` | `supply_temperature` | `supply-temperature` | `temperature-001` / `temperature` | `°C` → `degC` | 0.5 s / 2 Hz |
| `return_probe.temperature` | `return_temperature` | `return-temperature` | `temperature-002` / `temperature` | `°C` → `degC` | 0.5 s / 2 Hz |
| `power_meter.power` | `electrical_power` | `electrical-power` | `power-001` / `power` | `kW` → `kW` | 0.5 s / 2 Hz |
| `pressure_probe.pressure` | `outlet_pressure` | `outlet-pressure` | `pressure-001` / `pressure` | `bar` → `bar` | 1.0 s / 1 Hz |
| `flow_probe.flow` | `flow_rate` | `water-flow` | `flow-001` / `flow` | `m³/h` → `m3/h` | 0.2 s / 5 Hz |

Future integration must reconcile the following explicitly:

- Units above are equivalent engineering quantities with different display tokens,
  not numeric scale conversions. Keep existing Modbus scaling/UI units; future
  archive metadata must deliberately normalize tokens.
- Unit IDs, FC04/register 0/float32/big word order match the Analytics metadata.
  Analytics currently records the power meter on port **5021**; this reference
  exposes **every** instrument on `gateway_tcp:5020`. Document this endpoint
  difference for later adapter/metadata configuration; do not modify Analytics now.
- Profile/device names agree with the demo, but canonical streams, physical sensor
  IDs, channels, quantities and asset/site/acquisition-system identity are distinct
  concepts. Analytics uses `demo-site`, `n3-master`, `chiller-001`; these must not be
  silently equated to installation `chiller-network` or hostname `nexus-n3-master-02`.
  Future metadata/context versions must describe actual deployment and endpoints.
- Instrument cadences match Analytics nominal 2/2/2/1/5 Hz. The supply/return/power
  model signals themselves update at 1 Hz; the independent instruments still sample
  at 2 Hz and add their own noise. Current remote polling defaults to **1 Hz**, so
  it does not collect every instrument sample. Use 0.2-second polling for local
  observation of the fastest nominal stream, without claiming guaranteed sample
  completeness or simultaneous acquisition. Modbus supplies latest values only;
  neither faster polling nor equal values establishes sample identity.
- Modbus carries float32 values while Analytics demo archives declare float64
  numeric cells generated directly and rounded to six decimals. Decoded float32
  values may be represented as Python/CSV float64 without restoring lost precision.
  Do not expect byte/value parity with synthetic Analytics trajectories, seeds,
  injected scenarios, clock offsets or ground truth.
- UTC acquisition-completion timestamps and monotonic freshness are host observations,
  not device sample times or ClockMesh synchronization. Future archive integration
  must define exact integer `timeline_ns`, timing provenance and uncertainty;
  source timestamps remain absent when not provided. Do not fabricate nanosecond
  accuracy from millisecond timestamp text or claim synchronized streams.
- Analytics requires five-minute UTC archive windows, manifests, stable identities,
  per-sensor CSV/metadata, context versions, diagnostics, missing-data semantics and
  atomic immutable publication. This activity adds none of those outputs. Matching
  five stream names/rates does not establish archive, graph, adapter/plugin or
  analytics interoperability. Recording integration and contract verification are
  separate later activities; synthetic provenance must remain explicit.

Put this table and reconciliation list into the operational/reference documentation
during implementation. Do not add a runtime Analytics dependency or extend the
remote presentation map into archive metadata machinery.

## Local verification and acceptance evidence

Use existing pytest/pytest-asyncio/httpx and Chrome/CDP infrastructure, temporary
configuration copies and dynamically allocated loopback ports. No hardware or
external endpoint is involved. Keep tests focused on contracts and failure paths.

| Requirement/evidence | Planned verification |
| --- | --- |
| Revised FR-01, inventory/maps/units | Assert exactly the five independent device identities, no PLC/alias, exact unit IDs 11/14/2/12/13 and shared `gateway_tcp`; all five real FC04 reads on one listener, input addresses 0–1, float32/big/scale 1 and declared units; no PLC dependency or new unit 1 expectation |
| FR-02, headless/sampling | Run host with no browser, acquire all devices; verify both temperature bindings, independent values/deadlines/RNG/noise and deterministic reset; perturb one probe in a temporary test copy and establish the other is unaffected; compare wire readings with paused device snapshots rather than model values |
| Revised FR-03/04, authoritative source | Separate host and acquisition application processes; real TCP; assert no engine/server construction or PLC/alias dependency in receiver; use distinct supply/return wire readings and values different from model initial values to verify exact explicit projection and source quality inheritance |
| Projection validation | Reject unknown target/device/measurement, control targets, incompatible units/types, duplicate targets and unmapped/ambiguous wire sources before activation; existing local definitions without the optional field still load and behave unchanged |
| Equipment changes propagate | Change pump/setpoint/fault through simulation host controls; wait for equipment and independent instrument schedules; verify receiver tracks acquired values only, with each instrument's timing and quality |
| Missing data and isolation | Exercise initially absent endpoint, missing/unresponsive unit, short/error response and unmapped presentation values; assert null/quality, unaffected devices and no locally generated fallback |
| FR-05 | Direct API attempts against every mutation/lifecycle route and UI disabled controls; Start/Stop affect receiver only; host controls remain operational |
| FR-06 | Disable/re-enable host TCP interface and stop/restart host; verify timestamps, counts, response durations, stale aging during blocked reads and automatic fresh recovery |
| Bounded ownership | Slow reads, polling overruns, silent first instrument with later units responding, Stop during a request, generic multi-group reader stop check, repeated start/stop/selection and shutdown; check fairness, no further requests after Stop, no overlaps, abandoned workers/sockets or late updates from old generations |
| Dashboard | Real Chrome on receiver: visual screenshot inspection; five instrument cards and five corresponding equipment cards/SVG values, existing four charts, independent supply/return values; no inferred pump/compressor/fault status or setpoint; inlet pressure/speed/hours unavailable; device failure/staleness affects only its projected target/chart, followed by recovery; no JS errors |
| Analytics correspondence | Check the documented five-stream table against simulator definitions/maps; explicitly record the power-port, unit-token, cadence/polling, precision, timestamp and archive boundaries; no Core/Analytics execution or end-to-end compatibility claim |
| FR-07 | Full existing suite covering legacy/v2 simulation, selection/rollback, TCP/virtual RTU/OPC UA, client CLI behavior and browser interactions; retain all existing PLC-specific tests and verify local model overview/controls with the new optional map present |

Record exact commands, environment, counts, elapsed times, relevant snapshots and
screenshots in the implementation report. Verify installed-package imports without
depending on repository `scripts/` being on `sys.path`. Reuse the current environment;
any unavailable build tooling is a reported limitation, not permission for external
dependency installation. Shut down all locally started processes/resources.

## Documentation and operational handoff

Document exact implemented options, defaults, freshness semantics and Start/Stop
behavior. Include two-instance loopback commands, five explicit reader commands
with `--interface gateway_tcp --device ...`, interruption/recovery steps and shutdown.

The separate human-operated deployment guide will cover SCP of the accepted source
(excluding the workstation virtual environment), Python 3.11+ environment creation,
locked runtime dependencies and local package installation. Prepare dependencies
while the Pi has internet access before moving it to the isolated acquisition
network; any offline wheel alternative must use matching Pi OS/Python/ARM64 artifacts.
Do not copy the workstation's environment to the Pi. Use the existing foreground
application with `SIMULATION_PATH` and `INTERFACE_BIND_HOST=10.42.20.50` on
`nexus-n3-master-02`, and remote acquisition of `10.42.20.50:5020` on `rs-app-server`.
Explain optional web binding separately and use an SSH tunnel only as a documented
human operation if needed. No new service is necessary for engineering acceptance.

Include all five unit checks, dashboard observation, orderly stop/restart, physical
cable interruption/recovery procedures and expected diagnostics. Do not prescribe
switch/VLAN/address changes; established connectivity is an external prerequisite.
All SCP/SSH/hardware commands are instructions for later human execution only.

## Risks, decisions and limits

1. Blocking client cancellation is the main ownership risk. A request may take
   up to the existing timeout; stop must wait for actual worker exit, stop between
   requests, and never rely on cancelling `to_thread` to stop synchronous I/O.
2. One missing unit can lengthen a cycle; sequential requests intentionally favor
   bounded resources over parallelism. Poll interval is a minimum scheduling
   interval, not guaranteed delivery latency. Document and measure local behavior.
3. Modbus offers neither cross-request atomic snapshots nor instrument source
   timestamps. Verify values under paused/controlled host state when exact equality
   matters. Ordinary polling cannot prove delivery of every independent sample.
4. An unchanged value can still be freshly acquired; a responsive server with a
   paused model is not a communication failure. Do not mislabel either condition.
5. Explicit process-wide mode and single-interface remote compatibility keep scope
   small. Multi-endpoint/RTU/OPC UA remote acquisition and remote equipment control
   are deferred by design, not silently approximated.
6. Backend compatibility aliases and CLI monkeypatch tests constrain refactoring;
   retain existing local inspection/import contracts where practical and document
   intentional remote-only absence of an engine.
7. Browser tests currently contain fixed catalogue sizes, so the additional
   installation also requires updating corresponding expected inventory.
8. No Pi/ARM64 execution, Ubuntu package installation, real Ethernet/VLAN behavior,
   physical interruption, long-duration endurance, reboot persistence or hardware
   performance is established locally. Deployment readiness is conditional on the
   subsequent human-led validation, not a claim that deployment has occurred.
9. Independent instrument projection intentionally differs from the local model
   overview: remote values include instrument noise and schedules. This is required
   acquisition behavior, not a reason to synthesize model-equivalent fallback values.
10. The reference aligns the five measurement streams with Analytics; full Core,
    archive, ClockMesh, graph and Analytics compatibility remains unverified and
    outside this implementation scope.

No unresolved architectural question requires hardware access. The proposed mode
options, remote compatibility boundary, freshness policy and worker ownership are
explicit design decisions for independent review and human approval.

## Gates

1. Independently review this plan against the activity requirements; record findings
   and resolve confirmed planning issues without beginning implementation.
2. Obtain explicit human approval of the reviewed plan.
3. Implement approved scope, perform local verification and complete documentation
   and an implementation report.
4. Independently review implementation, correct confirmed findings and record any
   proposed deferrals for human disposition.
5. Produce independent acceptance with requirement-level evidence and a clear
   separation of locally verified results and physical-validation prerequisites.

No deployment, SSH/SCP execution, network configuration change, external operational
action, git push or release publication belongs to any engineering step above.
