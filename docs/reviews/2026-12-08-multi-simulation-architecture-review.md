# Multi-simulation and industrial interface architecture review

Date: 2026-12-08  
Status: proposal for review; no implementation authorised by this report  
Inspected checkout: `e528dfa929307fdb4d421eb5c3220f80d460c1c7`

## 1. Executive summary

The existing simulator can evolve through targeted refactoring. Its execution engine already runs independently of browsers and protocol requests, behaviours are equipment-independent, and the Modbus implementation uses a real library server with tested encoding and connection recovery. None of these needs a rewrite.

The next iteration needs three foundations:

1. A small application-owned simulation manager that discovers configurations, owns one active runtime, and serialises selection, lifecycle actions and interface changes.
2. A resolved configuration that separates equipment state, instrument observations, device identity and interface mappings. Reuse a few explicitly referenced YAML files instead of adding inheritance or expressions.
3. A browser contract containing active configuration identity and a runtime generation, so switching replaces controls, measurements, SVG, charts and interface information consistently.

Keep the verified chiller as a compatibility fixture. First deliver browser selection between the two existing simulations using the current Modbus TCP adapter. Then introduce composition and prove a mechanically migrated chiller has identical behaviour and wire representations. Add multiple devices/interfaces with Modbus TCP before undertaking OPC UA, an investigated IO-Link master network interface, and Modbus RTU as separate stages.

Switching cannot be a seamless network transaction when configurations reuse a TCP port or serial resource. Validate and prepare before interruption, then release the old runtime, start the candidate and publish its identity only after startup succeeds. On startup failure, clean up the candidate and attempt to restore the previous runtime. If cleanup or restoration fails, show an explicit failed state and prevent further conflicting activation. Never advertise the requested configuration as running merely because its YAML parsed.

### Evidence boundary and checkout discrepancy

The context describes reusable acquisition and monitoring utilities. In this checkout, [scripts/read_modbus.py](../../scripts/read_modbus.py) contains only the original fixed-address single-read `main()`; `scripts/monitor_modbus.py` and their additional tests are absent. [pyproject.toml](../../pyproject.toml) also contains only the original `src` test import path. The earlier utility work cannot be assessed as present code. Preserve the existing reader, and reconcile the utility changes before migrating their YAML contract; do not silently recreate or overwrite them as part of the architecture work.

This review inspected source, both YAML definitions, the SVG/browser files, all existing tests, README, architecture/configuration/equipment/client/deployment guides, dependency pins and the initial implementation report. The repository was clean at the start. The existing unit suite was executed read-only with cache/bytecode generation disabled: **37 passed in 0.33 seconds**. TCP integration tests, browser checks and Docker execution were inspected but not rerun in this review. The previous report's 46-test result is historical evidence, not a new full-suite result. The user's manual interoperability verification is accepted as baseline context.

## 2. Current architecture

| Component | Actual responsibilities and source | Implication for evolution |
| --- | --- | --- |
| Configuration | [configuration/__init__.py](../../src/industrial_simulator/configuration/__init__.py), `Simulation`, `Measurement`, `Modbus`, `Simulation.valid()`, `load()`; lines 49–165 and 178–199 | Strict schema, safe YAML, ordered references, interval/range/overlap and SVG checks. One document currently combines equipment, instrumentation, protocol and presentation. |
| Execution/state | [engine/__init__.py](../../src/industrial_simulator/engine/__init__.py), `Engine.reset()`, `_update()`, `advance()`, `snapshot()`, `run()`; lines 7–65 | Independent deadlines, seeded RNG, synchronous tick publication, monotonic runner. No web/protocol imports. Stores the whole `Simulation` although it uses only execution fields. |
| Behaviours | [behaviours/__init__.py](../../src/industrial_simulator/behaviours/__init__.py), `evaluate()` | Six declarative behaviours; suitable for preserving equipment dynamics and small instrument variations. |
| Modbus TCP | [protocols/modbus/__init__.py](../../src/industrial_simulator/protocols/modbus/__init__.py), `encode()`, `ReadOnlyContext.getValues()`, `ModbusInterface.set_enabled()` | Read-only FC02/03/04, explicit binary formats and word order, request-consistent values, object-owned server lifecycle. Reads mappings through the engine's full configuration. |
| Application host | [web/app.py](../../src/industrial_simulator/web/app.py), `create_app()` and nested `lifespan()`; lines 25–50 | Loads one file, constructs one engine/interface and owns one task. Route closures retain these objects for process lifetime. |
| HTTP/WebSocket | [web/app.py](../../src/industrial_simulator/web/app.py), `state()`, `definition()`, `simulation()`, `controls()`, `modbus()`, `visualisation()`, `websocket()` | Working single-runtime observer/controller API. A `running` boolean distinguishes only advancing versus paused. |
| Browser | [web/static/app.js](../../src/industrial_simulator/web/static/app.js), `setup()`, `render()`, `connect()` | Generic control cards and SVG bindings, bounded chart history, but one-time construction and hardcoded Modbus status/map presentation. |
| Equipment | [chiller YAML](../../simulations/chiller/simulation.yaml), [chiller SVG](../../simulations/chiller/visualisation.svg), [test-bench YAML](../../simulations/test-bench/simulation.yaml) | Two simulations already exist. Test bench demonstrates random/periodic signals and a generic visual view, but selection requires a new process/config path. |
| External client | [read_modbus.py](../../scripts/read_modbus.py), `main()`; lines 6–21 | Independent `struct` decoding of fixed chiller addresses. No server-state dependency; no reusable YAML reader or monitor present here. |
| Deployment | [__main__.py](../../src/industrial_simulator/__main__.py), [Dockerfile](../../Dockerfile), [compose.yaml](../../compose.yaml) | One worker, startup `SIMULATION_PATH`, one published Modbus port, read-only simulation directory, non-root container and HTTP health check. |

Current data flow is YAML → engine values → Modbus requests and web snapshots. A browser is not necessary for execution. The value dictionary is replaced only after a synchronous update; a Modbus request captures one dictionary reference and encodes its words without awaiting. This is a useful consistency guarantee for a single event loop. It is not a guarantee of matching revisions across separate requests or across network protocols.

The current lifecycle `start` resumes time advancement; it does not create a new task. `pause` sets `engine.running = False` but leaves the runner and Modbus sockets alive. `reset` restores seed, values, controls and elapsed time and resumes execution. The equipment's `enabled` control changes simulated operating conditions; it does not stop the simulation host. No API action currently implements a resource-releasing simulation stop.

## 3. Requirements assessment

