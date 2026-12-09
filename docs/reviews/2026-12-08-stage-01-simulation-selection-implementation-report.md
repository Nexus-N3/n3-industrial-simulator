# Stage 1 — Simulation selection implementation report

Date: 2026-12-08  
Status: implemented locally; available for independent review; no commit or push  
Reference: [accepted architecture review](2026-12-08-multi-simulation-architecture-review.md)

## 1. Pre-implementation baseline and repository findings

The checkout was clean on branch `feature/multi-simulation-support` at commit `59621c8` (`Document multi-simulation architecture review`). The recent history inspected before implementation was:

| Commit | Subject |
| --- | --- |
| `59621c8` | Document multi-simulation architecture review |
| `21f4be0` | monitor modbus from terminal |
| `e528dfa` | Merge remote-tracking branch 'origin/main' |
| `680b70e` | Initial implementation of N3 Industrial Simulator |
| `4bab5d3` | Initial commit |

The review's utility discrepancy is resolved in this checkout: the reusable YAML-driven `scripts/read_modbus.py`, `scripts/monitor_modbus.py` and their tests are present, introduced by `21f4be0`. Both scripts were inspected and left unchanged. Their original tests continue to pass, and both utilities were executed against the container during verification. No reader or monitor implementation was recreated or overwritten.

The full pre-implementation command `.venv/bin/pytest -q` produced **85 passed, 1 warning in 2.53 seconds** on CPython 3.12/Linux. The warning was the existing Starlette/AnyIO `BlockingPortal` alias deprecation. This is the executed baseline for this stage; the review's historical 37-unit-test/46-total-test evidence was not substituted for it.

## 2. Implemented functionality

Stage 1 only is implemented:

- A catalogue discovers `simulation.yaml` entry files recursively under the configured root, returns identity/name/description/availability and useful per-entry errors, rejects every occurrence of a duplicate ID and sorts deterministically.
- Invalid entries do not hide valid choices. Browser selection uses a catalogue identity, never an arbitrary path. Selection re-discovers/revalidates before preparing a candidate. Manual refresh updates the catalogue without modifying the active runtime.
- Configuration and SVG paths remain contained. Definitions and SVG bytes are captured for the active runtime, so subsequent filesystem edits or catalogue refresh do not silently change its behaviour or appearance.
- The running web application selects between the existing chiller and generic test bench without restarting the process. Exactly one engine advances at a time; each active runtime has the existing single Modbus TCP interface.
- Start, pause, stop and reset have distinct execution/resource semantics. Equipment controls remain separate. An intentionally disabled interface stays disabled across stop/start/reset.
- Candidate startup is transactional at the application level: prepare first, freeze/close old resources, start candidate, then publish its identity. Startup failure triggers candidate cleanup and restoration of the previous engine state and interface intent. Cleanup uncertainty blocks further activation until an explicit stop/retry succeeds.
- Unexpected engine task failure/cancellation/termination is supervised. Last readings become diagnostic, protocol reads are gated and the interface closes. The host, catalogue and recovery controls remain available.
- The browser adds selection, refresh, lifecycle status and stop while retaining the existing design. It destroys obsolete charts, clears history on generation changes and rebuilds measurements, controls, schematic, trends and register map.
- Generations, snapshot-envelope sequences and asynchronous reconstruction tokens prevent obsolete state/definition/SVG responses from replacing the current view. Browser commands carry generation guards.

No configuration composition, model extraction, instrument sampling, extra industrial simulation, multiple Modbus unit/listener support or additional protocol was added.

## 3. Architecture and responsibilities

### Catalogue and prepared definition

[configuration/catalogue.py](../../src/industrial_simulator/configuration/catalogue.py) contains `SimulationCatalogue`, `PreparedSimulation` and `prepare()`.

The catalogue uses the existing strict v1 configuration loader; it does not introduce another YAML simulation schema. It isolates per-file validation errors, retains metadata where possible for invalid entries and detects duplicate IDs even when one duplicate is otherwise invalid. Lookup refreshes and revalidates the selected identity, including duplicates introduced after the last manual refresh.

