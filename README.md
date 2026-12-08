# Nexus N3 Industrial Simulator

A standalone, YAML-driven simulator for developing industrial data acquisition interfaces. It runs continuously in Python with a real, read-only PyModbus TCP server and a FastAPI browser observer/controller. It does not depend on or modify Nexus N3 Core.

The included water chiller uses representative operating values, not validated engineering measurements or thermodynamics. Intended for trusted development networks; do not expose these unauthenticated interfaces publicly.

## Run locally

Python 3.11+ (validated on Python 3.12):

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.lock
pip install --no-deps --no-build-isolation -e .
industrial-simulator
```

Open <http://127.0.0.1:8000>. Modbus TCP listens at `127.0.0.1:5020`, unit **1**. Chart.js is vendored; the browser needs no internet connection. Stop with Ctrl+C.

```bash
pytest -q
python scripts/read_modbus.py --host 127.0.0.1 --port 5020 --unit 1
```

## Run in Docker

```bash
docker compose up --build -d
docker compose logs -f
docker compose down
```

Compose publishes both ports on loopback and mounts `./simulations` read-only. Host ports can be changed with `WEB_PORT=8001 MODBUS_PORT=5021 docker compose up --build -d`.

## Documentation

- [Architecture](docs/architecture.md)
- [Simulation configuration](docs/configuration.md)
- [Creating equipment](docs/new-equipment.md)
- [Chiller behaviour](docs/chiller.md)
- [Complete Modbus register map](docs/modbus-register-map.md)
- [Local development](docs/development.md)
- [Docker deployment](docs/docker.md)
- [Independent client testing](docs/client-testing.md)
- [Implementation report and review limitations](docs/implementation-report.md)
- [Dependency licences](docs/dependencies.md)

The backend auto-starts the simulation. Pause freezes simulated time and all scheduled measurements; equipment controls remain available. Reset restores initial controls, measurements, elapsed time and random seed, and resumes execution. The Modbus interface can be disabled independently for connection recovery tests.
