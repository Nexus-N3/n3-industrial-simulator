# Final independent acceptance review

Review executed: 2026-12-09; filename retains the requested review-series date.  
Branch: `feature/multi-simulation-support`  
HEAD: `59621c89a27f85e11d07209c843c6805f0aab472`  
Disposition: **Accepted with documented non-blocking limitations.**  
Remaining blockers: **None identified.**

## 1. Executive summary

The four original findings are resolved in the reviewed working tree. IR-01,
IR-02 and IR-03 are **Closed**. IR-04 is **Closed with documented limitation**:
the correct conditional dependency is pinned, but Python 3.11 execution remains
unverified because no suitable interpreter is available locally.

Independent execution produced **197 passed, 1 warning in 95.98 seconds**, with
no failures or skips. This includes all six actual Chrome tests, the real OPC UA
read/subscription correction cases, real TCP and virtual-serial RTU exchanges,
deterministic compatibility fixtures, and lifecycle/failure recovery tests.
Compilation, installed dependency consistency and `git diff --check` passed.
A separately tagged Docker build succeeded and its disposable deployment passed
real TCP, OPC UA, three-address RTU, interface recovery and lifecycle checks.

No new material defect or regression was established. The corrections preserve
the accepted architecture and are proportionate to a lightweight acquisition
development companion. The implementation is ready for local acceptance testing
and subsequent merge. This review does not itself perform acceptance testing by
the user, commit, push or merge.

## 2. Reviewed repository state and scope

The review covered the complete uncommitted implementation: **22 modified tracked
files and 48 untracked files** before this report. Inspection included source,
YAML definitions/maps/assets, deployment files, acquisition utilities, tests and
documentation, rather than only the tracked diff. The branch and HEAD match the
corrections report. There is no committed intermediate corrections snapshot, so
the correction descriptions were checked against final sources and executable
evidence; historical pre-correction red-test runs were not represented as newly
reproduced runs.

References:

- [Architecture review](2026-12-08-multi-simulation-architecture-review.md).
- [Stage 1 implementation report](2026-12-08-stage-01-simulation-selection-implementation-report.md).
- [Protocol expansion implementation report](2026-12-08-multi-simulation-protocol-expansion-implementation-report.md).
- [Independent integrated review](2026-12-08-multi-simulation-protocol-expansion-independent-review.md).
- [Corrections report](2026-12-08-multi-simulation-protocol-expansion-corrections-report.md).

Only this report was created in the repository by the review. No application
source, configuration, dependency or repository test was edited. Supplementary
probes lived in `/tmp` and modified disposable configuration copies. Tests used
temporary roots, ephemeral loopback ports and Chrome profiles. The Docker smoke
used random host ports, a new raw PTY pair and its own auto-removing container.
Existing deployment configuration and the user's simulator were not used or
interrupted. Normal compilation/test cache artifacts are not implementation edits.

## 3. Original finding closure matrix

| Finding | Original severity | Verified correction and principal evidence | Closure | Remaining limitation |
| --- | --- | --- | --- | --- |
| IR-01: OPC UA serialization/representability | High | Shared scalar boundary; static and actual initialized-candidate checks; consistent node/publication conversion; serializable bad quality and recovery. Real reads/subscriptions and suspended-candidate test passed. | **Closed** | Initial validation does not guarantee representability throughout a future trajectory; later invalid readings carry explicit bad quality. |
| IR-02: obsolete browser callbacks | Medium | Presentation callbacks capture generation/connection epoch; stale callbacks cannot relabel commands. Actual retained-handler/reset/reconnect regressions passed, with backend state checks and zero POST assertions. | **Closed** | Unguarded legacy HTTP clients intentionally target the runtime current on receipt. |
| IR-03: sampled-instrument mapping validation | Medium | Pure observation transform shared by sampler/validator; full initial noise-envelope endpoints; identity-only compatibility projection. Exact bounded-power reproduction and later-overflow recovery passed. | **Closed** | Static initial-envelope validation is not full trajectory analysis; runtime encoding diagnostics remain necessary. |
| IR-04: conditional dependency lock gap | Low | Both locks contain the exact `wait-for2` version/marker required by installed asyncua metadata; marker evaluation and Python 3.12 dependency checks passed. | **Closed with documented limitation** | Python 3.11 execution unavailable; no interpreter installed for this review. |