`prepare()` enforces configuration/root and SVG/directory containment, captures the asset bytes and validates the captured SVG. The manager computes a fingerprint from the validated effective configuration (including existing Modbus environment overrides) and SVG bytes. Comments/formatting alone are not runtime configuration changes; changes to parsed execution data or the captured SVG change the fingerprint.

### Manager and active-runtime owner

[runtime.py](../../src/industrial_simulator/runtime.py) adds:

- `ActiveRuntime`: existing engine, existing Modbus wrapper, desired interface enable state, publication-readiness gate, runner task and cleanup tracking.
- `SimulationManager`: catalogue, one active runtime, lifecycle phase, generation/observer sequence, last error, ownership of resources and one manager-owned transition task protected by a lock.
- `LifecycleError`: a small error carrying the appropriate HTTP status, without importing FastAPI into the manager.

A request awaits the manager-owned task through `asyncio.shield`. Cancelling that waiter does not abandon the transition. Conflicting operations return 409 rather than being queued. The manager keeps resource references even after a failed cleanup and retries them during stop/shutdown. Cleanup uses cooperative cancellation and three-second resource waits; application shutdown first gives an outstanding transition up to ten seconds to complete before cancelling/joining it and cleaning retained resources.

The existing [engine](../../src/industrial_simulator/engine/__init__.py) and [behaviours](../../src/industrial_simulator/behaviours/__init__.py) are unchanged. Task creation, pausing and resource ownership moved above them; numerical calculations and deadlines did not change.

### Modbus lifecycle glue

[protocols/modbus/__init__.py](../../src/industrial_simulator/protocols/modbus/__init__.py) still uses `ModbusTcpServer`, `ModbusServerContext`, `ReadOnlyContext` and the existing binary encoder/read-only handlers. Three narrowly scoped changes support lifecycle safety:

1. An optional readable callback defaults to the old always-readable behaviour. Managed candidate/failed runtimes return server-busy (exception 06) while their publication gate is closed.
2. The wrapper retains the server reference during startup, including startup-cleanup failure, so the owner can retry shutdown rather than losing a potentially open socket.
3. Connection callbacks are scoped to a server-instance epoch, preventing late callbacks from an obsolete server from changing its replacement's client count.

The register tables, addresses, binary encodings, scaling, word ordering and external write rejection remain unchanged. No protocol framing or response encoder was implemented manually.

### Web host and presentation

[web/app.py](../../src/industrial_simulator/web/app.py) now delegates operations and state/config/asset lookup to the manager. Its route closures retain the manager, not a particular initial engine/config/interface. Legacy `app.state.engine`, `interface` and `task` inspection aliases are maintained for existing tests/tools; they are not used to resolve active state in routes.

[web/static/app.js](../../src/industrial_simulator/web/static/app.js) reconstructs the presentation per generation. It uses server-provided identity/state; it never generates measurement values. State envelope `sequence` is independent of the engine measurement revision and orders delayed HTTP/WebSocket snapshots within a generation. Rebuild tokens guard every asynchronous definition/asset fetch; a connection epoch also discards responses from a prior browser connection. WebSocket reconnection causes definition reconstruction.

The browser and catalogue remain plain JavaScript/FastAPI. Existing Chart.js assets and dependencies are reused; no dependencies were added or repinned.

## 4. Lifecycle and failure-handling decisions

| Operation | Implemented behaviour |
| --- | --- |
| Initial activation | The current chiller remains the default. A bad startup definition or failed activation reports failed health/status while leaving the web host/catalogue available. |
| Select another simulation | Revalidate and construct its candidate engine before freezing the old one. Close old clients/listener and cancel/join the old task. Start candidate resources, then publish identity/generation/readiness together without an intervening await. Begin from candidate initial values. |
| Select active unchanged simulation | Idempotent for a healthy running, paused or stopped runtime. Does not implicitly resume a stopped simulation. |
| Select changed active definition | Explicit reload: capture/revalidate content and switch to a fresh runtime. Catalogue refresh alone never reloads it. |
| Pause | Freeze simulated time/updates while retaining the runner schedule, interface connections and latest values. Equipment control changes remain available. |
| Stop | Freeze/cancel/join execution and close interface resources/clients. Retain configuration, state and desired interface settings. Also retry cleanup of retained uncertain resources. |
| Start | Resume a paused runtime or recreate stopped resources and resume retained values, respecting desired interface disable state. |
| Reset | Restore original controls/values/time/RNG, increment generation and resume. If stopped, bind successfully before resetting retained state. Never silently enable a disabled interface. |
| Candidate activation fails | Clean candidate first; restore the same old engine object with retained values/RNG/deadlines and its prior running/paused/stopped state. Recreate protocol server objects as needed. Downtime does not advance simulated time. Return 503 with the failure and restored runtime state. |
| Cleanup/restoration fails | Mark failed and readings diagnostic. Preserve error/previous identity/requested identity and resource ownership; do not activate conflicting resources. Stop retries cleanup; selection is blocked while resource ownership is uncertain. |
| Engine task ends unexpectedly | Immediately close publication readiness, mark failed and increment generation. A supervised cleanup closes its interface and clients. Selecting the same ID creates a fresh engine rather than returning an idempotent failed runtime. |
| Application shutdown | Join/cancel the owned transition, wait for supervision and attempt cleanup of every owned runtime. Report cleanup errors rather than claiming successful release. |

