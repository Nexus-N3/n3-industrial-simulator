# Independent integrated architecture and implementation review

Date: 2026-12-08  
Branch: `feature/multi-simulation-support`  
Reviewed HEAD: `59621c8` — Document multi-simulation architecture review  
Recommendation: **Ready subject to identified corrections**  
Scope: complete working tree, including modified and untracked implementation files

## 1. Executive summary

The implementation is a credible, proportionate extension of the original simulator. It retains the numerical engine and behaviours, adds direct YAML composition and independent instrument sampling, extends the existing lifecycle manager, and exposes real Modbus TCP, OPC UA and Modbus RTU transports. It does not need a rewrite, another lifecycle manager, a broker, a database or a frontend framework.

The independently executed regression suite produced **151 passed, 1 warning in 57.72 seconds**, including all three real Chrome tests and real network/virtual-serial integration tests. A separately built Docker image passed an isolated container smoke test covering the three primary installations, both TCP listeners, multiple addressed devices, OPC UA, three serial addresses and lifecycle operations.

Passing tests do not establish complete correctness. Three temporary probes demonstrated gaps outside the existing assertions:

- An accepted integer initial value written as `2900.0` causes an OPC UA integer read to return `BadInternalError`, while the runtime remains healthy.
- An obsolete browser control callback can acquire the new generation and change the newly selected simulation.
- Mapping validation rejects a representable bounded instrument reading because it validates the underlying equipment initial value instead.

These are one **High** and two **Medium** findings. A **Low** finding concerns incomplete conditional dependency pinning for the advertised Python 3.11 support. No Critical finding was established. The supplied installations operate successfully, but the identified protocol typing, browser isolation and instrument validation defects should be corrected before acceptance of the full configuration and lifecycle contract.

No application code, configuration, dependencies or repository tests were changed during this review. This report is the only repository deliverable; corrections were not implemented.

## 2. Reviewed repository state and scope

The checkout is on the requested branch. Recent history is `59621c8`, `21f4be0` (Modbus utilities), `e528dfa`, `680b70e` and `4bab5d3`. The review included the uncommitted Stage 1 and consolidated implementation, rather than restricting inspection to `git diff` or committed files.

There were 22 modified tracked files and 42 untracked files before this report. Reviewed additions include `runtime.py`, the catalogue/composition/client/YAML helpers, instrument execution, protocol lifecycle and OPC UA adapters, models/devices/installations/maps, serial and OPC UA utilities, browser and expanded integration tests, deployment overlay and documentation. The original engine, behaviours, legacy chiller YAML/SVG and test bench have no diff against HEAD. The reusable Modbus reader and monitor are present and extended, not missing.

Requirements/reference documents read:

- [Architecture review](2026-12-08-multi-simulation-architecture-review.md).
- [Stage 1 implementation report](2026-12-08-stage-01-simulation-selection-implementation-report.md).
- [Consolidated implementation report](2026-12-08-multi-simulation-protocol-expansion-implementation-report.md).

Implementation-report claims were checked against sources, assertions, independently executed tests and temporary probes. This review does not certify third-party protocol conformance or physical hardware operation. Verification used temporary directories, ephemeral loopback ports, temporary Chrome profiles and a uniquely named disposable container. The user's application and existing deployment configuration were not used or interrupted.

## 3. Requirements coverage assessment

