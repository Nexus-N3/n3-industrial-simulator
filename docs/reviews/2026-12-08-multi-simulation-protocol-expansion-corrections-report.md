# Integrated review corrections report

Date: 2026-12-08  
Branch: `feature/multi-simulation-support`  
Status: corrections implemented locally; ready for final independent review  
No commit, push or merge performed

References:

- [Architecture review](2026-12-08-multi-simulation-architecture-review.md).
- [Stage 1 implementation report](2026-12-08-stage-01-simulation-selection-implementation-report.md).
- [Consolidated implementation report](2026-12-08-multi-simulation-protocol-expansion-implementation-report.md).
- [Independent integrated review](2026-12-08-multi-simulation-protocol-expansion-independent-review.md).

## 1. Starting repository state and baseline

The checkout remained on `feature/multi-simulation-support`, HEAD `59621c8`
(`Document multi-simulation architecture review`). The working tree already
contained the uncommitted Stage 1 and consolidated implementation, modified tracked
files, untracked source/configuration/tests/documentation, and the independent review
report. All of that work was preserved; no reset, checkout, commit or merge was used.

The full pre-correction suite was actually executed:

```text
.venv/bin/pytest -q -p no:cacheprovider
151 passed, 1 warning in 59.37s
```

The warning was the existing Starlette/AnyIO `BlockingPortal` alias deprecation.
The branch/status, relevant implementations and review evidence were inspected.
A pre-source-edit SHA-256 inventory was retained outside the repository to check
protected files and existing review documents after implementation.

Focused regression assertions were added before correcting the functional defects.
The initial reproduction run produced **3 failed, 3 passed in 15.18 seconds**:

- Paused initial OPC UA integer spelled `2900.0` failed serialization.
- The bounded power instrument's uint16 mapping was rejected.
- An obsolete chiller control changed the selected test bench's authoritative state.

The integer-spelled and Int64 boundary cases in the same initial run passed. These
failures confirmed the review findings independently of the already-green baseline.

## 2. Scope and changed files

The existing manager, runtime ownership, transport implementations, configuration
schema and acquisition utility architecture remain in place. Corrections touch:

| Files | Purpose |
| --- | --- |
| `src/industrial_simulator/protocols/opcua_values.py` (new) | Small OPC UA scalar validation/conversion helper without server dependency |
| `src/industrial_simulator/protocols/opcua/__init__.py` | Normalize creation/publication values, validate actual candidate initial values, publish bad-quality diagnostics and recovery |
| `src/industrial_simulator/measurement_values.py` (new) | Pure instrument transform and initial noise-envelope endpoints, with no RNG |
| `src/industrial_simulator/engine/instruments.py` | Reuse that transform while preserving sampling/draw order |
| `src/industrial_simulator/configuration/__init__.py` | Extract established initial Modbus encoding validation into a reusable function |
| `src/industrial_simulator/configuration/installation.py` | Validate instrument observations and OPC UA initial scalars; limit legacy projection to aliases |
| `src/industrial_simulator/web/static/app.js` | Capture/check command generation and connection epoch in generated handlers |
| `requirements.lock`, `requirements-dev.lock` | Add only the requested conditional dependency pin |
| `tests/integration/test_review_corrections.py` (new) | Real OPC UA/TCP serialization, activation gate, validation and runtime diagnostic regressions |
| `tests/unit/test_scalar_and_observation_contracts.py` (new) | Scalar limits, observation transforms, validation and deterministic sampling checks |
| `tests/browser/test_simulation_selection_browser.py` | Three additional actual browser regressions |
| `docs/opcua.md`, `docs/configuration-v2.md` | Scalar quality and initial observation representability contracts |
| `docs/dependencies.md`, `docs/development.md` | Conditional pin and supported versus tested Python versions |
| This report | Finding-by-finding results and verification evidence |

These are correction-iteration changes, not a list of all files inherited from the
previous dirty working tree. Existing simulations, deployment configuration,
independent acquisition utilities, original engine/behaviours and prior review
reports were not modified by this iteration.

