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

Environment overrides: `SIMULATION_PATH`, `WEB_HOST`, `WEB_PORT`, `MODBUS_HOST`, `MODBUS_PORT`, `MODBUS_UNIT_ID`. Local defaults bind to loopback. `SIMULATION_PATH` defaults to `simulations/chiller/simulation.yaml` relative to the working directory. Installed distributions include web assets; equipment definitions stay external. Use an absolute config path when launching elsewhere. Use one process/worker. Avoid auto-reload during connection stability tests.

The suite uses ephemeral loopback ports with independent PyModbus clients. No external equipment or Nexus service is required. A sandbox that denies network sockets must permit local TCP before integration tests can run. TestClient covers HTTP/WebSocket lifecycle; real TCP tests cover the protocol. `/health` is 200 while the engine task is alive (including paused state), and 503 after failure; Modbus may intentionally be disabled while the application remains healthy. `/api/state` includes interface status and active client count.

API: `GET /api/config`, `GET /api/state`, `GET /health`, `GET /api/visualisation`; `POST /api/controls` with a control-name/value object; `POST /api/simulation` with `{"action":"start|pause|reset"}`; `POST /api/modbus` with `{"enabled":false}`; latest snapshots through `/ws`. Interactive API docs are available at `/docs`.