| Capability | Assessment and evidence |
| --- | --- |
| Catalogue and browser selection | Implemented: recursive entry discovery, deterministic ordering, duplicate-ID rejection, validation errors, ID-based selection, manual refresh and browser reconstruction. Catalogue/API/browser tests pass. |
| Simulation lifecycle | Implemented: one active runtime, pause/stop/start/reset, resource ownership, guarded requests, rollback and engine supervision. Browser callback guard gap: IR-02. |
| Equipment reuse and v2 installations | Implemented with direct references and explicit aliases. Legacy files remain supported. No inheritance or expression language. |
| Independent devices and sampling | Implemented in backend execution with per-reading deadlines, isolated RNGs and metadata. Bounded-device map validation gap: IR-03. |
| Multiple devices/interfaces | Implemented: multiple units on one TCP listener, another listener, serial devices and independently controlled interfaces. Real transport assertions pass. |
| Chiller compatibility | Exact fixed-step/control/reset equivalence and independent initial raw-register fixtures pass; original files remain unchanged. |
| Modbus TCP | Functional, read-only and request-consistent; separate clients, address isolation, disable/re-enable and recovery tested. |
| OPC UA | Functional browse/read/subscription, units, timestamps and read-only access. Integer serialization gap: IR-01. |
| Modbus RTU | Genuine PyModbus serial framing over paired Linux PTYs, multiple units, loss/recovery and read-only access verified. No physical RS485 claim. |
| External utilities | All five requested utilities are present. Acquisition and monitoring are separated; static configuration selection is shared; client decoding is independent. |
| Generic browser presentation | Equipment and device cards, sample metadata, protocol maps/status/toggles, SVG/charts and generation reconstruction implemented. Three actual browser tests pass. |
| Local/container deployment | Python 3.12 and Docker verified. Optional serial overlay works with an actual host PTY. Python 3.11 was not executable locally; conditional lock gap: IR-04. |
| Excluded scope | No IO-Link implementation/placeholder, broker, historian, PLC programming, process optimisation or N3 Core dependency introduced. |

## 4. Architecture and maintainability assessment

The component boundaries are sensible:

- `configuration/catalogue.py` discovers entries and captures prepared configuration/SVG content.
- `configuration/installation.py` resolves direct documents and validates bindings, maps and interface endpoints.
- The unchanged `Engine`/behaviours own equipment calculations. `InstrumentEngine` adds observations around those calculations rather than duplicating them.
- `SimulationManager` remains the sole application-level lifecycle authority. `ActiveRuntime` owns its engine task and named interface instances.
- Protocol adapters receive explicit mappings and authoritative reading callbacks. The small `ProtocolInterface` provides shared readiness/desired-state/error/worker conventions.
- FastAPI resolves active resources through the manager. Plain JavaScript reconstructs presentation; scripts connect as independent industrial clients.

There is no speculative plugin registry, service container or competing orchestration layer. Extending an existing engine through one subclass and sharing a register context between TCP/RTU are proportionate choices.

The largest maintenance burden is concentrated in the approximately 500-line manager and compatibility projections, not excessive package layering. Keep its transition/failure tests close to future changes. The single broad interface schema accepts some irrelevant protocol fields; stricter per-protocol validation could improve error messages later, but does not justify a new abstraction framework now.

Two compatibility mechanisms deserve restraint: `ResolvedInstallation` inherits the legacy simulation shape, and a synthetic legacy Modbus view translates device names back to model sources for an unambiguous listener. Named device/interface fields are the authoritative v2 contract. Do not expand the synthetic view into a second observation model; independently sampled readings can differ from their source model values. The actual adapters and v2 readers correctly use device readings.

Resolved objects are ordinary mutable internal Python objects, rather than recursively frozen Pydantic objects. Operational immutability is achieved by capture/deep copy and absence of a live editing API: refreshing files/catalogue does not mutate the active runtime. That is sufficient for this trusted, single-process tool, provided future endpoints preserve that boundary.

## 5. Configuration and simulation assessment

### Configuration

The supplied selectable set is:

| Identity | Configuration |
| --- | --- |
| `chiller-modbus` | Shared chiller model, PLC aliases, TCP unit 1 on 5020 |
| `chiller-opcua` | Same model and aliases, OPC UA on 4840 |
| `chiller-hybrid` | PLC/unit 1 and temperature/unit 11 on 5020; power/unit 2 on 5021; optional RTU units 11/12/13 |
| `test-bench` | Retained generic v1 fixture |
| `water-chiller-01` | Retained v1 compatibility chiller |

`prepare()` and `resolve()` distinguish legacy documents from v2 installations. Only entry files are catalogue choices; reusable documents do not become simulations. `read_yaml()` rejects duplicate and merge keys. Direct references and SVG assets are resolved through symlinks before root containment checks. Tests cover invalid/missing references, duplicates, versions, alias/binding errors, map overlaps and symlink escape. Disabled interfaces still receive static validation.

Device inputs require exact type/unit matches, explicit bindings and explicit exposure. Shared models can genuinely be reused without engine changes: the supplied TCP/UA installations demonstrate this, while integration tests add another UA interface/device solely through temporary YAML. No automatic variable exposure or unit conversion is hidden in the resolver.