## 3. IR-01 — OPC UA integer serialization and representability

**Status: implemented and verified on Python 3.12 with real OPC UA exchanges.**

### Root cause

The model accepts integral floats for integer measurements and intentionally retains
their original initial representation. An Int64-tagged local UA Variant can therefore
contain a Python float which fails during response serialization. Local node writes
alone did not establish wire representability. Mapped UA initial values also lacked
explicit Int64 range checks.

### Correction

`protocols/opcua_values.py:scalar_value()` is the shared boundary contract. It:

- Converts integral numeric values to Python `int` for Int64.
- Rejects fractional/non-finite values, booleans masquerading as numbers, and values
  outside `[-2**63, 2**63-1]`; it never truncates a fractional value.
- Preserves exact Boolean handling and converts finite numeric Double readings.

`configuration/installation.py:resolve()` checks mapped initial observation values
with this helper during static candidate preparation. `OpcuaInterface.__init__()`
also checks the constructed candidate's actual initial snapshot, before the manager
interrupts the previous runtime. That second check covers actual initialized state
rather than assuming node construction will detect a serialization defect.

`OpcuaInterface.start()` and `publish()` use the same conversion. The original model
and alias values are not rewritten. Node identifiers, namespaces, declared UA types,
units and source/server timestamp formulas remain unchanged.

A later invalid scalar is published as a serializable **Null BadOutOfRange**
DataValue, with its source/server timestamps. `status()['value_errors']` identifies
the affected device/measurement and explanation. Other nodes and interfaces keep
operating. A subsequent valid sample restores Good quality and clears the diagnostic.
This is per-reading quality, separate from a transport/publisher failure; an invalid
reading does not unnecessarily fail the whole adapter or installation.

### Regression evidence

`test_paused_initial_integer_read_and_subscription` tests integer `2900`, float
`2900.0`, minimum Int64 and maximum Int64. Each activates and immediately pauses at
simulation time zero, before its first scheduled update. An independent asyncua
client reads a correctly typed Python integer and receives a Good subscription
notification. The backend initial value retains its original Python type.

`test_invalid_ua_initial_rejected_before_interruption` tests fractional and both
out-of-range candidates. The old runtime object/generation and connected TCP client
remain intact and readable after rejection.

`test_later_ua_bad_scalar_is_diagnostic_and_recovers` injects fractional and positive/
negative overflow readings at the authoritative observation boundary. Real client
reads/subscriptions receive BadOutOfRange, a different UA node and TCP power meter
remain usable, and a later integral float recovers as a Good Int64. Fault injection
creates the exceptional input; successful/bad responses are actual UA exchanges.

Unit cases additionally cover NaN, infinity, Boolean/string misuse, exact bounds,
Double conversion and Boolean validation. No original numerical engine change was
needed.

### Candidate readiness coverage

`test_uncommitted_candidate_ua_never_serves_good_data` adds UA to a temporary hybrid
manifest, starts it first, then deliberately suspends the candidate while a later
TCP interface starts. The old identity is still active and lifecycle is switching.
An independent client connects to the accessible candidate UA endpoint: repeated
reads and an initial subscription notification report BadWaitingForInitialData.
Only after releasing activation and committing the candidate does the subscription
report Good. This directly closes the review's specified readiness coverage gap.

### Compatibility and remaining limits

The existing readiness gate and lifecycle manager are unchanged. Invalid initial
values are rejected earlier; valid integral floats now serialize. Bad-quality Null
readings require clients to check UA status, as documented. This correction does
not promise future trajectory representability or change anonymous/read-only access.

## 4. IR-02 — Obsolete browser event handlers

**Status: implemented and verified in actual headless Chrome.**

### Root cause

An old handler invoked `post()` after selection/reset. The helper assigned the
current generation to an obsolete command, so the server correctly accepted the
wrongly labelled request. Interface handlers could also dereference removed IDs.

### Correction