| Required capability | Present support / confirmed limitation | Scale and recommended next action |
| --- | --- | --- |
| Discover and select simulations in browser | Two files exist; no catalogue, selection route or dropdown | Small catalogue extension plus targeted host/frontend refactoring |
| Load/switch without process restart | `create_app()` closes over one config/engine/interface/path | Targeted lifecycle refactoring; essential first stage |
| Start, stop, pause, reset | Start/pause/reset work; no distinct stop or transition states | Extend manager semantics while retaining current pause/reset behaviour |
| Browser-independent continuous execution | Already supported by lifespan task | Preserve ownership in backend manager |
| Equipment model reused by installation variants | All definitions currently occupy one strict `Simulation` | Targeted schema/resolver work; no model rewrite |
| Separate instrument rates/noise | Per-measurement rates/noise exist; no device-owned measurement namespace | Add instrumentation sampling over shared model state |
| YAML-defined independent devices | No device schema/identity/source bindings | Add device instances/templates and explicit bindings |
| Multiple Modbus devices per listener | Library context already constructed with a device-ID dictionary, but only one entry | Small adapter extension once device state/mapping scopes exist |
| Multiple independently controlled interfaces | One `modbus` object/status/toggle | Targeted collection/lifecycle/API extension |
| OPC UA | No implementation/dependency | Separate protocol project after device foundations |
| IO-Link master network interface | No implementation or selected network contract | Separate investigation before schema/adapter implementation |
| Modbus RTU | Library family supports serial servers; application has no RTU transport | Separate serial feasibility and integration stage |
| Generic presentation for devices/protocols | Controls/SVG generic; map/status assume one Modbus interface | Small plain-JavaScript refactoring, no frontend framework |
| Baseline client and deployment compatibility | Fixed chiller client and single-port Compose work | Preserve old wire map; make multi-endpoint/deployment choices explicit |

The combined work is more than adding a dropdown, but does not justify replacing the engine, numerical behaviours, FastAPI or PyModbus.

## 4. Architectural findings

### F1. Runtime ownership belongs above the web route closures

**Current / evidence:** `create_app()` loads at line 27 and constructs engine/interface at lines 32–33. `state()`, control handlers and the SVG route close over those particular objects. `app.state` also exposes them for tests. The nested lifespan creates/cancels exactly one task.

**Required / limitation:** Selection must replace the complete runtime while the HTTP application and WebSocket observers remain available. Mutating `app.state.engine` alone would not update the existing closures. This is a confirmed coupling, not evidence that the underlying engine cannot support another configuration.

**Recommendation:** Introduce a small `SimulationManager` and an `ActiveSimulation` resource owner. Routes resolve the active runtime through the manager on each request. The application lifespan starts/stops the manager; the manager owns engine tasks, protocol instances, resolved assets, generation and last transition error. Keep one active runtime and one lifecycle lock. Retain the single-worker deployment.

**Affected / risk / scale:** `web/app.py`, a small new runtime module, API tests. Targeted refactoring. Retaining an old closure, callback or task would expose stale measurements after selection; exercise repeated switches with connected observers.

### F2. Discovery needs a catalogue of installations, not arbitrary YAML loading

**Current / evidence:** The only selection mechanism is `SIMULATION_PATH` or `create_app(config_path)`. [new-equipment.md](../new-equipment.md) explicitly starts a process with a different path. `load()` validates one document and its sibling SVG.

**Required / limitation:** Users must discover valid choices and see useful errors for invalid choices without losing the control UI. Future model/template/mapping YAML files must not become selectable installations.

**Recommendation:** Scan a configured simulation root for installation entry files named `simulation.yaml`, supporting existing directories. For v2 require an installation document kind. Return stable ID, name, description, availability and validation error per entry. Sort deterministically; reject duplicate IDs rather than choosing whichever file is found first. Resolve user selections by catalogue ID, never by browser-supplied filesystem path. Refresh on request/manual refresh; filesystem watchers and hot reload are unnecessary.

**Affected / risk / scale:** Configuration loader/resolver, new catalogue helper, web selection view, container root setting. Small extension. Bound all referenced paths, including symlinks, to configured content roots. Invalid entries must not hide valid ones; refresh must not mutate a running resolved configuration. Revalidate the selected entry immediately before activation to handle files changed since discovery.

### F3. Equipment state and instrument observations currently coincide

**Current / evidence:** `Measurement` contains metadata, interval, initial value and behaviour. `_update()` calculates all measurements in one ordered dictionary. The chiller supply temperature is both a dynamical signal and the value reported to clients. `evaluate()` already handles noise, references and state rules.

**Required / limitation:** A PLC and independent temperature probe may observe the same water temperature at different sample rates with different noise. Adding a different register map alone cannot represent those separate observations. Today there is no distinction between source state and sampled device state.

**Recommendation:** Keep model signals and controls as the underlying state. Add device measurements that either alias a model signal or sample an explicit source at their own interval with optional instrument noise/bounds. Sample once in backend execution, then publish the same result to web and every attached protocol. Do not generate noise in a protocol read callback or browser. Use one backend tick: advance model signals, update due instrument readings, publish one snapshot. Initially allow model-to-device source bindings only; no general cross-device dependency language is needed.

**Affected / risk / scale:** Configuration, a small instrumentation helper, runtime tick/state publication and consumers. Targeted refactoring. Preserve the existing model's declaration order, noise draws and frequencies first; moving its noise into new sensor layers would change verified sequences. Identity aliases must add no new noise, delay, rounding or sampling drift. Explicit new sensors may intentionally add their own noise to an already noisy source; document that choice instead of silently removing baseline noise.

### F4. Device identity must be distinct from transport addressing

**Current / evidence:** `Modbus` has one `unit_id`. `ModbusInterface.set_enabled()` line 68 supplies `{unit_id: ReadOnlyContext(engine)}`. `ReadOnlyContext` reads the entire simulation map. There is no device identifier or instrument namespace.

**Required / limitation:** One listener can represent several addressed devices; an independent power meter may instead use its own listener. Device addresses are interface-local, and a sensor behind an IO-Link master need not have an independent network socket.

**Recommendation:** Model a device instance with stable ID, identity metadata and measurements. Interface attachments assign protocol addresses and mappings. A Modbus TCP interface represents one listening socket with a dictionary of unit-specific contexts; another TCP interface represents another socket. Validate unit uniqueness within a listener and register overlaps within `(interface, unit, table)`, rather than globally. A duplicate address in another device/table is legitimate. Keep transport-specific details out of the model.

**Affected / risk / scale:** `Modbus`, `Simulation.valid()`, `ReadOnlyContext`, server construction, API device views. Small adapter extension after targeted schema/state work. Tests must prove two units can use the same register address without leaking one another's values. A TCP endpoint is a logical host identity; independent devices do not automatically require separate IPs or containers.

### F5. The snapshot boundary is useful, but consumers reach through it

**Current / evidence:** `getValues()` captures `engine.values` and then consults `engine.config.modbus.mappings` at lines 27–32. `state()` combines an engine snapshot with one interface status. `_update()` replaces values without awaits. There are no independent instrument snapshots or sample timestamps.

**Required / limitation:** All interfaces and the browser need consistent access to model and sampled-device values without knowing engine configuration structure. Separate devices may legitimately have different sample ages.

**Recommendation:** Pass each adapter an explicit configuration and a read-only snapshot accessor; pass each Modbus context only its device mappings/value view. Preserve synchronous capture and encoding for a whole request. Include runtime generation, publication revision, simulated elapsed time and per-reading last-sampled simulated time. Store actual sampled readings centrally; protocol encodings/caches, if needed, are derived views. Web timestamps and protocol publication timestamps must not pretend an unchanged sensor value is a newly generated sample.