Fingerprints include resolved effective configuration and captured SVG bytes. Runtime preparation applies environment overrides and checks endpoint collisions again. Global Modbus overrides reject ambiguous configurations rather than applying a port/unit to multiple interfaces. `INTERFACE_BIND_HOST` explicitly changes network bind addresses for Docker. Host equality, localhost/wildcard and resolved serial paths are checked; arbitrary DNS aliases and changing external resource availability cannot all be proved statically. Actual bind failure is handled by activation rollback. Broader DNS/service discovery infrastructure is unnecessary.

The configuration is understandable for a developer tool, with examples and complete maps. Validation nevertheless has the confirmed protocol typing and sampled-value issues in IR-01/IR-03.

### Simulation and authoritative publication

`InstrumentEngine.reset/_sample/_publish/advance/set_controls` preserve model execution and isolate sampled observations. Alias values retain source value/type/sample time/revision without noise or rounding. Instrument streams derive from stable seed/device/measurement tuples; adding an unrelated instrument does not consume model or other instrument draws. Reset reconstructs streams and deadlines.

`test_legacy_and_composed_equipment_are_identical` advances both engines through 100 fixed steps with setpoint, pump, compressor, fault and equipment-enable events, repeats after reset, and compares values, controls, RNG state and deadlines at every step. This is meaningful deterministic equivalence evidence, not just approximate temperature assertions.

Model and device values are published synchronously in one event-loop tick without awaits. Snapshot copies and protocol callbacks use that backend state. Devices exposed by TCP and RTU or TCP and UA are not independently resampled by adapters. Real integration tests compare shared readings across transports.

Scheduled samples increment revisions even when values do not change; on-change aliases increment only for changes. Ages are simulated-time ages, so they freeze while paused/stopped. Epoch plus simulated sample time is deliberately different from wall-clock acquisition time after downtime. Large/late advances coalesce missed deadlines into the latest sample; this is a lightweight scheduler, not a recorder of every nominal sample. Fixed-step execution is reproducible; separate wall-clock runs need not follow identical jitter-dependent trajectories.

Pause retains protocol access and freezes autonomous execution. Explicit equipment control changes still update on-change state while paused, as asserted by existing lifecycle tests. Stop retains readings/configuration/interface intent while releasing tasks/transports. Start resumes that state. Reset restores values/time/seeds and increments the presentation generation without enabling intentionally disabled interfaces. Browsers and protocol clients do not drive execution.

## 6. Protocol interoperability assessment

### Modbus TCP

`ReadOnlyContext.getValues()` captures one authoritative value dictionary and constructs each response synchronously. Multi-word values therefore come from one request-consistent reading. Multiple requests and protocols are not globally atomic, and no streaming/every-sample guarantee is implied.

`ModbusInterface.start()` creates a `ModbusServerContext(single=False)` with per-unit contexts, and each named adapter owns its listener. Register reuse across units/listeners is valid. Existing `encode()` retains standard binary packing, scaling and configured word order; the external decoder uses its own `struct` implementation.

Read-only restrictions cover external write handlers; unsupported functions and unmapped ranges return protocol errors. Existing and expanded tests exercise writes, unknown addresses/units, simultaneous clients, changing multi-word readings, multiple listeners and isolation when another listener stops. Unknown RTU units are asserted as unsuccessful rather than mistaken for a supported device.

Wire compatibility is independently asserted for the complete 16-word initial PLC input block, holding setpoint and discrete inputs. Examples remain supply 12 °C `[0x4140, 0x0000]`, setpoint 7 °C `[0x40E0, 0x0000]` and speed 2900 `[0x0B54]`. The preserved legacy and composed fixtures pass.

### OPC UA

The adapter uses real `asyncua.Server`, stable namespace URIs, configured string NodeIds, `device:<id>` objects and Boolean/Int64/Double variants. EngineeringUnits properties are read-only and carry displayed units. They use illustrative UnitId 0/custom namespace, accurately documented rather than claiming standard unit-code conformance.

Real client tests cover browsing, typed reads, units, subscriptions, source timestamps, rejected writes/admin credentials, multiple devices, cross-protocol observations, disable/re-enable and monitor recovery. A publication exception is also injected to verify interface isolation; it does not replace real successful transport tests.