`currentAuthor()` and `validAuthor()` represent/check the request's generation and
connection epoch. `post()` accepts captured authorship and returns before submitting
when it no longer matches. It sends the captured generation, never a new generation
for an old command.

`buildPresentation()` and `buildDevicesAndInterfaces()` capture authorship when
creating equipment controls, interface toggles, lifecycle callbacks and the legacy
Modbus toggle. Interface/legacy-state lookup is guarded before dereferencing state.
A small initial stop callback preserves cleanup access when initial activation fails
without an active presentation. Host-wide selection still intentionally targets the
current runtime. Server-side generation validation and optional headers for legacy
HTTP clients were not changed.

Reconstruction, Chart.js disposal/history, SVG handling and WebSocket reconnect
architecture are retained; connection epoch checks supplement generation checks
when reconnecting to the same runtime generation.

### Regression evidence

Three new actual browser tests bring the browser suite from three to six cases:

- Retain the old equipment input, select the test bench, dispatch change and verify
  both WebSocket state and an independent `/api/state` response remain unchanged.
  A newly created control still works.
- Retain interface/equipment handlers across installations reusing `plc_tcp`, then
  retain a removed `power_tcp` handler across selection to UA. Retain controls,
  interface and lifecycle callbacks across reset. Obsolete callbacks submit **zero
  POST requests**, do not mutate authoritative state and do not throw on removed
  identities; new controls remain functional.
- Use Chrome DevTools to close the actual page WebSocket. After real reconnect,
  generation remains the same but connection epoch changes. Retained equipment and
  legacy-toggle handlers submit no request and leave backend state intact. New
  controls work after reconstruction.

The previous delayed definition/SVG response, generation, charts and expanded UI
assertions remain and pass. The fix prevents backend mutation rather than merely
hiding a stale visual update.

### Compatibility and remaining limits

This adds callback authorship checks within the existing plain JavaScript design.
It does not require generation headers from legacy external HTTP callers or alter
their intentional “current runtime on receipt” semantics. No frontend framework or
visual redesign was introduced.

## 5. IR-03 — Independent instrument mapping validation

**Status: implemented and verified, including a real independent TCP client.**

### Root cause

`validate_mappings()` used the equipment source's initial value for every device
measurement. Sampled instruments actually apply noise, bounds and scalar conversion,
so the validator could reject representable observations or overlook initial noise
that cannot fit. A final legacy compatibility projection could reintroduce the same
model-source validation for a single sampled-device listener.

### Correction

`measurement_values.py:instrument_value()` extracts the existing small observation
transform, in the same order: noise addition, lower/upper bounds, then the existing
Boolean/integer-round/float conversion. `InstrumentEngine._sample()` retains its
original random draw predicate/order and uses this transform. Model execution,
seeds, deadlines, hash derivation and sample metadata are unchanged.

`initial_values()` computes the monotone transform's endpoints for the configured
initial source plus/minus possible noise, without drawing any random numbers.
Aliases return their source unchanged, without clipping/noise/rounding.

`validate_mappings()` uses this observation contract and reuses the established
register structure checks. `configuration.validate_encoding()` extracts the existing
packing-based representability check, shared by legacy/v2 validation. Both noise
endpoints must fit: every allowed initial draw must be representable, rather than
validating a lucky seeded draw. Integer bounds are checked after the same rounding
used by runtime sampling.

The legacy model-name compatibility projection is now restricted to identity
aliases. An independently sampled device uses its explicit v2 mappings, avoiding
a second incorrect model-source validation. Supplied legacy and composed PLC alias
maps retain the same compatibility view.

### Regression evidence

`test_bounded_instrument_mapping_real_tcp` reproduces the review example exactly:
source power **9.2 kW**, noise zero, instrument maximum **1.0 kW**, uint16, scale
**0.0001**. Preparation succeeds, the backend observation is **1.0**, and a real
independent Modbus TCP client receives raw register **10000**.