Old engine callbacks are checked against both runtime and task identity. Old server callbacks have an interface epoch. Control/reset/toggle/selection requests with an obsolete `If-Match` generation return 409. This prevents a command authored for the chiller from being applied to the selected test bench.

Successful health remains `{"status":"ok"}` / 200 for running, paused, intentionally stopped/empty hosts and intentionally disabled interfaces. Unexpected engine failure, failed initial activation/restoration or uncertain cleanup produces `{"status":"failed"}` / 503. Rejected selection and failed activation with successful rollback retain healthy restored execution and expose the selection error through the state view. Temporary intentional transitions are not treated as host crashes.

## 5. Changed files

| Files | Change |
| --- | --- |
| `src/industrial_simulator/configuration/catalogue.py` (new) | v1 discovery, duplicate/error handling, containment and immutable prepared assets |
| `src/industrial_simulator/runtime.py` (new) | Active resource ownership, selection/lifecycle transaction, supervision and error/generation state |
| `src/industrial_simulator/protocols/modbus/__init__.py` | Optional readiness gate, retained startup ownership and scoped connection callbacks |
| `src/industrial_simulator/web/app.py` | Manager-backed API/lifespan, catalogue/selection endpoints, stop, guards and health semantics |
| `src/industrial_simulator/web/static/app.js` | Generic generation-aware rebuild, selection/refresh/lifecycle controls, async response guards |
| `src/industrial_simulator/web/static/index.html`, `style.css` | Selector/refresh/stop/status presentation and restrained stale-state styling |
| `tests/unit/test_catalogue.py` (new) | Discovery, invalid/duplicate/numeric definitions, refresh and containment tests |
| `tests/integration/test_simulation_manager.py` (new) | Real TCP switching, lifecycle, rollback/cleanup, concurrency, generation, supervision and shutdown tests |
| `tests/integration/test_simulation_selection_api.py` (new) | Catalogue/API/WebSocket/asset/health/startup-recovery compatibility tests |
| `tests/browser/test_simulation_selection_browser.py` (new) | Actual headless Chrome presentation and delayed-response checks |
| `tests/integration/test_application.py` | Update the old failure-teardown expectation to supervision/recovery; retain health/cleanup assertions and strengthen live-host checks |
| `README.md`, `docs/architecture.md`, `docs/development.md`, `docs/docker.md`, `docs/new-equipment.md` | Discovery, lifecycle, API/generation, testing and deployment documentation |
| This report (new) | Baseline, decisions, evidence and review limits |

Unchanged: simulation YAML/SVG definitions, engine, behaviours, existing strict configuration schema/loader, both Modbus client scripts, dependency pins, Dockerfile, Compose file and Nexus N3 Core.

## 6. Compatibility assessment and departures from the review

The existing chiller remains available at its original path and ID, with its original controls, 1 Hz / 5 Hz / on-change timing and complete Modbus map. Original numerical/encoding tests and independent acquisition/monitoring tests pass. The original constructor forms `Engine(config)` and `ModbusInterface(engine)` remain valid. API state retains its existing measurements/controls/elapsed/revision/Modbus fields and adds lifecycle metadata.