During preparation the initial variable quality is `BadWaitingForInitialData`; the publisher only marks it Good when its readiness callback permits publication. Stop/failure attempts `BadOutOfService` before sessions close. Source timestamps are epoch plus simulated sample time, server timestamps are publication UTC, and paused readings stay Good with an unchanged source time. This is an appropriate explicit simulator contract.

Code inspection establishes the activation gate, but the suite does not directly connect a client during a deliberately suspended multi-interface candidate activation and assert its bad quality. Add that focused failure-path test when addressing IR-01; ordinary successful read tests are not evidence of this precise race window.

The confirmed integer serialization defect is significant because storing a Variant locally does not prove that the library can serialize it to a client. Publication supervision does not detect every response-encoding failure. Anonymous/NoSecurity with disabled remote-admin elevation is correctly described and acceptable for the stated trusted-network use. No historian or persistence is configured.

### Modbus RTU

The adapter uses actual `ModbusSerialServer`, pyserial and the same read-only register contexts/encoder as TCP. Configured path, baud rate, bits, parity and stop bits are passed to PyModbus. Integration tests exercise units 11/12/13 over one genuine virtual serial connection, known raw words, rejected writes, unknown addressing, disable/re-enable and actual serial loss/reopen.

The 100 ms transport monitor checks both listener presence and the pinned transport's `sync_serial.is_open` state. This is version-specific coupling, but narrow, explained, pinned to PyModbus 3.11.4 and supported by an actual loss/recovery test. It is not grounds for upgrading a working library or introducing another transport layer. Retain the test and revisit this check on upgrades; accessing a changed transport shape could otherwise silently weaken detection.

The raw PTY helper forwards bytes and never constructs Modbus responses. It keeps both slave descriptors, uses raw mode and closes descriptors/selectors on normal exit. Its blocking forwarding is adequate for the supplied bounded request/response traffic; this review does not claim general high-throughput full-duplex relay suitability.

The separate relay/default-disabled RTU workflow is accepted and documented correctly. Missing serial paths produce interface errors without stopping working TCP sampling/interfaces. Container PTYs require access to the actual host devpts inode and matching permissions; the documented overlay reflects this and the isolated container verification passed. These results establish software interoperability, not RS485 electrical, direction-control or physical bus reliability.

## 7. Lifecycle and resource management assessment

`SimulationManager._submit()` rejects conflicts, checks generation, owns a transition task and shields it from HTTP waiter cancellation. The manager lock is shared by lifecycle changes and failure cleanup. There is no second application manager or generic task queue.

`_select()` prepares/captures a candidate before interrupting the old runtime. `ActiveRuntime.open()` gates data, starts every configured-enabled interface, and only then creates the runner. The manager publishes the candidate identity after success. Old resources are closed before endpoint reuse. Partial startup failures close the candidate, retain uncertain ownership when cleanup fails, and only restore the old object when safe. Restoration preserves its values, controls, deadlines, RNG and desired flags; running/paused/stopped distinctions are tested.

`ActiveRuntime.close()` freezes execution, gates protocols, cancels the engine and shuts interfaces down in reverse order. Stop/shutdown retry owned uncertain resources. Tests cover same-port rebinding, obsolete-client disconnects, repeated switches, cancellation of request waiters, failed activation/restoration/cleanup, concurrent requests, stale generations and shutdown.

Unexpected engine termination immediately changes phase/generation, marks readings diagnostic and gates interfaces before supervised closure. An individual adapter worker/listener failure marks that interface failed, closes only its resources and reports degraded operation. Tests establish continued equipment advancement/unaffected TCP service and recovery of only the named interface. Old runtime callbacks are checked against active ownership and task identity.

`/health` is a host/runtime health policy, not proof that all protocols are currently serving: running/paused/intentionally stopped/disabled hosts can return 200. Unexpected degraded interfaces, engine failure and uncertain ownership return 503. Busy/loading/switching and per-interface readiness are separately visible in `/api/state`; health may vary during cleanup. HTTP/catalogue availability persists during industrial failure. Documentation's phrase “reports readiness” should be interpreted with this intentional stopped-state policy; clients requiring a serving endpoint must inspect interface `ready`.

Optional `If-Match` is a reasonable compatibility choice for this trusted development tool. An omitted header explicitly means “current runtime on receipt”; it cannot protect an old client's intent. New browser/automation clients should supply it. The server guard works; IR-02 concerns the browser manufacturing a new guard for an old callback, rather than absence of server checking.