Unit cases cover noise constrained by bounds, negative/overflow initial noise
ranges, upper noise overflow when the nominal value fits, scalar rounding after
clipping, unchanged aliases, invalid alias encoding, and the single sampled-device
listener compatibility edge. Repeated preparation does not consume global/model/
instrument random sequences; fixed-step comparisons retain identical samples and
RNG state. Existing legacy/composed exact chiller equivalence fixtures still pass.

`test_modbus_later_overflow_is_protocol_diagnostic` verifies a valid initial raw
9200 reading, a later out-of-range observation returning actual Modbus exception 4,
continued service on the other listener, and recovery to raw 9200. It uses actual
sampling/encoding and a real external client, with injected source values only to
reach the exceptional runtime range.

### Compatibility and remaining limits

No supplied operating values, noise amplitudes, seeds, maps or encodings were
changed. The original numerical engine/behaviours remain byte-for-byte unchanged.
The sampling refactoring is limited to extracting the existing observation formula.

Static validation describes the initial observation/noise contract, not the complete
future model trajectory. Later readings can still overflow an encoding and retain
the existing runtime diagnostics. Validation deliberately consumes no active RNG
and does not duplicate the equipment evaluator or introduce an expression language.

## 6. IR-04 — Conditional dependency pinning

**Status: pin corrected; Python 3.11 execution explicitly unverified.**

Installed asyncua 1.1.8 metadata was inspected and reports:

```text
wait-for2==0.3.2; python_version < '3.12'
```

Both `requirements.lock` and `requirements-dev.lock` now include:

```text
wait-for2==0.3.2; python_version < "3.12"
```

Marker evaluation confirms activation for 3.11 and exclusion for 3.12.
`.venv/bin/pip check` reports **No broken requirements found** on the actual Python
3.12 environment. The Docker dependency installation/build also succeeds with that
marker. Existing dependency versions, including PyModbus 3.11.4, asyncua 1.1.8 and
the Python 3.12.12 Docker base, were preserved.

`python3.11` is unavailable in this environment. No interpreter was installed and
no Python 3.11 execution claim is made. Dependency/development documentation now
states the distinction between advertised support and actual tested coverage.
The LGPL redistribution considerations remain unchanged and separate from this
correction iteration.

## 7. Integrated verification

| Verification | Actual result |
| --- | --- |
| Full pre-correction suite | **151 passed, 1 warning in 59.37 s** |
| Initial focused defect reproduction | **3 failed, 3 passed in 15.18 s**, expected confirmation before fixes |
| First corrected configuration/protocol/browser run | **28 passed in 28.86 s** |
| Expanded scalar/observation/protocol run | **41 passed in 29.46 s**; two further unit cases added afterward and included in final suite |
| Actual browser suite | **6 passed in 17.22 s** |
| Final full regression suite | **197 passed, 1 warning in 91.86 s** |
| `.venv/bin/python -m compileall -q src scripts tests` | Passed |
| `.venv/bin/pip check` | No broken requirements found |
| Conditional dependency metadata/markers | Verified; 3.11 active, 3.12 inactive |
| `git diff --check` | Passed |
| Protected original files and prior review hashes | Unchanged |
| Docker build | Passed, separately tagged `n3-corrections-review:20261208` |
| Isolated Docker TCP/UA/RTU/lifecycle smoke | Passed |

The final suite has **46 additional cases** relative to the 151-test baseline:
30 scalar/observation unit cases, 13 real correction integration cases and three
new browser cases. Existing tests/assertions were retained; no successful mocked
protocol responses substitute for transport evidence.

The warning remains the pre-existing Starlette/AnyIO alias deprecation. Pip also
reports its unwritable cache and disables that cache; dependency consistency still
passes.

### Protocol and browser verification

