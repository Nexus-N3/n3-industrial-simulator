# Local development

Use Python 3.11 or newer; Python 3.12 is the tested runtime and container baseline. From repository root:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.lock
pip install --no-deps --no-build-isolation -e .
pytest -q
industrial-simulator
```

Direct dependencies are pinned in `pyproject.toml`; full resolved runtime and development environments are in `requirements.lock` and `requirements-dev.lock`. Lock files were resolved on CPython 3.12/Linux. Re-resolve and run the complete suite when changing dependencies, especially PyModbus context APIs. Chart.js 4.5.1 is vendored with its upstream licence.

Environment overrides: `INTERFACE_BIND_HOST`, `SIMULATION_ROOT`, `SIMULATION_PATH`, `WEB_HOST`, `WEB_PORT`, `MODBUS_HOST`, `MODBUS_PORT`, `MODBUS_UNIT_ID`. Local defaults bind to loopback. `SIMULATION_ROOT` defaults to `simulations` relative to the working directory. `SIMULATION_PATH` defaults to `installations/chiller-modbus/simulation.yaml` beneath that root when present, otherwise the legacy `chiller/simulation.yaml`. If an explicit startup path lies outside the default root and no root was configured, its parent becomes the root for backward-compatible single-file operation. An explicitly configured root always contains the startup file; paths outside it are rejected. Entry files must be named `simulation.yaml`. Installed distributions include web assets; equipment definitions stay external. Use an absolute config path when launching elsewhere. Use one process/worker. Avoid auto-reload during connection stability tests.

The suite uses ephemeral loopback ports with independent PyModbus clients. No external equipment or Nexus service is required. A sandbox that denies network sockets must permit local TCP before integration tests can run. TestClient covers HTTP/WebSocket lifecycle; real TCP tests cover the protocol. `/health` returns `{"status":"ok"}` / 200 for running, paused, intentionally stopped or empty hosts and intentionally disabled interfaces. An invalid initial selection, unexpected engine failure, failed restoration or uncertain cleanup returns `{"status":"failed"}` / 503 while the web host and catalogue remain available. A rejected selection or failed activation with successful rollback keeps the restored runtime healthy and reports the selection error through `/api/state`. Intentional transitions are not crashes. Modbus may be disabled while the application remains healthy. `/api/state` includes interface status and active client count.

API: `GET /api/config`, `GET /api/state`, `GET /health`, `GET /api/visualisation`; `POST /api/controls` with a control-name/value object; `POST /api/simulation` with `{"action":"start|pause|stop|reset"}`; `POST /api/modbus` with `{"enabled":false}`; latest snapshots through `/ws`. Interactive API docs are available at `/docs`.

## Selection, refresh and generation guards

- `GET /api/simulations`: cached catalogue entries (`id`, `name`, `description`,
  relative `path`, `available`, `error`) plus any catalogue-root error.
- `POST /api/simulations/refresh`: manually rescan without touching active state.
- `POST /api/simulations/select` with `{"id":"test-bench"}`: revalidate, select
  and start an entry. Invalid selections return 422; transition conflicts and
  obsolete generations return 409; activation/cleanup failures return 503.
- `GET /api/config?generation=N` and `GET /api/visualisation?generation=N`:
  require the current generation or return 409. Definitions include the active
  generation and a fingerprint of validated effective configuration/SVG content.
- All state-changing lifecycle/control/Modbus/selection requests support the
  `If-Match: N` header. The browser always sends it. Existing clients omitting it
  retain legacy behaviour: they target the generation current on receipt. Such
  clients must opt into the header to detect requests authored for an old runtime.

`/api/state` and `/ws` preserve `elapsed`, `running`, `revision`, `values`,
`controls` and `modbus` and add `active_id`, `name`, `generation`, `sequence`,
`lifecycle`, `busy`, `requested_id`, `error`, `resources_uncertain` and `stale`.
Modbus status additionally includes `desired_enabled` and `ready`. Stopped/failed
readings are explicitly diagnostic/last values. Paused values are valid frozen
readings; they remain externally readable. The publication sequence orders
observer envelopes and is not a measurement count. The generation is process-local,
not persistent across server restarts. WebSocket reconnect reconstructs presentation.

Each transition is an owned, shielded asyncio task, not a queued job. Conflicting
operations return 409. Browser/request disconnection does not cancel it. A switch
first validates/captures the candidate, then freezes/cancels the old runner and
closes the old listener/clients. It starts the candidate before publishing its
identity. On activation failure it closes the candidate, recreates the old
interface and resumes the retained engine (including RNG/deadlines) in its prior
running/paused/stopped state. Downtime does not advance simulated time. Failed
cleanup blocks selection: stop retries resource cleanup; a process restart may
be needed if the operating system/library cannot release a resource.

Stop retains values and desired interface settings; start resumes them. Reset
increments generation, restores initial state/seed, and resumes even from pause
or stop. It never silently re-enables an interface disabled through the API. A
failed engine is supervised and cleaned immediately; select its ID (or another
valid ID) to create a fresh runtime. A stopped healthy simulation can be resumed.
Selecting an unchanged healthy active definition is idempotent. Explicitly selecting
changed content reloads it; refresh alone has no effect on a running definition or
its captured SVG. SVG paths remain confined to the entry's own directory.

## Browser regression tests

`pytest -q tests/browser` starts a local Uvicorn process and real headless Chrome
or Chromium through its DevTools interface, using the existing `websockets`
dependency. It checks DOM/SVG/chart reconstruction, destroyed chart instances,
reset history, manual catalogue refresh and deliberately delayed real definition
and SVG responses. It skips only when no supported browser binary is found; a
browser that is present but cannot start produces a failure. The normal full
suite includes these tests. No browser validation is inferred from TestClient.

## Composed runtime and protocol tests

The same manager supports v1 and resolved v2 installations. `/api/state` now also
includes authoritative `devices`, `model_samples`, named `interfaces` and a
`degraded` flag. Each device reading has `value`, `unit`, `dtype`, `sampled_at`,
`revision` and simulated `age`. Each interface reports desired/actual state,
readiness, errors and protocol-specific connection details. `/health` is 503 for
unexpected degraded interface operation as well as engine/uncertain cleanup failure;
intentional disabled interfaces remain healthy. A stopped runtime is healthy once
resources have closed, even if an earlier interface error remains for diagnosis.
Health can transiently be 503 while resources are quiescing during a transition;
it reports readiness, not just HTTP process liveness. The catalogue/status APIs
remain available.

Use `POST /api/interfaces/ID {"enabled":false}` with `If-Match` to control one
interface. The old `/api/modbus` action remains valid for a single eligible TCP
interface and returns 409 when ambiguous. Generation guards and lifecycle semantics
are unchanged. A failure of one interface closes it while the engine and other
interfaces continue; re-enable retries its resources. Selection still requires all
configured-enabled interfaces to start and unwinds partial activation before rollback.

`pytest -q` includes deterministic v1/v2 parity, alias/sampling/RNG isolation,
static validation, actual multi-unit TCP, asyncua browse/read/subscription/write
rejection, real RTU over paired Linux PTYs, listener/serial-loss recovery, monitor
reconnection and browser device/interface/degraded-state reconstruction. No hardware,
socat, Nexus Core, external broker or persistent database is required. The PTY helper
is Linux-specific. Install the updated locked dependencies before running.

The lock files include asyncua's conditional `wait-for2==0.3.2` dependency for
Python <3.12. Python 3.12/Linux remains the executed baseline; Python 3.11 execution
was unavailable during the integrated corrections verification. The conditional
pin completes the declared dependency set without upgrading any existing package.

## Distributed chiller acquisition

The optional process-wide remote source and `chiller-network` installation are
specified in [distributed operation](distributed-chiller.md). Start/Stop in remote
mode own acquisition only; controls, Pause/Reset and interface toggles return 409.
Remote-incompatible catalogue entries are unavailable and selections are rejected
without replacing the active runtime. Existing generations/transition ownership
remain in force. `app.state.engine` is `None` in remote mode.

`/api/state` adds `source` and `read_only` for both modes. Remote snapshots include
`acquisition`, per-device attempts/successes/failures/times/response durations,
`skipped`, per-reading quality and diagnostic `last_value`, and equipment
`value_quality` with explicit source identity. Current missing/stale values are
null. Remote `/health` is readiness: stopped/connecting/degraded/disconnected are
503, acquisition with every device fresh is 200. Local health semantics remain.

Focused tests use existing pytest/Chrome infrastructure; see the reference guide
for commands and evidence capture. Run from repository root with installed project
and locked development dependencies. All new network verification uses loopback.