Cleanup is cooperative and cannot promise a hard deadline against a library suppressing cancellation. The implementation documents restart as a last resort and retains uncertain ownership. No normal-path resource leak was demonstrated. Production orchestration is not warranted.

## 8. Client utility assessment

`scripts/read_modbus.py` retains single-acquisition operation and reusable functions accepting an existing TCP/serial client. It groups adjacent register reads within protocol limits without crossing gaps/splitting values, independently decodes wire order/scaling and returns units, raw words and acquisition timestamps. `monitor_modbus.py` reuses it with persistent connections, bounded polling cadence, error reporting/reconnection and final closure.

`scripts/read_opcua.py` reads actual DataValues and EngineeringUnits from external sessions, reporting status/type/node/source/server/acquisition timestamps. `monitor_opcua.py` reuses acquisition, subscribes by default, optionally polls, performs periodic health acquisition, reconnects and deletes subscriptions on exit. It is a latest-state monitor: notifications may coalesce and it does not promise every sample. Existing external-monitor recovery tests exercise real sessions.

Static `configuration/clients.py` supports legacy/v2 selection without importing the runtime or server. Ambiguous interface/device choices are rejected, including when some interfaces are disabled. Utilities do not read measurements from HTTP or internal state. The Modbus decoder does not call the server encoder. Their shared protocol library is acceptable independent-client evidence, although it is not cross-vendor certification.

Defaults are consistent with compatibility: Modbus defaults to the retained legacy chiller path (same PLC wire endpoint); OPC UA defaults to its composed installation. Reading the hybrid requires explicit interface/device selection. Documented RTU commands correctly supply the client PTY with `--serial`, rather than opening the server half. CLI examples do not select an installation through an internal/web shortcut; the operator selects it first.

`virtual_serial.py` refuses existing link paths and closes its pair in the normal Ctrl+C path. Automated virtual serial tests and the container smoke used its actual relay class. The exact interactive CLI Ctrl+C/symlink sequence was inspected, not independently replayed as a separate review command; the implementation report's broader manual CLI claims are not being reasserted as newly observed evidence.

## 9. Web application assessment

The browser stays generic and retains the original SVG/charts. Configuration drives equipment bindings, measurement/control creation, device cards, interface panels and maps. Independent readings show sampling metadata and are distinguished from aliases. There is no equipment-specific calculation or frontend-generated reading.

`reconstruct()` uses generation/build tokens around definition/SVG awaits. `acceptState()` rejects older generations/sequences; connection epochs protect response handling across reconnection. Old charts are destroyed, history is bounded, and switching clears old controls/maps/cards/SVG. The three actual Chrome/CDP tests exercise reconstruction, delayed responses, charts/history, equipment control/SVG changes and expanded interface/degraded states.

IR-02 is a real remaining isolation gap: callback authorship is not captured when constructing a control. The supplied delayed-response tests address stale responses, but not obsolete controls dispatching a fresh request after selection. The review reproduction uses an explicitly retained old DOM element and dispatched change event; a naturally occurring user timing race was not separately demonstrated. The underlying callback behaviour is nevertheless confirmed and violates the required obsolete-callback guard.

No cosmetic redesign is recommended. Correct the guard and add a focused browser regression alongside the existing reconstruction tests.

## 10. Deployment and dependency assessment

The separately tagged Docker build succeeded from the current tree. The image retains the Python 3.12.12 base, pinned runtime dependencies, unprivileged normal user, health check and plain application entry point. Compose publishes web/PLC/power/UA ports explicitly on host loopback and mounts simulations read-only. Network-only use does not require the serial overlay or relay.

The optional serial overlay grants access to one exact character device and bind-mounts the host inode; it does not require privileged mode or world-writable devices. A replacement host PTY requires remapping/recreating the container, as documented. The independent smoke used the same device grant/bind-mount mechanism with random host ports; it did not bring up or tear down the user's Compose project.

Direct dependencies are pinned and `pip check` passes on Python 3.12. PyModbus remains 3.11.4. asyncua 1.1.8 and pyserial 3.5 are appropriate real protocol implementations. asyncua brings cryptographic/date/address-space dependencies and aiosqlite, but the application initializes an in-memory server without a history/shelf/database. An upstream SQLite helper being installed is not an application database requirement.