**Affected / risk / scale:** Engine snapshot/adapter boundary, runtime state and web API. Small interface change with targeted instrumentation additions. Future asynchronous OPC UA publication can lag the newest snapshot; record the revision/time used and do not claim atomicity across protocols. Threaded or blocking future libraries require an explicit event-loop bridge, not direct concurrent access to mutable engine dictionaries.

### F6. Existing interface lifecycle is a good starting point, not a host transaction

**Current / evidence:** `set_enabled()` uses an asyncio lock, explicit server objects, start failure cleanup and shutdown; existing tests cover listener recovery and occupied ports. It manages one interface only. Its `enabled` status is derived from `self.server is not None`; no desired-versus-actual/error state exists.

**Required / limitation:** Startup can succeed on one interface and fail on another. Shutdown may fail or be cancelled. A switch may need the same port as the active simulation. Serial endpoints may remain held by another process. These are future orchestration risks; current multi-interface behaviour cannot be tested because it does not exist.

**Recommendation:** Retain object-owned PyModbus startup/shutdown. Add only a small common lifecycle surface: async `start()`, async idempotent `stop()`, and `status()`. Status should distinguish desired enabled state, actual stopped/starting/listening/failed state, last error, endpoint and resource ownership. The runtime starts adapters in deterministic order and unwinds successful starts in reverse order. Stop every resource even if another cleanup fails, report all failures, and bound waits. Do not use global server-stop convenience helpers for multiple listeners.

**Affected / risk / scale:** Runtime manager and Modbus wrapper; a static factory mapping implemented types to constructors is sufficient. Targeted refactoring. Do not add a dynamic plugin bus, protocol-neutral mapping DSL or implementations for unsupported protocol types. A serial interface has no TCP client-connection count; UI status must allow protocol-specific details.

### F7. Failure visibility must extend beyond HTTP health

**Current / evidence:** `/health` checks the engine task and returns 503 when it has failed. `test_failed_engine_health_and_cleanup()` confirms shutdown eventually closes the interface. During normal request service, however, there is no task completion supervisor: failure of `Engine.run()` does not itself call `interface.set_enabled(False)`. The UI interprets `engine.running` as running, not task health.

**Required / limitation:** It is possible, if the engine task raises, for an existing listener to serve its last values until application teardown. This is a conditional, code-supported concern; this review did not reproduce a live failure. Adding selection should not multiply that ambiguity.

**Recommendation:** Supervise the active task. Unexpected completion marks the runtime failed, freezes diagnostic last values, closes interfaces and notifies observers. If a deliberately disabled interface is the only issue, leave model execution running. If an enabled interface fails unexpectedly, show a degraded runtime and that interface's error, retaining unaffected interfaces. Initially, any configured-enabled interface failing during activation fails the activation as a whole; optional-interface startup policy is unnecessary in the first iteration.

**Affected / risk / scale:** Manager, health/state endpoints, browser status and failure tests. Small supervisory extension. Retain the existing successful `/health` response and 503 for unexpected active-runtime failure. Explicitly idle, paused, intentionally stopped or intentionally interface-disabled states should not be misreported as crashes. Keep detailed readiness/interface state in the runtime API; the Docker health contract must be documented. Compose's restart policy alone is not an interface recovery mechanism.

### F8. Frontend switching requires generation-aware reconstruction

**Current / evidence:** `setup()` fetches config once, appends DOM/SVG nodes and creates charts. `render()` assumes every incoming key already has a card and reads `current.modbus`. History is cleared only when elapsed time decreases. `connect()` reconnects WebSockets without fetching a new definition. Modbus map/status labels are coded explicitly.

**Required / limitation:** A same-time switch or reset can retain wrong charts, controls and SVG; new keys can target missing DOM nodes. These failures would arise if switching were added without frontend changes; they are not current single-simulation failures.

**Recommendation:** Include an active installation ID and generation in definition/state responses. On generation change, disable controls, destroy old Chart.js instances, clear cards/map/device lists/SVG/history, fetch the matching definition and rebuild, then render only matching-generation snapshots. Use one WebSocket for host status and current state. On reconnect, resynchronise definition and generation. Discard out-of-order HTTP/asset results. Controls, resets and toggles carry the expected generation so a delayed command cannot affect the next simulation. Increment generation on reset as well, so histories clear even while paused at elapsed zero.

**Affected / risk / scale:** Plain `app.js`, HTML selector and device/interface panels, API payloads. Small frontend refactoring. Render generic device cards and interface details, retaining a Modbus-specific register table renderer only for Modbus interfaces. Reuse existing SVG bindings; support source namespace plus variable, rather than chiller-specific JavaScript. No editor or frontend framework is needed.

### F9. Composition needs versioning and origin-aware asset resolution

**Current / evidence:** Strict `extra='forbid'` rejects new fields. References are permitted only to controls/earlier measurements. `load()` requires SVG paths within the one simulation directory. There is no schema version or resolver. The current model and visualisation are otherwise already external files.

**Required / limitation:** Several installation files should reuse chiller behaviours and SVG, instrument templates and protocol maps without repeated model definitions. Simply adding `../` includes would conflict with current asset validation and can lose the origin of relative paths.

**Recommendation:** Accept unversioned documents as v1 and add a deliberately small v2 composition format. Resolve one equipment file, direct device-template files, direct mapping files and one presentation file into a fully validated in-memory installation. Reject unknown versions and unsupported interface types before touching active resources. Keep source-file origin for diagnostics and asset resolution. Use direct explicit references under allowed roots, not recursive inheritance, arbitrary YAML tags, templating, expression evaluation or general deep merging. Keep duplicate-key detection and duplicate identity errors explicit in the new loader.

**Affected / risk / scale:** Configuration models, resolver tests and content layout. Targeted refactoring. PyYAML `safe_load` alone does not reject duplicate mapping keys; do not describe the existing validation as already providing that guarantee. Shared file changes affect every referencing installation at its next load; pin review fixtures and show a resolved-content fingerprint with the active generation.

### F10. Compatibility includes external tooling and deployment assumptions

**Current / evidence:** The inspected reader uses fixed addresses and CLI overrides, while Compose publishes one TCP port and sets global `MODBUS_HOST`. Tests instantiate `Engine(config)` and `ModbusInterface(engine)` directly. The initial docs state that changing definitions requires restarting. The existing Apache-2.0 [LICENSE](../../LICENSE) is present although the old implementation report says no project licence was selected; that documentation discrepancy is separate from application architecture.

**Required / limitation:** The verified map must remain stable. New installation schemas can break a YAML-driven reader even while the server's wire protocol stays compatible. Applying a single environment port/unit override to every interface would create collisions.

**Recommendation:** Keep the existing v1 chiller and reader path supported, translate v1 into one model/device/interface internally, and retain legacy constructors as thin compatibility wrappers where practical. Reconcile the missing utility work before adapting it. A future YAML-driven external reader may share static schema/resolution helpers if these import no runtime/server code, but decoding must remain independent of the server encoder and acquisition must stay external. Add explicit interface/device selection when a manifest is ambiguous; never silently select the first endpoint.

**Affected / risk / scale:** Resolver, legacy API/constructors, utilities when present, docs, Docker/Compose and tests. Small compatibility adapters plus targeted migration. Keep existing env overrides for unambiguous single-TCP installations. Reject ambiguous global port/unit overrides for multi-interface configurations; use explicit installation endpoints or narrowly scoped deployment settings. Additional listeners need explicit container port publication. Keep the existing read-only content mount and one worker. Do not introduce a broker or database to solve lifecycle ownership.