Existing web/Modbus environment settings remain supported and apply when any entry is selected. `SIMULATION_ROOT` is new. Without an explicit root, an explicitly supplied startup path outside the default tree uses its parent as the catalogue root for single-file compatibility. With an explicit root, an outside startup path fails safely. Discoverable startup files must be named `simulation.yaml`.

The existing Compose mount/published ports/non-root runtime continue to work unchanged. Both existing definitions use the same container Modbus port, allowing repeated switching through the original host publication. A YAML port change still needs a corresponding Docker publication or application environment override; it does not change host forwarding automatically.

Two deliberate compatibility/design choices require review:

1. Generation guards remain optional for existing API clients. The browser always sends them. An unversioned legacy request targets the generation current on receipt and cannot detect that its author had an older runtime in mind. Clients needing that protection must send `If-Match` and refresh it after reconnect/selection/reset. Obsolete supplied generations and operations conflicting with a transition are rejected.
2. The previous application test expected the engine's exception to escape when exiting the lifespan. That expectation was intentionally replaced: Stage 1 supervises and exposes the error while keeping the host usable, and allows a successful selection to recover before normal shutdown. The original failed-health and closed-interface assertions remain, now checked while the host is live, with additional diagnostic-state/catalogue/recovery assertions. No numerical or wire-behaviour assertions were removed.

The review suggested an initial iteration that could include later composition/migration stages. The user's narrower instruction takes precedence: this implementation does **not** implement Stage 2 or Stage 3, version 2 documents, model extraction or any future protocol abstraction. Stages after discovery/selection/lifecycle remain separate work.

## 7. Tests executed and actual results

| Validation | Actual result |
| --- | --- |
| Full suite before changes: `.venv/bin/pytest -q` | **85 passed, 1 warning in 2.53 s** |
| Final full suite: `.venv/bin/pytest -q` | **119 passed, 1 warning in 12.55 s** |
| Actual Chrome presentation tests | Both new browser tests passed within the final full suite; no browser test was skipped |
| Python compilation: `.venv/bin/python -m compileall -q src tests` | Passed |
| `git diff --check` | Passed |
| Explicit diff check of protected engine/behaviour/configuration/definition/client/deployment/dependency files | No changes |
| `docker compose build` | Passed; final local image rebuilt after final error-feedback refinements |
| Compose run on host loopback web 18000 / Modbus 15020 | Healthy; selection and lifecycle smoke checks passed |
| Independent reader/monitor against that container | Passed for both configuration maps; monitor printed samples/raw values and exited successfully on Ctrl+C |

There are **34 new tests/cases**: eight catalogue cases, eighteen manager cases, six selection/API cases and two actual browser cases, in addition to the 85-test baseline with the one supervision expectation updated as explained above. The sole warning remains the pre-existing upstream Starlette/AnyIO deprecation.

The new transport tests use actual PyModbus TCP servers and independent clients. They verify six repeated shared-port switches, old-client disconnection, non-torn known raw words, pause with an open connection, resource release on stop and interface settings across start/reset. They exercise an actual occupied-port activation failure, restoration of running/paused/stopped state, injected post-start failure, cleanup timeout/failure and blocked restoration, failed restoration, explicit cleanup/recovery, stale generations, obsolete callbacks, conflicting operations, request-waiter cancellation, failure during an interface change and shutdown during selection. Fakes/monkeypatches are limited to injecting faults or delays around otherwise real resources; no fake successful server substitutes for interoperability checks.

Browser tests launch a separate local Uvicorn process and real headless Chrome using the existing WebSocket library for DevTools control. They check all twelve chiller cards/four charts and the schematic, rebuilding to four test-bench cards/two charts and the generic view, control/map replacement, destroyed chart instances, pump interlock/SVG class updates, reset/history destruction, stop/start and manual catalogue refresh. They also inject an obsolete-generation snapshot and deliberately hold real definition/SVG HTTP responses until a newer installation has rendered. These claims are based on executed JavaScript/DOM/chart checks, not TestClient alone.

The additional container smoke check selected both entries, ran the unchanged reader for each map, stopped and resumed execution, verified disabled-interface intent across start/reset, queried healthy stopped state and ran the unchanged monitor with Ctrl+C. Docker's forwarding socket could accept TCP while the container listener was stopped; protocol reads then failed/reset as expected. The smoke check was adjusted to test Modbus unavailability instead of treating TCP connect alone as proof of a listening simulator. The test container/network were removed. The final image was rebuilt after small error-message/browser-error-clearing refinements; those refinements are covered by the final automated suite.