The full suite includes the original and expanded real Modbus TCP tests, concurrent
clients, known raw fixtures, read-only restrictions, multiple units/listeners,
connection cleanup and recovery. Real OPC UA browse/read/subscription/write-rejection
and monitor recovery cases remain, supplemented by the new scalar/activation tests.
Real RTU tests still use paired raw PTYs and actual serial framing for three
addresses, known words, write rejection and loss/recovery. All six browser cases
execute headless Chrome through CDP, including actual reconnect and backend-state
checks; browser results are not inferred from HTTP tests.

### Isolated Docker verification

The current Dockerfile built successfully without deployment changes. A uniquely
named auto-removing container used random host loopback publications and a separately
created raw PTY pair. Its device grant and host-inode bind mount follow the existing
serial overlay mechanism, with the matching host UID/GID and no privileged mode.

The smoke verified five available catalogue entries, default PLC TCP reads, selection
to the UA installation and a real UA read, selection to the hybrid, PLC unit 1 and
temperature unit 11 on one listener, power unit 2 on another, enablement and genuine
RTU reads of units 11/12/13, followed by pause/stop/start/reset. Host ports were
32779 (web), 32777 (PLC), 32778 (power) and 32776 (UA). These are temporary evidence,
not changed deployment defaults.

The container was stopped/auto-removed, verified absent afterward, and the PTY relay
and descriptors were closed. The separate built image remains local. The user's
running simulator and existing deployment were not accessed or interrupted.

### Protected behaviour and unavailable verification

Git diff and pre-correction hashes confirm no change to the original numerical
engine, original behaviours, legacy chiller YAML/SVG or generic test bench. Existing
review reports also retain their hashes. No essential protected-file exception was
needed. Existing fixed-step/control/reset equivalence and wire fixtures all pass.

Python 3.11 execution could not be performed because no interpreter is installed.
Physical RS485, other hardware/serial parameter combinations, other platforms and
cross-vendor protocol certification were not performed or claimed. Those hardware
limits are accepted scope exclusions. No requested equipment-free verification was
skipped on the available Python 3.12/Linux/Chrome/Docker environment.

## 8. Local reproduction and verification

From the existing Python 3.12 development environment:

```bash
.venv/bin/pytest -q
.venv/bin/pytest -q tests/unit/test_scalar_and_observation_contracts.py tests/integration/test_review_corrections.py
.venv/bin/pytest -q tests/browser
.venv/bin/python -m compileall -q src scripts tests
.venv/bin/pip check
git diff --check
docker build -t n3-corrections-review:local .
```

Tests use isolated configurations and ephemeral endpoints. To manually exercise
supplied installations, follow the existing README, interface maps and acquisition
utility guides. RTU remains disabled initially: start `scripts/virtual_serial.py`
separately before enabling it in the hybrid. Network-only Docker remains the normal
Compose workflow; use the documented serial overlay only for serial access. Avoid
running a second instance on occupied fixed application ports.

## 9. Overall assessment and deviations

All four requested findings have targeted implementation corrections. The three
functional defects now have focused regression assertions, including real protocol
serialization and actual browser authoritative-state protection. IR-04's conditional
pin is complete; its unavailable Python 3.11 execution coverage is explicitly retained
as a limitation rather than represented as verified.

The small compatibility projection restriction is directly necessary for IR-03:
otherwise single sampled-device listeners could still be incorrectly validated
against model values. The chosen static noise contract checks all permitted initial
draws rather than consuming seeded RNG during validation. Later UA bad-quality
readings remain per-node diagnostics, so unaffected interfaces continue. These are
implementation details consistent with the review recommendations, not new schema
or architectural stages.

No new unresolved material issue was identified while implementing/testing these
corrections. That is a developer verification result, not a substitute for the final
independent architecture/implementation review. The changes are **ready for final
independent review**, with no claim that final acceptance or independent review has
already occurred.

One manager, one active simulation, direct composition, explicit aliases, independent
sampling, genuine transports, legacy HTTP compatibility, anonymous read-only UA,
default-disabled/manual RTU setup and deferred IO-Link remain intact. No additional
protocol, model, orchestration, authentication, persistence or N3 Core work was added.
All changes remain uncommitted and available for review.