## 5. Recommended target architecture

### Ownership and boundaries

```mermaid
flowchart TD
    C[Installation catalogue] --> R[YAML resolver and validation]
    R --> M[Simulation manager]
    W[FastAPI and WebSocket observers] <--> M
    M --> A[One active simulation runtime]
    A --> E[Equipment engine and instrument sampling]
    E --> S[Authoritative published snapshot]
    A --> I[Owned interface instances]
    S --> I
    S --> W
    I --> X[Independent industrial clients]
```

This is one process and one asyncio event loop. There is no message bus between the boxes; these are component responsibilities and ordinary function calls.

A proportionate module evolution is:

```text
configuration/             existing types, plus catalogue/resolution helpers
engine/                    existing behaviours/scheduler, plus device sampling
runtime.py                 manager and active-runtime resource ownership
protocols/modbus/           existing TCP wrapper, explicit device-map/state inputs
web/                       existing FastAPI/plain-JavaScript observer/controller
simulations/               existing v1 entries plus reusable v2 definition files
```

Do not create all anticipated protocol packages now. Add OPC UA, the chosen IO-Link interface and RTU modules only in their respective projects. Keep concrete adapter constructors in a small factory; extract a Python typing protocol only when it improves checking of `start/stop/status`. There is no need for dynamic protocol discovery, a process per sensor, multiple simulation engines per protocol or a general service container.

### State and sampling

The active runtime owns one authoritative publication containing model values, controls and device measurements. A device can appear through several supported attachments; those attachments observe the same sampled reading. Separate instruments sampling one model source have separate readings and can legitimately disagree because of sampling time/noise. The browser should distinguish model state from instrument readings rather than labelling both as the same sensor.

Use stable namespaces in resolved state, for example `model.supply_temperature`, `devices.plc.supply_temperature` and `devices.supply_probe.temperature`. These are identifiers, not executable paths or expressions. Keep the existing flat `values`/`controls` view for the legacy chiller contract, mapping it unambiguously to model values or identical PLC aliases.

Preserve `Engine.advance(dt)` for deterministic synchronous tests. The manager controls task ownership, while the engine/instrumentation step owns all simulation-time scheduling. Disabling an interface changes connectivity only; device sampling and model execution continue. Pausing freezes both model and instrument simulated-time updates, retaining live protocol endpoints and their latest values. A faster client poll does not generate additional samples.

The baseline model retains its current seeded RNG and evaluation order. New sampled device instances use independent RNG streams, from explicit seeds or a documented stable digest of installation seed and device ID. Do not use Python's process-randomised `hash()`. Adding an unrelated sensor must not perturb the chiller or existing sensor sequences. This is a new requirement to test; the current single RNG does not provide it if sensor draws are simply appended to its update list.

Initialize a sampled instrument from its source at simulated time zero, then follow its own deadlines. Alias measurements instead reflect the model's existing initial/on-change/update semantics without consuming random draws. Require the host tick to support the requested sample intervals, as the current validator does; do not silently lower intervals or add a background poller per device. Keep delayed-tick policy explicit and preserve current skip-missed-deadline behaviour initially.

### Protocol responsibilities

| Interface | Owned resources and addressing | Mapping responsibilities | Timing and lifecycle |
| --- | --- | --- | --- |
| Modbus TCP | One listener per interface; one context per configured unit/device | Zero-based tables, encoding, scale, word order, read-only errors | Read latest sampled values per request; close accepted clients and listener on stop |
| OPC UA, later | One server endpoint per interface; device objects under that endpoint | Stable namespace URI/string NodeIds, data types, units, read-only access and timestamps/status | Publish selected revisions using library APIs; own subscriptions, sessions and publication tasks |
| IO-Link master network interface, later | Resources/addressing defined by the selected network contract; logical master and port devices | Selected identification, port/process-data/status layout and network endpoints | Follow the chosen interface's request/subscription model; do not invent physical IO-Link emulation |
| Modbus RTU, later | One serial resource per interface; device addresses scoped to that bus | Reuse Modbus register encoding/device contexts where compatible | Own serial open/close/recovery and RTU framing through library support; no TCP connection-count fiction |