## 4. Detailed correction verification

### IR-01 — OPC UA scalar serialization and quality

Source evidence:

- [scalar_value()](../../src/industrial_simulator/protocols/opcua_values.py#L5)
  accepts exact Booleans, finite numeric Doubles and integral Int64 values within
  `[-2**63, 2**63-1]`. It converts integral floats to Python `int`, rejects
  fractional/non-finite values, strings and Boolean-as-number inputs, and checks
  the range before conversion. An already-rounded float equal to `2**63` is
  correctly rejected; the maximum exact integer remains accepted.
- [Static OPC UA mapping validation](../../src/industrial_simulator/configuration/installation.py#L240)
  checks the mapped initial observation contract during preparation.
  [OpcuaInterface construction](../../src/industrial_simulator/protocols/opcua/__init__.py#L19)
  separately validates the constructed engine's actual initial snapshot.
  [Candidate construction](../../src/industrial_simulator/runtime.py#L282)
  precedes `old.close()`, so those failures cannot interrupt the active runtime.
- [Node creation](../../src/industrial_simulator/protocols/opcua/__init__.py#L67)
  and [publication](../../src/industrial_simulator/protocols/opcua/__init__.py#L98)
  call the same conversion helper. Conversion affects the protocol payload only;
  equipment and instrument values are not rewritten.
- Later scalar conversion failure produces a Null Variant with
  `BadOutOfRange`, source/server timestamps and a device/measurement-keyed
  `value_errors` explanation. Publication continues for other nodes. A valid
  subsequent revision restores Good quality and clears the affected diagnostic.

Regression evidence, all independently executed in the full suite:

- [Paused initial reads/subscriptions](../../tests/integration/test_review_corrections.py#L22):
  integer `2900`, float `2900.0`, minimum and maximum Int64 each return Good,
  correctly typed integer values over real UA reads and subscription callbacks
  at elapsed time zero. The original backend Python type is asserted unchanged.
- [Initial rejection](../../tests/integration/test_review_corrections.py#L50):
  fractional and both overflow candidates leave the prior runtime object,
  generation and connected TCP client intact and readable.
- [Later invalid values and recovery](../../tests/integration/test_review_corrections.py#L93):
  fractional and positive/negative overflow readings produce actual bad-quality
  reads and subscription notifications, with a Null read payload and diagnostic.
  Another UA measurement and another TCP listener remain readable; a valid
  integral float recovers as Good Int64. Fault injection supplies exceptional
  authoritative readings; it does not fabricate successful protocol responses.
- [Suspended-candidate activation](../../tests/integration/test_review_corrections.py#L136):
  a later interface startup is deliberately held after candidate UA startup.
  The manager still identifies the old runtime and reports switching. Repeated
  real reads return `BadWaitingForInitialData`, and the first subscription
  notification is not Good. Good publication begins after activation is released
  and committed. Thus an accessible uncommitted endpoint cannot present those
  measurements as live Good-quality data.
- [Scalar unit cases](../../tests/unit/test_scalar_and_observation_contracts.py#L18)
  cover exact limits, invalid numeric/type cases, Boolean and Double handling.

An additional independent `/tmp` probe distinguished declared initial values from
actual initialized observations. In a disposable model, `compressor_speed`
retained declared initial `2900` but used an on-change constant of `2**63`.
Static preparation succeeded and engine initialization produced `2**63`.
Selection then failed with 422/bounds diagnostics before interruption; the old
runtime/generation stayed unchanged and its real TCP connection remained readable.
This verifies the second validation boundary directly rather than inferring it
from tests rejected during static preparation.

Stable namespace URI/string NodeIds, Boolean/Int64/Double declarations,
EngineeringUnits, and timestamp formulas remain in place. Expanded tests verify
browse/read/units/read-only behavior, frozen source timestamps during pause,
shared backend observations and interface recovery. Source timestamps still use
runtime/reset epoch plus simulated sample time; server timestamps use UTC
publication time. **Closure: Closed.**

### IR-02 — Browser command authorship

[currentAuthor(), validAuthor() and post()](../../src/industrial_simulator/web/static/app.js#L54)
retain and check generation plus connection epoch. `post()` sends the supplied
captured generation and returns before issuing a request when authorship is stale.
[buildPresentation()](../../src/industrial_simulator/web/static/app.js#L101)
captures definition generation/epoch for equipment controls, lifecycle actions
(including reset) and the legacy Modbus toggle.
[Named interface callbacks](../../src/industrial_simulator/web/static/app.js#L173)
capture the same information and guard identity lookup before using current state.

This closes both reused-identity mutation and removed-identity lookup problems.
The [WebSocket close path](../../src/industrial_simulator/web/static/app.js#L262)
increments epoch and clears/reconstructs presentation; retained callbacks cannot
survive reconnect even when runtime generation is unchanged. Existing async
definition/SVG rebuild tokens and response ordering remain intact.

Host-wide simulation selection intentionally uses the current selector value and
current author at click time; it does not retain a previous simulation's command.
The initial setup stop callback permits cleanup when initial activation fails
without an active presentation. Its applicability was inspected alongside manager
stop/owned-resource cleanup and the initial-failure API recovery tests. This
specific failed-startup UI path is supported by source inspection, not an
additional seventh browser test.

The three new real browser regressions retain old equipment/interface/lifecycle
callbacks across selection, reused `plc_tcp`, removed `power_tcp`, reset, and an
actual page WebSocket close/reconnect. They assert unchanged authoritative
`/api/state`, zero obsolete POSTs where instrumented, absence of browser
exceptions, and successful commands through newly constructed controls. Existing
three browser cases retain chart/SVG/history, delayed-response and expanded
interface/degraded-state assertions. All six passed without skips.

The backend's optional guard contract remains unchanged:
[expected_generation()](../../src/industrial_simulator/web/app.py#L81) returns
`None` for an omitted header, and the manager binds that operation to the current
generation. `test_health_semantics_and_legacy_actions` independently passed
unguarded pause/stop/start/reset, Modbus toggle and equipment controls. Guarded
obsolete requests remain rejected by API and manager tests. **Closure: Closed.**

### IR-03 — Instrument observation mapping validation

[instrument_value() and initial_values()](../../src/industrial_simulator/measurement_values.py#L8)
contain only the observation transform: optional noise addition, lower/upper
clamping and the established Boolean/integer-round/float conversion. Identity
aliases return their source unchanged. The sampler retains its random draw
predicate, stream and draw order and calls this helper in
[_sample()](../../src/industrial_simulator/engine/instruments.py#L30).

[validate_mappings()](../../src/industrial_simulator/configuration/installation.py#L147)
checks transformed initial observation endpoints, then reuses existing structural
mapping checks. The transform is monotone over the allowed noise interval;
checking both endpoints covers permitted initial draws, including rounding and
bounds. [validate_encoding()](../../src/industrial_simulator/configuration/__init__.py#L162)
retains the established scale division, integer rounding and `struct.pack` range
check. Existing address width/range, overlap, table/type, unit and endpoint
validation remains operative.

The [legacy model-name compatibility projection](../../src/industrial_simulator/configuration/installation.py#L264)
is now limited to mapped identity aliases. Sampled-only installations use actual
v2 device mappings and avoid a second invalid model-source check.

Independent execution confirmed the original reproduction exactly:

| Quantity | Observed/asserted value |
| --- | --- |
| Equipment source power | 9.2 kW |
| Instrument noise | 0 |
| Instrument maximum | 1.0 kW |
| Backend observation | 1.0 kW |
| Register encoding / scale | uint16 / 0.0001 |
| Real external TCP register | **10000** |

The [real TCP reproduction](../../tests/integration/test_review_corrections.py#L66)
asserts both equipment and observation values before the independent wire read.
The [later-overflow test](../../tests/integration/test_review_corrections.py#L179)
asserts raw 9200 initially, actual Modbus exception 4 after overflow, continued
service on the unaffected PLC listener, and recovery to raw 9200.

The 30 scalar/observation unit cases include bounded noisy ranges, negative/raw
overflow, an upper-noise endpoint that overflows while nominal input fits,
clamp-before-round behavior, unchanged aliases, alias encoding rejection and a
sampled-only listener. Additional disposable probes rejected negative and NaN
noise amplitudes and reversed bounds. The endpoint tests concern unrepresentable
noise envelopes; they should not be confused with schema validation of a negative
noise amplitude, which the supplementary probe checked separately.

Repeated preparation preserves global RNG state. Fixed-step comparisons preserve
model values, device values, equipment RNG state and every instrument RNG state.
Existing tests also show removing an unrelated sensor does not perturb remaining
streams. The resolver does not evaluate model behaviors or consume RNG; the pure
helper does not duplicate the numerical engine. **Closure: Closed.**

### IR-04 — Conditional dependency pin

Both [runtime lock](../../requirements.lock#L32) and
[development lock](../../requirements-dev.lock#L39) contain exactly:

```text
wait-for2==0.3.2; python_version < "3.12"
```

Installed asyncua 1.1.8 `Requires-Dist` reports the same requirement. Its installed
`common/utils.py` selects `asyncio.wait_for` on Python >=3.12 and imports
`wait_for2` below that boundary. Evaluating the installed requirement marker
returned true for 3.11 and false for 3.12. A comparison of both lock files against
HEAD confirmed every pre-existing package/version pin is preserved.

The local interpreter is **CPython 3.12.13**; `pip check` reports no broken
requirements. The image retains **Python 3.12.12-slim**, also verified at runtime
with a passing in-container dependency check. PyModbus 3.11.4, asyncua 1.1.8 and
pyserial 3.5 remain pinned. Dependency/development documentation accurately
distinguishes advertised Python >=3.11 support from executed 3.12 coverage.

`python3.11` is unavailable. No additional interpreter or dependency was installed,
and no Python 3.11 execution result is claimed. Correcting the lock's conditional
closure is sufficient to close the original metadata finding while retaining that
explicit test limitation. **Closure: Closed with documented limitation.**

## 5. Regression and architectural assessment

| Area | Independent assessment |
| --- | --- |
| Discovery/selection | Five supplied catalogue entries remain available; deterministic discovery, invalid/duplicate handling, containment, refresh and revalidation tests pass. |
| One active runtime/lifecycle | Existing manager remains sole authority; preparation, shielded transitions, single ownership, readiness gate and generation ordering remain intact. |
| Failure/restoration | Running/paused/stopped rollback, occupied-port startup failure, partial activation unwinding, cleanup uncertainty/timeouts, conflicting operations, cancelled waiters, task supervision and shutdown tests pass. |
| Independent interfaces | Actual TCP listener loss, serial loss and UA publisher failure are detected; unaffected acquisition/sampling continues and named retries recover. |
| Configuration/model reuse | Direct YAML composition, explicit aliases, exact source type/unit binding, scoped maps and captured assets remain. No inheritance/evaluator/orchestration mechanism was added by the corrections. |
| Authoritative measurements | Equipment and device observations remain backend-owned; protocols/browser expose them rather than sampling independently. Shared TCP/UA and TCP/RTU tests pass. |
| Original numerical compatibility | Original engine, behaviors and legacy chiller/test-bench fixtures have no diff against HEAD. Exact composed/legacy equivalence passes across 100 fixed steps twice, controls/interlocks/faults and reset, including RNG/deadlines and alias equality. |
| Modbus wire compatibility | Original encoder remains unchanged; independent raw fixtures cover the full initial 16-register PLC block, holding setpoint and discrete inputs, plus unit/listener scoping and external write rejection. |
| Independent utilities | Existing reader/monitor acquisition and decoding remain separate from server state/encoding. Client-selection/argument, real external reads, monitor reconnection and cleanup tests pass. |
| Browser reconstruction | Six actual Chrome tests pass for controls, chart disposal/history, SVG/definition ordering, device/interface rebuilding, degraded presentation and reconnect. |
| Local/container execution | Full local suite and isolated image deployment pass on Python 3.12. |

The new helpers are appropriately scoped. `measurement_values.py` owns one shared
observation transform and pure initial endpoints; `opcua_values.py` owns protocol
scalar representability without importing the UA server library. Configuration
keeps structural validation, engine instrumentation keeps sampling/RNG/deadlines,
and the adapter keeps wire quality/publication. No complete evaluator, second
lifecycle authority or unnecessary new product responsibility was introduced.

## 6. Actual independent automated results and assertion quality

Executed from repository root:

```text
.venv/bin/pytest -q -p no:cacheprovider
197 passed, 1 warning in 95.98s (0:01:35)
```

There were no skips. A separate collection check also found 197 cases. The single
warning is Starlette `testclient.py:45` using the deprecated AnyIO
`anyio.abc.BlockingPortal` alias. This matches the warning recorded before the
corrections; it is not an application failure.

| Verification within that full run | Result |
| --- | --- |
| Scalar/observation correction unit cases | 30 passed |
| Real correction integration cases | 13 passed |
| Actual browser cases | 6 passed |
| Existing expanded protocol cases | 9 passed |
| Remaining catalogue, configuration, engine, encoding, utilities, manager, API and legacy protocol cases | Passed |

The correction adds 46 cases relative to the prior report's 151-case baseline:
30 unit, 13 integration and three additional browser cases. This arithmetic and
the current pass count are verified; the historical 151-case run is reference
evidence rather than a rerun against a reconstructed pre-correction tree.

Assertions target the original failures: actual serialized UA values/status and
notifications, exact raw Modbus registers, unchanged runtime objects/generations,
independent backend HTTP state, zero obsolete commands, exact RNG state and
activation gating. The bounded example is not made green by loosening encoding
checks; invalid envelopes/aliases remain rejected. Bad UA readings are not hidden
by stopping the whole interface or leaving a stale Good value. Fault injection
is limited to reaching exceptional states or holding startup around real servers.

No original numerical or wire assertion was weakened in the tracked diff. The
application failure test's old lifespan exception expectation was replaced during
Stage 1 by explicit live failed-health, closed-interface, diagnostic-state,
catalogue-access and successful-recovery assertions, consistent with the accepted
supervision contract. Legacy catalogue tests isolate legacy fixtures while separate
expanded cases assert all five entries; this is not suppression of v2 coverage.

## 7. Actual browser verification

All six tests in
[test_simulation_selection_browser.py](../../tests/browser/test_simulation_selection_browser.py)
ran real headless Chrome via CDP, with a separate local Uvicorn process and
temporary profiles/configuration. No result was inferred from HTTP-only tests:

1. Rebuild charts/SVG/controls/history, operate controls, reset, stop/start and
   refresh catalogue.
2. Reject deliberately delayed real definition and SVG responses after selection.
3. Rebuild expanded installations/devices/interfaces and show isolated RTU failure.
4. Reject a retained obsolete equipment control and verify current controls work.
5. Reject reused/removed interface and pre-reset equipment/interface/lifecycle
   callbacks, with zero POSTs and authoritative state assertions.
6. Close the actual page WebSocket, reconnect at the same runtime generation but
   new connection epoch, reject retained equipment/legacy-toggle callbacks, and
   operate newly constructed controls.

The fixture treats a present browser that cannot start as failure and records
uncaught browser exceptions. Neither condition occurred. Broader browser/platform
certification is not implied by these six functional tests.

## 8. Actual industrial protocol verification

**Modbus TCP:** Real PyModbus servers and external clients passed original and
expanded tests for known words, concurrent requests, partial reads, register
encodings/scales/order, read-only errors, multiple unit IDs/listeners, client
disconnection and recovery. The bounded 1.0 kW/raw 10000 reproduction and later
exception-4/recovery path passed independently.

**OPC UA:** Real asyncua sessions passed browse, typed reads, units, read-only
rejection, subscription updates, timestamps, pause, endpoint disable/re-enable,
monitor reconnect, multiple devices and shared readings. Correction cases add
Int64 float normalization/boundaries, bad-quality wire serialization, recovery,
pre-interruption rejection and suspended-candidate activation checks.

**Modbus RTU:** Actual serial frames passed through two Linux raw PTYs and a byte
relay; this does not substitute TCP for RTU. Tests exercised units 11/12/13,
independently specified raw words, unknown addressing, external write rejection,
disable/re-enable, real serial loss/replacement and unaffected TCP operation.
The isolated container repeated real external serial reads at all three addresses.
No physical RS485 hardware validation was performed or claimed.

## 9. Docker, compilation and dependency verification

| Check | Actual independent result |
| --- | --- |
| `.venv/bin/python -m compileall -q src scripts tests` | Passed |
| `.venv/bin/pip check` | No broken requirements found |
| `git diff --check` | Passed |
| Installed asyncua conditional metadata and marker evaluation | Matches both lock files; true on 3.11, false on 3.12 |
| Existing lock version comparison to HEAD | All existing pins preserved in both files |
| `docker build -t n3-final-independent-review:20261209 .` | Passed; Docker reused matching cached application/dependency layers |
| Image Python and `pip check` | Python 3.12.12; no broken requirements found |
| Disposable container protocol/lifecycle smoke | Passed; container stopped and auto-removed |

The successful build used the current Dockerfile/context and produced image
`sha256:9994c1050730da9715ace8f6df1ca01cecae16455dbdd59381e5fecb7c8cc4e3`.
It was a valid cached build, not a fresh download/reinstallation of every package.
Neither fresh registry resolution nor a no-cache build is claimed.

The smoke container was `n3-final-review-0cedaffffb`. Random loopback host ports
were web **32771**, PLC TCP **32769**, power TCP **32770** and UA **32768**.
Its disposable simulation tree changed only the RTU path to the temporary mounted
PTY. The device grant plus host-inode bind followed the accepted serial overlay
mechanism, with the host's unprivileged UID/GID and no privileged mode.

Executed checks covered all five available catalogue entries, a known default
PLC read `[0x4140, 0]`, selection to UA with a Good Int64 read and correct °C units,
selection to hybrid, PLC unit 1 and probe unit 11 on one listener, power unit 2 on
the other, independent power disable/re-enable with continued PLC service,
enablement and genuine RTU reads at units 11/12/13, and stop/start/reset/pause
with generation advance and healthy final state. The PTY relay and temporary tree
were cleaned up. A subsequent Docker process listing showed no running containers.
The review image remains available locally.

Initial sandbox attempts denied Docker/socket access. The same isolated checks
were then executed successfully with permission; those initial environment denials
were not counted as application failures. `pip check` also printed an unwritable
cache warning locally/in-container, then completed successfully without changing
dependencies. This is separate from the single pytest deprecation warning.

## 10. New findings

**None.** No additional required correction was established for the simulator's
intended functionality, correctness, reliability or maintainability. No speculative
architecture or additional functionality is proposed by this acceptance review.

## 11. Accepted limitations and outstanding non-blocking obligations

- Python 3.11 execution remains unverified. Conditional dependency metadata/pins
  are correct; Python 3.12 is the verified development/deployment environment.
- RTU verification covers virtual Linux serial transport at the tested topology;
  physical RS485 wiring, termination, electrical behavior and hardware timing are
  outside this review.
- The pre-existing Starlette/AnyIO deprecation remains non-blocking.
- OPC UA remains anonymous, read-only and intended for trusted development
  networks. Initial quality gating and later bad quality do not provide certified
  industrial conformance or guarantee every future observation is representable.
- Legacy HTTP generation guards remain optional. Clients requiring old-command
  isolation must send their authored generation. The browser does so and also
  rejects obsolete connection epochs.
- Async publication can lag backend samples; no atomicity across separate protocol
  requests/interfaces or delivery of every generated sample is promised.
- One active simulation, one manager/worker, direct YAML composition, explicit
  aliases and independent backend sampling remain accepted. RTU stays disabled by
  default; manual virtual serial setup is retained. Cooperative cleanup can still
  require a process restart after unrecoverable OS/library failure.
- LGPL redistribution considerations remain a separate distribution obligation;
  this technical review is not a legal compliance determination. IO-Link remains
  deferred. Neither item is reopened as implementation work here.
- This review did not install interpreters, exercise additional browser/OS
  combinations, perform endurance/certification testing, or validate physical
  equipment. These limits do not block the intended local acceptance activity.

## 12. Final readiness recommendation

**Accepted with documented non-blocking limitations.**

IR-01, IR-02 and IR-03 are closed. IR-04 is closed with the documented Python 3.11
execution limitation. The independent automated, browser, protocol and isolated
container results support readiness for local acceptance testing and subsequent
merge to main. **No remaining blocker was identified.** No correction, commit,
push or merge was performed by this review.
