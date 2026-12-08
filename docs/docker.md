# Docker deployment

```bash
docker compose up --build -d
docker compose ps
docker compose logs -f simulator
docker compose down
```

The Python 3.12 image installs the locked runtime and runs as an unprivileged user. Compose exposes web 8000 and Modbus 5020 on host loopback only. `WEB_PORT` / `MODBUS_PORT` on the Compose command change host ports. Container ports remain fixed. The image health check queries the HTTP engine health endpoint.

Definitions are mounted read-only from `./simulations` to `/app/simulations`. To choose another equipment definition, edit Compose `SIMULATION_PATH`, retaining a readable path to its sibling SVG. Restart after configuration changes. No browser, database, broker or volume for runtime state is needed. State and chart history are intentionally volatile.

If a separate development machine needs access, explicitly change the Compose host binding or local host environment variables to the intended private network interface, and configure your network firewall. These web controls and industrial interfaces have no authentication; never publish them on the public internet. Container `0.0.0.0` listeners are needed for Docker forwarding and do not by themselves change the Compose host bindings.

Ctrl+C / Compose stop triggers FastAPI lifespan cleanup: cancel the engine task, close the Modbus listener and client sessions. The default 10-second grace period is sufficient for normal shutdown. The simulation starts automatically on restart.