IR-04 identifies a conditional transitive pin gap for Python 3.11. Additionally, `certifi` and `packaging` appear in the runtime lock despite not being required by the inspected runtime dependency metadata/application imports; they are used by development dependencies. Removing those unnecessary runtime pins would simplify the inventory, but is optional housekeeping rather than a separate blocking finding.

The repository Apache-2.0 licence applies to original project code; it does not replace dependency licences. asyncua's LGPLv3-or-later classification is confirmed by its installed metadata/COPYING and [release metadata](https://pypi.org/project/asyncua/1.1.8/). Vendored Chart.js retains its MIT notice and full licence. Installed Python packages retain their own notices, including certifi's MPL-2.0 licence.

Separate installation of an unmodified LGPL dependency is useful but does not itself settle redistribution obligations. Before distributing bundled images/products, verify the accompanying notices, GPL/LGPL text, corresponding-source provision and ability/permission to replace or modify the library under the applicable terms; do not describe the whole bundle as Apache-only. [LGPLv3 section 4](https://spdx.org/licenses/LGPL-3.0-or-later.html) describes combined-work notice and library-replacement conditions. This is a distribution-review obligation/uncertainty, not a finding that the current unredistributed working tree violates a licence or that original code must automatically be relicensed. No authentication or licence-management infrastructure is recommended.

## 11. Actual test execution and results

| Independently executed verification | Actual result |
| --- | --- |
| `.venv/bin/pytest -q -p no:cacheprovider` | **151 passed, 1 warning in 57.72 s** |
| Browser cases within the full suite | **3 passed**, none skipped; actual headless Chrome/CDP |
| Temporary review probes, outside repository | **3 passed in 4.73 s**; these assert the demonstrated defects, not corrected behaviour |
| `.venv/bin/pip check` | No broken requirements; pip also reported its unwritable cache and disabled that cache |
| `git diff --check` | Passed |
| Diff of original engine/behaviours/chiller YAML/SVG/test bench against HEAD | Empty |
| `docker build -t n3-independent-review:20261208 .` | Passed; dependencies/build layers were cached |
| Isolated Docker network/virtual serial smoke | Passed; catalogue has five available entries; TCP/UA/RTU reads and lifecycle operations succeed |
| Review container cleanup | Verified no matching review container remained |

The regression warning is Starlette's use of the deprecated AnyIO `BlockingPortal` alias. It is not a protocol/test failure. The implementation report's 151-test/three-browser claim is independently reproduced, with a different actual duration.

The container smoke selected `chiller-opcua` and `chiller-hybrid` after default TCP activation; read PLC unit 1, temperature unit 11 and separate power unit 2; read UA supply temperature; enabled and read RTU units 11/12/13 over the host relay; and executed pause/stop/start/reset. Host loopback ports were 32775 (web), 32773 (PLC), 32774 (power), 32772 (UA). These were disposable verification endpoints, not recommended permanent settings. Container teardown completed and the pair was closed. The separate review image remains local.

The first temporary Docker harness attempt used an incorrect catalogue response key and stopped before protocol smoke; its `finally` removed the container. Correcting only that temporary harness produced the successful run above. This was not an application defect.

The suite meaningfully covers behavioural parity, encoding fixtures, external transports and lifecycle failure paths. Legacy engine-failure assertions were adapted from expecting host teardown to asserting retained host, failed health, closed interface and successful recovery; this strengthens the new contract rather than hiding failure. Legacy catalogue/browser fixtures isolate their old entries while new tests cover the expanded set. Fault injection is used for exceptional startup/cleanup/publication paths alongside real resources, not fake successful protocol responses.

Coverage gaps exposed by review are the three findings below. Additional focused assertions should cover integer representability, old DOM handlers and bounded instrument initial validation. A suspended-candidate UA quality test would strengthen the readiness evidence. Timing-based waits and ephemeral-port reservation have ordinary local-test limitations, but no failure or leak was observed in this run.

Not independently performed: physical RS485 tests, other serial parameter/hardware combinations, other operating systems/browsers, a clean uncached dependency download, Python 3.11 execution (no `python3.11` executable available), cross-vendor OPC UA client certification, or a separately replayed interactive CLI Ctrl+C session. These are not implied by the successful Linux/Chrome/3.12/PTy evidence. The accepted hardware exclusions are not deficiencies.

## 12. Prioritised findings

### IR-01 — High — Accepted integer values can break OPC UA reads without failing interface health

**Confirmed defect.** Sources: `configuration/__init__.py:168–177` (`check_value`), `engine/__init__.py:12–22` (`reset`), `protocols/opcua/__init__.py:47–64` (`start`) and `:75–90` (`publish`); v2 UA mapping validation in `configuration/installation.py:235–245` checks identities but not value representability.

`check_value()` accepts an integral Python float for `dtype: int`; engine initialization preserves its Python type for scheduled measurements. The OPC UA adapter constructs `ua.Variant(reading['value'], Int64)` without normalizing or checking the value. asyncua accepts that local object but cannot serialize the float as an Int64 response.

**Evidence:** in a temporary copy, change only `signals.compressor_speed.initial` from `2900` to `2900.0` in the shared model. Preparation and UA activation succeed. Pause before its scheduled update, connect an independent asyncua client and read `plc.compressor_speed`. It returns **BadInternalError**, while manager phase is `paused` and `healthy` is **True**. The first update normally casts the model value, so the supplied integer-spelled fixture hides this; a paused installation retains the defect indefinitely. UA Int64 bounds also lack explicit mapping validation, which should be addressed with the typing fix.

**Consequence:** configurations accepted as valid can expose unreadable typed industrial data while reporting successful operation. Local publication-task supervision is insufficient because serialization can fail in client response processing instead.

**Recommended correction:** establish representable protocol scalar values before exposure, preserving existing engine numerics/alias semantics. Normalize valid integral values at the UA boundary, validate mapped initial values against Int64 bounds before interrupting a runtime, and handle later unrepresentable values with explicit bad quality/error rather than a Good cached value that cannot be encoded. Add real read/subscription tests for integral-float initial values and boundary/overflow cases; assert prior-runtime preservation for rejected candidates.

### IR-02 — Medium — Obsolete browser controls are relabelled with the new runtime generation

**Confirmed defect.** Sources: `web/static/app.js:54–59` (`post`), `:95–109` (`buildPresentation`) and `:172–177` (`buildDevicesAndInterfaces`). Server guards in `runtime.py:239–253` correctly check the supplied generation.

Generated event handlers do not capture their configuration generation. When invoked later, `post()` takes `current.generation`; an old control is therefore permitted to act on a different simulation sharing the control name. Interface handlers similarly consult current interface state before posting and may address a reused identity or throw when it no longer exists.

**Evidence:** actual isolated Chrome probe retains the old chiller's `control-enabled` DOM reference, selects `test-bench`, then dispatches `change` on that old element with `checked=false`. The test bench's authoritative `controls.enabled` becomes false. Old/current generations were `[1, 2]`; the new generation header made the request valid. This demonstrates obsolete callback handling explicitly, not a stale HTTP response or an unguarded legacy client.

**Consequence:** generation-aware reconstruction does not fully isolate control intent across selection/reset. A delayed obsolete callback can affect the new runtime even though charts/DOM were replaced.

**Recommended correction:** capture generation (and connection epoch where applicable) when creating simulation-specific handlers. Reject callbacks whose authorship no longer matches, and pass their captured generation through the request helper. Guard interface lookup before using current state. Add a real browser regression retaining an old control/interface callback across selection and reset and asserting no new-runtime mutation.

### IR-03 — Medium — Modbus mapping validation uses model initial values for sampled instruments

**Confirmed defect.** Sources: `configuration/installation.py:145–157` (`validate_mappings`), `configuration/__init__.py:151–157` (initial encoding check), and `engine/instruments.py:29–39` (`_sample`).

The resolver synthesizes measurement metadata with `initial=model.measurements[source].initial` for both aliases and independent instruments. Independent readings actually apply their own noise, bounds and scalar conversion. Encoding validation is therefore checking a different value from the value the interface exposes.

**Evidence:** in a temporary hybrid copy, set the power instrument's noise to zero and maximum to 1.0 kW. The unchanged backend produces a valid initial instrument reading of 1.0. Mapping it to uint16 with scale 0.0001 has independently expected raw value **10000**, within range. Preparation instead rejects it with “initial value exceeds encoding” because it validates the equipment source's 9.2 kW, raw 92000. The temporary probe verifies both the actual bounded reading and the rejection.

**Consequence:** supported device bounds and register encodings cannot always be combined through YAML, undermining the required ability to add independently sampled devices without code changes. Checking the unsampled source also fails to establish whether noisy sampled values are representable.

**Recommended correction:** separate address/schema validation from instrument-value representability. Validate aliases against their source and sampled measurements against their declared transformation/bounds and a correct initial reading contract, without consuming model RNG or changing instrument sequences. Keep runtime overflow diagnostic handling. Add focused valid bounded-instrument and invalid/noisy-range tests; avoid duplicating the full simulation evaluator in the resolver.

### IR-04 — Low — Lock files omit a conditional dependency for advertised Python 3.11 support

**Confirmed metadata gap; Python 3.11 execution not performed.** Sources: `pyproject.toml:9`, both lock files, `docs/development.md` opening section; installed asyncua 1.1.8 distribution metadata and `asyncua/common/utils.py:145–150`.

The project declares Python >=3.11 and documentation permits it. asyncua requires `wait-for2==0.3.2; python_version < '3.12'`, and its runtime helper imports `wait_for2` on that branch. Neither lock file includes the conditional pin.

**Evidence:** inspected installed `Requires-Dist` and implementation, then checked both lock files. They were resolved on Python 3.12, where that dependency is inactive. Normal pip resolution may install the missing dependency automatically, so this is not a demonstrated installation failure; it is an incomplete locked dependency closure for an advertised supported runtime.

**Consequence:** “full transitive pins” is not accurate for Python 3.11, and offline/no-dependency installation from the stated lock set cannot supply that runtime requirement.

**Recommended correction:** include the version/marker in both relevant lock sets and verify on Python 3.11, or explicitly narrow supported/tested installation guidance. No dependency upgrade is needed. Retain the working Python 3.12/Docker baseline.

## 13. Recommended corrections

Address IR-01 first because it affects the industrial acquisition contract and can escape health supervision. Then close IR-02's control-authorship gap and IR-03's validation mismatch. Add the focused regressions described above and rerun the full suite, actual browser cases and relevant protocol integration cases. Resolve IR-04 alongside dependency documentation; it need not delay continued Python 3.12 local investigation.

Do not change established chiller values/encodings or rebuild the architecture to solve these issues. They call for targeted validation/adaptation and generation propagation. Keep the existing deterministic/wire fixtures and retained-host failure assertions intact. Before external redistribution, complete the LGPL/bundled-notice check described in section 10; this is separate from simulator functional acceptance.

## 14. Accepted limitations

IO-Link is intentionally absent. RTU is intentionally disabled initially and separately created virtual serial endpoints are an accepted operator step. Physical RS485 and hardware-grade thermodynamics are outside scope. Anonymous/NoSecurity read-only OPC UA and unauthenticated Modbus are appropriate only for the documented trusted development networks.

One simulation is active at a time; switching interrupts connections. No database/history, every-sample delivery or cross-protocol atomicity is promised. Source sampling, protocol polling/subscription publication and browser refresh are distinct. Ages/timestamps use the documented simulated clock. Default UA value subscriptions need not notify unchanged readings simply because a backend sample revision advanced.

Runtime configuration is captured until explicit selection/reload, not dynamically edited. Optional generation headers intentionally preserve legacy HTTP semantics. PTY container mappings do not follow replacement host device inodes. The pinned serial-handle check requires attention on PyModbus upgrades. Cooperative library cleanup can require restart in exceptional ownership failure. None of these accepted limitations requires additional orchestration, physical hardware testing or automatic serial management for this iteration.

## 15. Overall readiness recommendation

**Ready subject to identified corrections.** The supplied configurations and genuine industrial transports work, the architecture remains understandable, and the reported regression/browser/Docker results are substantially corroborated. There is no demonstrated fundamental architectural failure or reason for a rewrite.

Complete IR-01, IR-02 and IR-03 with their focused regression assertions before accepting the expanded configuration/lifecycle guarantees. IR-04 requires a small lock/support-policy correction. Continued local testing of the supplied installations on Python 3.12 is reasonable while those corrections are reviewed. No correction, commit, push or merge was performed as part of this independent review.