All requested equipment-free Stage 1 test categories were executed in this environment. No claim is made about hardware tests, additional protocol integration, prolonged endurance testing or broad browser compatibility.

## 8. Known limitations and issues for independent review

- One active simulation and one existing v1 Modbus interface per runtime; one ASGI worker remains required.
- Catalogue validation is synchronous and intended for small trusted development directories. No filesystem watcher, automatic reload, persistence or graphical editor exists.
- Selecting unchanged active content is idempotent, including when stopped. Start is the explicit resume action. Selecting changed content explicitly reloads it; refresh alone does not.
- Runtime generation/sequence are process-local. External controllers should resynchronise after server reconnect/restart; legacy requests without generation guards retain the limitation described above.
- Switching intentionally disconnects industrial clients. No seamless network handover or cross-request sample consistency is promised. A candidate/uncertain listener is gated with exception 06 until publication is safe.
- The active ID can remain the previous loaded simulation while it is failed; `lifecycle`, `stale`, `error` and `resources_uncertain` distinguish diagnostic state from live execution. A successful candidate identity is never published before activation.
- Cleanup depends on cooperative asyncio/library behaviour. Timeouts or exceptions leave ownership marked uncertain and block activation. Stop retries cleanup; a process restart may still be necessary. Abrupt process termination is outside graceful cleanup guarantees.
- The browser tests require a Chrome/Chromium binary and permission to launch it and local sockets. They skip only when no supported binary exists; present-but-unlaunchable browsers fail. This environment ran both successfully.
- The container smoke was an additional execution check, not a new required Docker-in-Docker test dependency. Docker's host forwarding behaviour differs from direct listener closure; both protocol failures and the direct-client integration tests support the stop claims.
- Review the optional legacy API generation compatibility and revised failure-teardown assertion explicitly before acceptance. They are documented decisions, not hidden test suppressions.

## 9. Local verification instructions

From the repository root:

```bash
source .venv/bin/activate
industrial-simulator
```

Open <http://127.0.0.1:8000>. Confirm the chiller is initially running, then load **Generic Test Bench**. Check measurement/control/chart/map replacement and the generic equipment view. Select the chiller again and check its SVG. Exercise pause (connection retained), stop (interface closed), start (state resumed), reset (initial values/history restored), and disabling the interface before stop/start/reset (remains disabled).

Use a separate terminal for the existing external clients, with the configuration matching the selected server:

```bash
source .venv/bin/activate
python scripts/read_modbus.py --simulation simulations/chiller/simulation.yaml
python scripts/monitor_modbus.py --simulation simulations/chiller/simulation.yaml --interval 0.2 --raw
# After selecting the test bench, restart the utility with its map:
python scripts/read_modbus.py --simulation simulations/test-bench/simulation.yaml
```

Add a new trusted entry directory only if desired for manual inspection; this implementation itself adds no simulations. Refresh the catalogue, check availability/errors, and select by ID. The active runtime is unchanged until explicit selection. Use `SIMULATION_ROOT=/absolute/simulations` and `SIMULATION_PATH=/absolute/simulations/chiller/simulation.yaml` when testing a separate mounted tree.

To inspect and use generation guards:

```bash
curl -s http://127.0.0.1:8000/api/simulations
curl -s http://127.0.0.1:8000/api/state
# Replace N with the generation from state:
curl -s -X POST http://127.0.0.1:8000/api/simulations/select \
  -H 'Content-Type: application/json' -H 'If-Match: N' \
  -d '{"id":"test-bench"}'
```

Run automated verification:

```bash
pytest -q
pytest -q tests/browser
```

For deployment verification:

```bash
docker compose up --build -d
docker compose ps
docker compose logs -f simulator
docker compose down
```

Additional API, containment, health and deployment details are in [development](../development.md), [architecture](../architecture.md) and [Docker](../docker.md).

No changes were committed or pushed. Application code, tests and documentation remain in the working tree for independent review; the locally built image and existing virtual environment remain available.
