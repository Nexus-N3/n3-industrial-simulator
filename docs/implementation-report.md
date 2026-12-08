# Initial implementation report

The standalone initial implementation is available in this repository for independent review. Nothing was published, and Nexus N3 Core and external systems were not modified. Local smoke-test servers, Chrome and the test container were stopped. The local virtual environment and built Docker image remain available.

## Architecture and responsibilities

- **Configuration:** strict Pydantic models and safe YAML loading, ordered dependency validation, typed/bounded controls, update interval checks, register range/overlap/encoding checks, and SVG path/element validation.
- **Behaviours:** constant, uniform random variation, configurable uniform noise, sinusoidal periodic variation, exponential target transitions, first-match state rules and gated counters.
- **Engine and state:** equipment-independent asyncio runner, per-measurement deadlines, seeded RNG, atomic replacement of measurement snapshots, control validation, pause/resume/reset and simulated elapsed time.
- **Modbus adapter:** a real PyModbus TCP server with independent lifecycle, configured endpoint and device ID, read-only input/holding/discrete tables, explicit binary encoding/scaling/word order, concurrent connections and exception responses.
- **Web:** FastAPI HTTP control/status endpoints, health, latest-state WebSockets and a plain HTML/CSS/JavaScript observer. Equipment visual bindings are configuration-driven. Chart.js is vendored and chart arrays are bounded.

See [architecture](architecture.md) for concurrency and timing guarantees. All chiller relationships live in YAML; a second generic test bench proves equipment can be added without editing the engine.

## Functionality delivered

The default chiller provides all 12 requested measurements, separate 1 Hz / 5 Hz / on-change timing, operator start/stop, pump/compressor enables, bounded temperature setpoint, fault injection and reset. Pump interlocks, compressor states, temperatures, pressures, flow, power and operating hours respond to those controls. SVG shows chiller, compressor, circulation pump, supply/return, heat load and sensor locations, with restrained active/fault indicators and reduced-motion support.

Modbus reads expose latest authoritative state, with no sample streaming claim. Multi-word reads use one revision. Writes through FC05, FC06, FC15, FC16, FC22 and FC23 are rejected without changing state. The browser can disable/re-enable the listener to test recovery; simulation continues independently.

Docker and Compose include an unprivileged user, loopback host bindings, mounted definitions, startup logging, health checks and graceful shutdown. Configuration/behaviour/client/development/deployment guides and the complete chiller register map are included.

## Dependencies and licences

Runtime direct dependencies: PyModbus 3.11.4 (BSD-3-Clause), FastAPI 0.121.3 (MIT), Pydantic 2.12.4 (MIT), PyYAML 6.0.3 (MIT), Uvicorn 0.38.0 (BSD-3-Clause), websockets 15.0.1 (BSD-3-Clause), Chart.js 4.5.1 (MIT). Tests use Pytest 8.4.2 (MIT), pytest-asyncio 1.3.0 (Apache-2.0) and HTTPX 0.28.1 (BSD-3-Clause). Python uses the PSF licence. See [dependency details](dependencies.md) and the resolved runtime/development lock files. No licence was selected for the owner's original project code.

## Validation performed

On CPython 3.12/Linux, the final command `.venv/bin/pytest -q` passed **46 tests**, with one upstream Starlette/AnyIO deprecation warning about the `BlockingPortal` import alias.

Coverage includes invalid configuration and SVG bindings, all behaviour types, independent update deadlines, seeded replay/reset, controls and interlocks, pause, atomic control validation, register mapping, bool/int16/uint16/uint32/float32, scaling, both word orders and independently specified raw fixtures. Integration tests connect real PyModbus clients to loopback TCP listeners, exercise four concurrent clients, changing multi-word values, unit ID 7, connection loss/re-enable, rejection of all supported write function variants, unmapped-address exceptions, busy-port startup failure, HTTP/WebSocket lifecycle, health after engine failure and shutdown cleanup.

A separate headless Chrome smoke test against the running application verified live WebSocket progress, 12 measurement cards, four Chart.js instances, SVG active classes, pump/compressor interlocks, injected fault indication and reset. A captured screenshot was visually inspected. This was an additional smoke test, not a required test-suite dependency.

A separate process running `scripts/read_modbus.py` decoded the locally running application's supply temperature, setpoint and state bits. The Docker image built successfully. Compose ran it on loopback test ports 18000/15020 with the read-only simulation mount; the container reported healthy, `/health` returned `{"status":"ok"}`, and the independent client decoded live Modbus values. The test container/network were removed. The final image was rebuilt after the shutdown cleanup fix. Compose configuration and Python compilation were also checked.

## Known limitations and scope decisions

- This is representative numerical behaviour, not validated thermodynamics. Return temperature has its own illustrative trajectory rather than a heat-balance calculation.
- One simulation per process; exactly one ASGI worker. No persistence, authentication, TLS termination, distributed state or historical sample service.
- Scheduling is best effort. Delayed ticks publish one latest sample and skip missed deadlines. Seeds reproduce identical time-step/control sequences, not wall-clock scheduling across separate live runs.
- Counter gating uses the condition at the scheduled sample, so sub-interval state changes have sample-resolution accuracy.
- Register integer conversion rounds to nearest (ties to even). Encoding overflows return a device-failure exception. Float32 operating hours eventually lose fine precision at large hour counts.
- All words use big-endian bytes; configurable word order supports high/low word ordering, without per-word byte swapping. Boolean mappings use discrete inputs in the supplied chiller.
- Browser charts are up to 5 Hz observer snapshots, bounded at 300 points per chart, and can repeat slower measurement values. They are not a record of every generated sample. Backend retains latest values only.
- SVG definitions are trusted local assets. Configuration changes require restart. Python 3.12 was tested; other supported Python versions were not separately exercised.
- The complete committed unit/integration suite is automated; browser and Docker checks were additional execution checks. No prolonged endurance/load testing or hardware interoperability certification was performed.

There are no intentional functional departures from the requested initial scope. The small second equipment definition and vendored Chart.js are additions that demonstrate extensibility and offline operation. OPC UA, Modbus RTU, writes from industrial clients, database, broker, process optimisation, graphical editor and Nexus Core changes remain outside scope as requested.

## Execute and verify independently

From repository root, using the existing environment:

```bash
source .venv/bin/activate
industrial-simulator
```

Open <http://127.0.0.1:8000>; use another terminal:

```bash
source .venv/bin/activate
python scripts/read_modbus.py --host 127.0.0.1 --port 5020 --unit 1
pytest -q
```

For a fresh setup, follow the [README](../README.md). For containers run `docker compose up --build -d`, verify `docker compose ps` and the same client, then `docker compose down`. Review [the map](modbus-register-map.md) to connect any independent acquisition application.