Retain PyModbus 3.11.4 for the baseline until a separately tested change is justified. Its server API includes explicit TCP/serial server classes and shutdown methods; the pinned documentation also warns about shared RS-485 multipoint support. Multiple addressed devices in a virtual single serial server and multiple physical transceivers sharing a bus must not be treated as equivalent, already-verified capabilities. [PyModbus 3.11.4 server documentation](https://pymodbus.readthedocs.io/en/v3.11.4/source/server.html).

For OPC UA, investigate `asyncua` as the first candidate rather than implementing protocol details. It is an asyncio OPC UA client/server library; its upstream metadata declares LGPLv3-or-later and includes `aiosqlite` among dependencies. Verify a selected release's licensing, dependency footprint and in-memory server setup before adding it. A transitive SQLite helper must not become an application persistence requirement; do not enable historian/database features for this simulator. No dependency/version change is proposed in this review. [Upstream project](https://github.com/FreeOpcUa/opcua-asyncio), [upstream dependency/licence metadata](https://github.com/FreeOpcUa/opcua-asyncio/blob/master/pyproject.toml).

## 6. Proposed configuration structure

The following is a design sketch, **not YAML accepted by today's application**. Exact field names are an implementation-stage decision; ownership and validation boundaries should remain as described.

### Direct composition, without inheritance

Keep reusable content inside the existing mount root:

```text
simulations/
  chiller/simulation.yaml                  existing v1 compatibility fixture
  chiller/visualisation.svg                existing asset retained initially
  test-bench/simulation.yaml               existing second selection fixture
  installations/chiller-plc-modbus/simulation.yaml
  models/chiller/model.yaml
  models/chiller/presentation.yaml
  models/chiller/visualisation.svg
  devices/chiller-plc.yaml
  devices/temperature-probe.yaml
  devices/pressure-probe.yaml              later device example
  devices/flow-meter.yaml                  later device example
  devices/power-meter.yaml                 later device example
  mappings/chiller-modbus.yaml
  mappings/temperature-probe-modbus.yaml
```

Only installation manifests are selectable. Referenced equipment/device/mapping/presentation documents have an explicit kind and never appear as catalogue choices. Relative references resolve from the file containing the reference; every resolved path remains within the trusted simulation root. Shared SVGs are validated against that root and the resolved binding list, not against the installation's immediate parent directory alone. Changing this boundary is deliberate and must retain traversal/symlink tests.

An installation owns its identity, one equipment reference, device instances, interface attachments and optional presentation choice:

```yaml
schema_version: 2
kind: installation
id: water-chiller-01
name: N3 · Chiller with Modbus PLC
model: ../../models/chiller/model.yaml
presentation: ../../models/chiller/presentation.yaml
devices:
  plc:
    definition: ../../devices/chiller-plc.yaml
interfaces:
  plc_tcp:
    type: modbus_tcp
    enabled: true
    bind: {host: 127.0.0.1, port: 5020}
    devices:
      - device: plc
        unit_id: 1
        mappings: ../../mappings/chiller-modbus.yaml
```

The model file holds the current `interval`, `seed`, `controls` and ordered signal definitions, with existing labels, types, units, initial values and behaviours. Extract the existing numerical definitions mechanically; do not reinterpret them as thermodynamic quantities. Installation identity is independent from model identity, so PLC/OPC UA/IO-Link installations can all reference the same chiller model while having distinct catalogue IDs.

The PLC template can declare `model_measurements: all`, a deliberately limited identity-alias shorthand. It exposes model signals with unchanged metadata and timing, with no additional sampling/noise. This avoids copying twelve definitions into each installation. It is not wildcard inheritance: it has exactly one meaning and does not merge arbitrary configuration sections. An implementation could instead use an explicit alias list if review favours stricter exposure control; that choice must preserve the baseline's twelve measurements.

The Modbus mapping file is simply the existing ordered mapping list. Addresses and encodings belong to the attachment, not the equipment file. The presentation file retains the SVG path and bindings/charts, with explicit model/device source identifiers where needed. Default chiller presentation binds to model signals, so it remains usable when its PLC protocol changes. Installation-specific instrument annotations can be an explicit presentation choice; no general overlay editor is required.

### Independent reusable instruments

A temperature-probe template might contain:

```yaml
schema_version: 2
kind: device
identity:
  name: Simulated temperature probe
inputs:
  process_temperature: {dtype: float, unit: °C}
measurements:
  temperature:
    source: process_temperature
    dtype: float
    unit: °C
    interval: 0.5
    noise: 0.03
```

Its installation instance supplies the source binding:

```yaml
devices:
  supply_probe:
    definition: ../../devices/temperature-probe.yaml
    bindings:
      process_temperature: {model: supply_temperature}
    seed: 4201
```

This separates a reusable sensor definition from the particular equipment signal it observes. Allow only explicit named sampling parameters if per-installation tuning is needed, such as a measurement's `interval` and `noise`; validate those individual fields instead of implementing arbitrary nested overrides. Reject missing/unknown inputs and incompatible units/types. Do not add general unit-conversion expressions; explicitly supported conversions, if later necessary, require their own small validated feature.

A device is not reachable externally until attached to an implemented interface with valid addressing/mapping. Show unattached devices explicitly, or reject them when declared as externally accessible; do not imply that a YAML sensor automatically opens a socket. An independent TCP power meter can be attached to a second interface on port 5021. A temperature, pressure and flow probe may later attach as addresses 11, 12 and 13 on one RTU interface. They can reuse address zero in their separate device maps. The actual register maps must match the chosen illustrative device definitions, not an invented vendor specification.

For a later OPC UA installation, replace the PLC's TCP attachment with an OPC UA attachment and its node mappings while retaining the model/device references. For a later IO-Link installation, instantiate master/port device identities and bind port instruments to model sources according to the investigated network contract. These are alternative installations; there is no requirement to enable every protocol in each. Independent instruments can be additional instances in any compatible installation.

### Resolution and migration rules

1. Unversioned YAML is v1. Continue loading the current files and validating their existing semantics.
2. A v1 document normalises into one model, a PLC identity-alias device and one TCP interface, while keeping legacy names, addresses, update intervals and asset origin. Do not rewrite the user's files automatically.
3. V2 resolution loads only direct, typed references. Templates cannot recursively inherit other templates. Reject duplicate keys/IDs, unsupported versions/types and invalid references with file and field context.
4. Validate mappings against the attached device's measurements. Scope address collisions to the interface/addressed-device/table, endpoint collisions to transport bindings, and serial conflicts to serial resources. Account for wildcard/loopback/IPv4/IPv6 binding overlaps where practical; actual bind remains authoritative because preflight checks race with other processes.
5. Resolve and validate all enabled and disabled interfaces before activation so later enabling does not reveal a structurally invalid map. An unimplemented interface type remains unavailable even if marked disabled; catalogue entries must not appear supported by accident.
6. Retain the fully resolved definition and fingerprint in memory. Running state must not change because a shared YAML file is edited. Explicit subsequent selection/reload performs validation and a lifecycle transition.
7. Static acquisition utilities may consume the same resolved measurement/mapping description, but must never read internal runtime snapshots or use server encoding functions. Preserve v1 input support and require explicit interface/device choice for ambiguous v2 manifests.

## 7. Simulation and protocol lifecycle design

### Public state and action semantics

Keep host state separate from equipment operation and from individual interface status. Suggested runtime states are `empty`, `loading`, `running`, `paused`, `stopped`, `switching` and `failed`; use a separate degraded flag/details when the model is healthy but an intended-enabled interface has failed.

| Action/state | Engine and instrument sampling | Interface resources | Presentation contract |
| --- | --- | --- | --- |
| Empty host | No active task | None | Catalogue available; no equipment presented as live |
| Select/load | Prepare a candidate; default successful selection starts it | Start configured-enabled interfaces during activation | Show transition and requested ID separately from actual active ID |
| Start | Resume a paused/stopped runtime; repeated start is idempotent | Recreate stopped interfaces according to desired enable flags | Same measurements/controls retained unless explicitly reset |
| Pause | Freeze simulated time and sampled readings; runner may remain scheduled as today | Stay open and serve last readings | Explicit paused status, not stopped/faulted equipment |
| Stop | Cancel/await runner and publication tasks; retain configuration and a frozen last snapshot | Close all interfaces and clients; retain desired enable flags | Explicit stopped/non-live state; starting may resume preserved values |
| Reset | Restore initial model/device state, clocks and RNGs; resume as current reset does | Preserve desired disable flags; recreate resources if previously stopped | New generation/history; no hidden re-enable of an intentionally disabled interface |
| Disable interface | Model and device sampling continue | Close just that interface | Show intentionally disabled; other interfaces stay usable |
| Enable interface | No model reset or frequency change | Start only the chosen interface; report bind/open errors | Show actual readiness/error, not just requested enabled=true |
| Switch | Stop old runtime before activating a new one | Close old sockets/sessions before reusing endpoints | Never mix old definition with new state |
| Engine failure | Stop execution and mark last readings diagnostic/stale | Close all interfaces; cleanup errors stay visible | Failed status with actionable error |

Stop is not an alias for the equipment's start/stop control. Starting the equipment while the engine is paused changes allowed control state, as today, but does not silently resume simulated time. Selecting a different installation starts from its initial configuration; arbitrary state transfer between models is not proposed. Switching back also starts fresh, except when restoring the old runtime after a failed switch.

### Switch transaction and failure policy

Use one manager-owned lifecycle lock. Serialize or reject conflicting select/start/stop/reset/enable operations with a clear busy response; do not accumulate a hidden command queue. Control commands also check transition state and expected generation under that lock. Catalogue/status/observer reads remain available.

1. **Prepare without disruption.** Resolve selection by catalogue ID; load/validate all referenced files, assets, source bindings, identities, mapping ranges and supported adapter types. Apply only unambiguous deployment overrides. Build a candidate runtime with initial snapshots but no public listeners. On error return a validation failure and leave the old runtime running, paused or stopped exactly as it was.
2. **Capture restoration information.** Retain the old engine/instrument state objects, RNG states, deadlines, prior lifecycle status, resolved configuration and desired per-interface enable flags. No disk snapshot is necessary. A stopped runtime is a valid restoration target.
3. **Quiesce and release.** Publish `switching`, reject controls for that generation, immediately freeze model/instrument simulated time and stop old request admission, then stop/close interfaces and accepted clients, cancel/await publication tasks and the runner, and verify resource release as far as the libraries allow. Do not carry queued requests/connections into the candidate runtime. Attempt every cleanup even when another raises.
4. **Activate candidate.** Create fresh server instances and start configured-enabled interfaces in deterministic order. Unwind in reverse order on failure. Candidate protocol reads/publication should remain gated as not-ready until activation is committed, so a partially started installation does not return apparently live measurements. Then create the runner, publish the active runtime pointer/generation and release readiness without an intervening await in that final publication step.
5. **Restore on activation failure.** Clean up all candidate resources first. If release succeeded, recreate old protocol server instances around the retained old state and restart its runner only if it was previously running. Restore paused/stopped/manual-disable semantics. Restart monotonic timing from now, excluding switch downtime; do not replay missed samples or consume extra old RNG values. Assign a fresh generation so stale browser commands cannot attach to the restored runtime.
6. **Fail explicitly when restoration is unsafe.** If candidate cleanup or old resource release cannot be established, do not launch conflicting servers. If restoration fails, report no healthy active runtime, retain previous/requested identities and last errors for diagnosis, and keep the catalogue/UI available for recovery. Never claim rollback succeeded when only YAML/state restoration succeeded.

The operation must finish cleanup independently of a browser disconnect. A manager-owned task with cancellation-safe `try/finally` and a shielded request wait is enough; no generic job queue is needed. Application shutdown cancels/joins that owned operation and performs best-effort cleanup of both old/candidate resources. Timeouts must lead to an explicit failed/resource-uncertain state if public library cleanup cannot guarantee release; they are not permission to assume a socket or serial port has closed.

Endpoint preflight cannot guarantee startup, and multiple listener starts are not externally atomic. Clients should expect disconnects and transient not-ready errors during a switch. Readiness gating and truthful host status prevent successful-looking partial activation; preserving live TCP sessions or claiming zero downtime is outside scope. Include active identity/fingerprint in the web view because Modbus register reads alone do not inherently identify which installation supplied a value.

### API and browser contract

Proposed small API additions are a catalogue read, selection by ID, and interface toggle by interface ID. Retain current state/config/control routes where possible, extending their payloads with identity, generation, lifecycle and device/interface collections. Do not bind observers to a particular engine object.

For the v1/single-TCP baseline, retain the current `values`, `controls` and `modbus` view and `/api/modbus` action as compatibility aliases. If a new installation has several eligible interfaces, the legacy toggle must return an explicit ambiguity error instead of choosing one. Generic clients use named interface routes. Source definitions for the SVG, measurements and controls must carry the same generation as snapshots; fetching one immediately before a switch must not let it overwrite the next installation's view.

During transitions the frontend displays status, disables operations on obsolete state and may retain old readings visibly marked as previous/stale. After commit it destroys/rebuilds presentation for the new generation. Chart history remains bounded and is cleared by generation, not elapsed-time comparison alone. The server continues running when every browser disconnects.

## 8. Implementation roadmap

The first implementation iteration should cover stages 1–3 as separately reviewable changes: catalogue/selection/lifecycle, minimal v2 composition with one alias device/one TCP interface, and proof that the existing chiller remains compatible. Stop that iteration before implementing additional protocols or the full independent-instrument sampling capability. Collections can contain one item initially; they need no unused protocol subclasses.

### Stage 1 — Discovery, selection and lifecycle management

**Scope:** Add the catalogue, manager and active-runtime resource owner around existing v1 configurations. Add selector/status UI, generation-aware rebuilding and explicit simulation stop. Keep the current engine calculations and PyModbus TCP implementation. Isolate small lifecycle-wrapper changes from numerical changes.

**Acceptance criteria:**

- The browser lists the current chiller and generic test bench, selects either without process restart and displays the matching controls, measurements, SVG/generic view, charts and map.
- Invalid entries display useful errors. Selecting an invalid configuration leaves the existing runtime unchanged.
- Repeated chiller → test bench → chiller switches work using the same port with connected clients. The old clients are closed, obsolete tasks terminate and each new connection reaches the selected configuration.
- Start/pause/stop/reset implement the documented differences. Stop releases the listener; pause retains it. No browser is required for continuous execution.
- Occupied-port startup, candidate failure, rollback failure, interrupted requests and application shutdown leave explicit, accurate states. The manager never has two advancing active engines.

**Tests:** Manager unit tests and HTTP/WebSocket integration; stale generation and simultaneous command tests; TCP port rebind/client disconnect tests; repeated resource-count/task-leak checks. Preserve the existing direct engine/protocol tests. Add a real browser test for rebuilding and destroying charts/SVG, beyond TestClient's server-side WebSocket checks.

### Stage 2 — Separate equipment models and installation configurations

**Scope:** Add schema versioning, direct composition, source-origin diagnostics and a resolved installation type with a single alias device/interface. Keep the v1 adapter. Extract the chiller model, PLC aliases, mappings and presentation into reusable files without changing signal definitions. Unsupported protocol configurations remain visibly unavailable, not runnable placeholders.

**Acceptance criteria:**

- Two installation manifests can reference the same equipment model/presentation without duplicating behaviours.
- Adding another installation using existing supported components requires YAML only.
- Unversioned files still load; unknown versions, duplicate keys/IDs, missing files, bad references, path escapes, incompatible sources and invalid per-device mappings fail before runtime interruption.
- Both installations can be selected using the Stage 1 manager. Only the supported TCP implementation is loaded.

**Tests:** Resolver fixtures, path/symlink containment, duplicate keys/IDs, deterministic resolution/fingerprint and asset-origin tests. Run the existing configuration validation suite through the legacy path; add equivalent resolved-definition tests rather than weakening checks to accommodate composition.

### Stage 3 — Migrate and prove the verified Modbus chiller

**Scope:** Establish golden fixtures for the old and composed chiller, reconcile the absent client utility changes, adapt documentation/deployment selection defaults only after parity is demonstrated. Do not remove the legacy file/path in this stage.

**Acceptance criteria:**

- Fixed `advance(dt)` and control-event sequences produce the same initial values, per-measurement deadlines, noise sequence, transitions, fault/interlock behaviour, counters and reset replay for v1 versus resolved v2.
- All existing zero-based addresses, function tables, encoding, scaling, word order and read-only behaviour remain identical.
- The current `scripts/read_modbus.py --host ... --port ... --unit ...` command still works independently. If the reusable reader/monitor work is restored, its previous CLI and v1 YAML inputs remain supported; new multi-device selection is an explicit extension.
- Existing automated tests remain regression checks, with thin compatibility accessors where needed. A constructor refactor may update setup, but must not remove behavioural assertions to obtain a pass.
- A Docker build and Compose run load the selected configuration from a read-only mount, become healthy, serve the same Modbus map and shut down cleanly. The legacy environment override behaviour remains valid for one TCP endpoint.

**Tests:** Independent expected raw words and independent client decoding, complete map comparison, existing full suite, baseline browser smoke test, container smoke/restart/shutdown and external-client execution. Only after these pass should a composed installation become the default.

### Stage 4 — Multiple independent devices and interfaces using Modbus TCP

**Scope:** Add sampled instrumentation, reusable device source bindings and independent RNGs. Extend TCP contexts to multiple units and add multiple named TCP listeners with independent toggles. This proves the abstractions using the already working protocol before a second protocol is introduced.

**Acceptance criteria:**

- A YAML installation can add temperature/pressure/flow/power instruments without Python changes. They have their own identities, metadata, sample intervals/noise and protocol mappings while reading shared model sources.
- At least two units on one listener and an independent power-meter listener are reachable with distinct device values/maps. Addresses can overlap between device maps without conflict.
- Disabling one listener closes its clients only; all device sampling and other listeners continue. Re-enabling returns current readings without resetting the model.
- Adding/reordering an unrelated instrument does not change model or existing instrument seeded results. Two attachments to the same instrument expose the same reading.
- The UI displays device identity, reading age and named interface endpoints/status/maps. The external reader selects the intended interface/device explicitly when necessary.

**Tests:** Multi-rate/source-binding tests, deterministic RNG isolation, duplicate addressing validation, cross-unit value isolation, concurrent clients on different listeners, independent toggles/failures, startup unwind after a later interface fails, snapshot consistency and container port publication. No RTU implementation is required to validate these model/device boundaries.

### Stage 5 — OPC UA integration

**Scope:** Select and pin an open-source async OPC UA library after a short compatibility/dependency investigation; add its adapter and protocol-specific node mapping schema. Add an OPC UA PLC chiller installation referencing the same equipment/device model.

**Acceptance criteria:**

- An independent OPC UA client browses stable device/node identities, reads correctly typed/unit-labelled values and subscribes to changes from authoritative sampled state.
- Node/source timestamps and quality/status semantics are documented; writes are rejected for the initial read-only acquisition use case.
- Interface disable, session/subscription cleanup, re-enable, selection failure and switching release resources without affecting unrelated interfaces.
- The Modbus baseline still passes unchanged. No database or historian is required; any transitive dependency/licence decisions are documented.

**Tests:** Real client browse/read/subscription tests, read-only access checks, timestamp/type/unit assertions, reconnect after disabled interface, concurrent TCP/OPC UA consistency within the stated timing limits and repeated switch/shutdown tests. Resolve node IDs from a stable namespace URI, not an assumed namespace index across restarts.

### Stage 6 — IO-Link master network interface investigation and integration

**Scope:** First select the actual network-facing master contract needed by acquisition development. Identify concrete endpoints/transport, identification fields, port identities, process-data types/lengths/byte order, status/error semantics and client interaction pattern. Choose an established open-source transport/protocol implementation suitable for that contract. If it reuses an existing protocol adapter, reuse it and add only master-specific mappings/presentation.

**Acceptance criteria:**

- The investigation produces a bounded supported interface profile and independent client verification plan before implementation is approved.
- A master-installation manifest reuses the chiller model and binds its instrument instances to logical master ports. The real chosen client contract is emulated; a generic simulator REST endpoint must not be presented as an IO-Link master interface unless it actually matches the selected contract.
- Process-data and port-status results come from authoritative device state; master/interface disable and recovery work through the same runtime lifecycle.
- Physical IO-Link signalling, a physical master emulator and a general IODD engineering environment remain out of scope.

**Tests:** Independent client requests/subscriptions as applicable, known process-data bytes, port/device identity, disconnected/faulted-port representations required by the chosen contract, selection cleanup and baseline regressions. Do not assert compatibility with unspecified vendors or interfaces.

### Stage 7 — Modbus RTU integration

**Scope:** Investigate pinned PyModbus serial behaviour and any required serial dependencies; reuse device contexts and binary encoding where suitable. Implement one owned serial endpoint with explicit baud rate, parity, stop bits, data bits, device addresses and recovery policy. Use virtual serial endpoints for equipment-free tests.

**Acceptance criteria:**

- An independent RTU client on the paired serial endpoint reads the expected temperature/pressure/flow probe maps and rejects writes.
- A proof-of-capability establishes whether the selected library/version supports the required multiple device addresses on one emulated serial bus; document any upgrade or topology restriction explicitly. Never silently replace RTU with TCP.
- Disable/switch/stop releases the serial resource, and re-enable/open failure/recovery are visible and deterministic.
- Local/container serial permissions and endpoint mapping are documented; no physical PLC is required for the automated test path.

**Tests:** Paired pseudo-terminal serial integration, known raw frames/decoded words through an independent library client, multiple addresses if supported, bad/missing addresses, open conflicts, disconnect/reopen, read-only requests and repeated resource release. Hardware RS-485 compatibility and multipoint behaviour require a separately defined hardware test if claimed. Re-run the TCP baseline after any shared PyModbus change.

## 9. Testing and regression requirements

### Preserve the existing evidence

| Existing tests | What they already establish | Required extension |
| --- | --- | --- |
| [test_configuration.py](../../tests/unit/test_configuration.py) | Invalid intervals/references/types/ranges, map overlap/encoding, path escape and SVG binding checks; second equipment definition | Keep v1 cases; add resolver/composition/device scope/version/catalogue validation |
| [test_engine.py](../../tests/unit/test_engine.py) | Six behaviours, independent deadlines, seeded reset replay, controls/interlocks, pause and atomic control-input validation | Golden v1/v2 parity, alias semantics, independent instrument scheduling/RNGs and pause/stop/reset generation behaviour |
| [test_encoding.py](../../tests/unit/test_encoding.py) | Known integer/bool/float raw words, scaling/word order and context read-only access | Per-device contexts and identical legacy map fixtures; independent decode must not call `encode()` to invent expected values |
| [test_modbus.py](../../tests/integration/test_modbus.py) | Real TCP, four clients, read-only write variants, unmapped addresses, disable/re-enable, changing multi-word reads, unit ID 7 and busy-port failure | Multiple units/listeners, surviving clients on unaffected interfaces, switch/rollback cleanup, in-flight request handling |
| [test_application.py](../../tests/integration/test_application.py) | HTTP/WebSocket lifecycle, controls, pause/reset, interface toggle, environment overrides and engine-failure health/teardown | Catalogue selection, explicit stop, mixed-client generations, engine failure supervision, transaction failure matrix and multi-interface state |

Do not infer browser DOM/chart correctness from the existing TestClient test: it fetches static files and exchanges WebSocket messages but does not execute JavaScript. Likewise, the current unit-ID test verifies a non-default unit on one server, not multiple devices on one interface.

### Baseline wire and timing invariants

Keep this map unchanged for the compatible chiller installation:

| Table / function | Measurement | Zero-based address / width | Encoding | Update |
| --- | --- | --- | --- | --- |
| Input / FC04 | Supply temperature | 0 / 2 words | float32 | 1 Hz |
| Input / FC04 | Return temperature | 2 / 2 words | float32 | 1 Hz |
| Input / FC04 | Flow | 4 / 2 words | float32 | 5 Hz |
| Input / FC04 | Inlet pressure | 6 / 2 words | float32 | 1 Hz |
| Input / FC04 | Outlet pressure | 8 / 2 words | float32 | 1 Hz |
| Input / FC04 | Power | 10 / 2 words | float32 | 1 Hz |
| Input / FC04 | Compressor speed | 12 / 1 word | uint16 | 1 Hz |
| Input / FC04 | Operating hours | 13 / 2 words | float32 | 1 Hz |
| Input / FC04 | Fault code | 15 / 1 word | uint16 | On change |
| Holding / FC03 | Temperature setpoint | 0 / 2 words | float32 | On change |
| Discrete / FC02 | Compressor running | 0 / 1 bit | bool | On change |
| Discrete / FC02 | Pump running | 1 / 1 bit | bool | On change |

All baseline scales are 1, bytes within words are big-endian and multi-word values use the high word first. Preserve 12.0 °C supply as `[0x4140, 0x0000]`, 7.0 °C setpoint as `[0x40E0, 0x0000]`, and 2900 rpm as `[0x0B54]`. Preserve the existing units in the [complete register map](../modbus-register-map.md). Keep FC05/06/15/16/22/23 rejection and exception 02 for unmapped reads. Initial values and deterministic tests must use known model/control events, not client polling timing.

Baseline updates and on-change observations must remain independent of polling. Copying common measurement definitions into a new alias layer must not accidentally evaluate the behaviour/noise twice or add another update deadline. OS scheduling remains best effort; compare deterministic advancement sequences, not bit-identical wall-clock runs.

### Lifecycle failure matrix

Before declaring selection complete, test at least:

- Invalid YAML, duplicate catalogue IDs, unknown interface type, missing model/template/map/SVG and invalid binding: old runtime remains untouched.
- Candidate's first interface fails; candidate's later interface fails after another binds: all candidate resources close and previous runtime restores.
- Old shutdown fails or times out: candidate does not bind conflicting resources and UI reports uncertainty/failure.
- Restoration cannot rebind the old endpoint: no stale running claim; status includes both the candidate error and rollback error.
- Switch while paused, stopped, manually interface-disabled and with no connected browser: preserve the relevant lifecycle/desired-enable semantics.
- Two concurrent selections or a control/toggle queued around selection: at most one transition; obsolete generation commands fail explicitly.
- Stale WebSocket state, a delayed definition/SVG fetch, same elapsed time after reset/switch, and browser reconnect: no mixed definitions, orphan charts or unintended control writes.
- Client disconnect during a selection request, host shutdown during activation, and a previous runtime's delayed callback/task exception: no orphan resources or corruption of the next generation.
- Unexpected engine failure: failed status and all interfaces closed; independent interface failure: unaffected execution/interfaces remain usable with degraded status.

Use real library servers and independent clients for transport assertions; targeted fakes are appropriate for injected cleanup failures and deterministic orchestration order. Do not replace real TCP/serial/OPC UA interoperability tests with mocked successful responses. Keep all normal automated tests equipment-free and independent of Nexus N3 Core.

## 10. Risks and unresolved design decisions

| Decision / risk | Recommended position | Resolution gate |
| --- | --- | --- |
| Missing reader/monitor work in this checkout | Reconcile the actual branch/files and preserve its previous verified behaviour; do not infer an 85-test baseline here | Before YAML-client migration in stage 3 |
| Switching on shared resources cannot be seamless | Accept bounded interruption, readiness gating and explicit rollback/failure; do not keep old and new listeners on the same endpoint | Stage 1 lifecycle acceptance |
| Stop versus pause/reset ambiguity | Adopt the table above: pause retains interfaces, stop releases them, start resumes saved state, reset restores initial values and resumes | Confirm API semantics before stage 1 implementation |
| Same-ID reload and selection | Ordinary selection of an already active unchanged definition should be idempotent; use an explicit reload request for changed file content rather than silent hot reload | Stage 1 API design; no filesystem watcher |
| Startup initial selection fails | Keep the control host/catalogue available, report requested selection and failure, expose no live runtime, and allow another selection | Stage 1 application/health tests |
| Partial startup / optional interfaces | All configured-enabled interfaces must start for activation success initially; disabled interfaces need valid configuration but no resource allocation | Stage 1/4 failure tests |
| Sampling/noise changes break verified sequences | Keep legacy dynamics/RNG order and exact aliases; isolate RNG streams for new instruments | Stage 3 golden tests and stage 4 isolation tests |
| Public schema and compatibility duration | Accept v1 throughout this roadmap; add explicit versioning and stable names. Deprecation/removal requires a separate decision | Stage 2 schema review |
| Alias shorthand exposes future model signals | Decide between `model_measurements: all` and an explicit list; keep the twelve baseline aliases fixed in regression fixtures | Stage 2 configuration review |
| Model-to-instrument units and types | Validate compatible bindings; avoid implicit conversion or expression syntax | Stage 2/4 validation tests |
| Multi-interface environment overrides | Apply legacy env settings only when unambiguous. Multi-interface installs need explicit per-interface endpoint choices and Docker publications | Stage 4 deployment review |
| Required listen address versus client connect address | Display actual bind information; wildcard bind is not a useful remote destination. Let external clients override host, and consider an explicit advertised host only if needed | Stage 4 UI/client acceptance |
| Protocol-specific identity | Keep device IDs stable; map unit IDs, OPC UA identities and master ports in their own scopes. Do not promise per-unit vendor-identification responses before library support is verified | Respective protocol stage |
| OPC UA library/dependencies/licence | Evaluate and pin a suitable `asyncua` release, including transitive dependencies and in-memory operation; assess against the repository's existing licence | Before stage 5 integration |
| IO-Link master contract unknown | Select a concrete network interface before specifying process-data/port schemas or choosing a library; no generic compatibility claim | Stage 6 investigation deliverable |
| RTU bus and library constraints | Verify virtual multi-address operation and distinguish it from physical shared-bus support; document library changes and serial/container access | Stage 7 feasibility gate |
| Trusted configuration/network boundaries | Keep catalogue/reference containment and trusted local SVG rules; maintain loopback defaults. No new public deployment assumption | Every stage |
| Existing documentation discrepancies | Update startup-only selection docs during implementation; separately reconcile old licence statements with the existing Apache-2.0 LICENSE | Stage 3 documentation review |

No database, broker, industrial optimisation, physical-process framework, PLC programming environment, graphical editor or Nexus N3 Core dependency is required by this design. Hardware-grade accuracy and broad protocol/vendor conformance remain outside scope. Future protocol work should implement only the acquisition-facing contract chosen for that stage.

## 11. Review outcome and change boundary

Proceed with a staged, compatibility-led refactoring, beginning with a manager around the current two YAML simulations and existing TCP server. The largest design change is separating device observations and installation composition from model state; it should be introduced with a resolver and aliases before new sampling/protocol behaviour. The algorithmic engine, declarative behaviours, SVG approach and established server library remain useful.

This review created only `docs/reviews/2026-12-08-multi-simulation-architecture-review.md`. It did not modify application code, configuration files, client utilities or tests, and did not commit changes. The architecture and proposed YAML/API sketches require assessment before implementation begins.
