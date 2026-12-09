# Docker deployment

```bash
docker compose up --build -d
docker compose ps
docker compose logs -f simulator
docker compose down
```

The Python 3.12 image installs the locked runtime and runs as an unprivileged user. Compose exposes web 8000, PLC Modbus 5020, power-meter Modbus 5021 and OPC UA 4840 on host loopback only. `WEB_PORT` / `MODBUS_PORT` / `POWER_PORT` / `OPCUA_PORT` on the Compose command change host ports. Container ports match the supplied installation files. `INTERFACE_BIND_HOST=0.0.0.0` explicitly changes only network bind addresses for container forwarding; ports, units and namespace identities remain configured. The image health check queries the HTTP engine health endpoint.

Definitions are mounted read-only from `./simulations` to `/app/simulations`. Choose between discovered definitions in the web selector without restarting the container. `SIMULATION_PATH` selects the initial entry only. `SIMULATION_ROOT` defaults to `/app/simulations` in the image working directory; configure it explicitly if using another mounted root. Entry names are `simulation.yaml`, and each SVG must remain within its entry directory. Refresh the catalogue after editing or mounting entries; explicitly select changed content to reload it. There are no filesystem watchers. No browser, database, broker or volume for runtime state is needed. State and chart history are intentionally volatile.

If a separate development machine needs access, explicitly change the Compose host binding or local host environment variables to the intended private network interface, and configure your network firewall. These web controls and industrial interfaces have no authentication; never publish them on the public internet. Container `0.0.0.0` listeners are needed for Docker forwarding and do not by themselves change the Compose host bindings.

Ctrl+C / Compose stop triggers FastAPI lifespan cleanup: cancel the engine task, close the Modbus listener and client sessions. The default 10-second grace period is sufficient for normal shutdown. The simulation starts automatically on restart.

The existing chiller and test bench both use the same published Modbus port, so
selection needs no Compose port changes. A different configured port still needs
an explicit host publication (or `MODBUS_PORT` environment override inside the
container); changing a YAML port does not publish that port automatically. The
Compose `MODBUS_PORT` variable controls the host forwarding port only.

The HTTP health check remains healthy while intentionally paused or stopped and
when Modbus was deliberately disabled. Unexpected engine/activation failure with
no restored healthy runtime makes health fail, but the web selector remains
available for inspection/recovery. Failed activation with successful restoration
retains healthy status and an error in the state view. Docker/Compose does not by
itself repair interface failures merely because a health check failed.

The default startup manifest is the composed `chiller-modbus` entry. Select
`chiller-opcua` or `chiller-hybrid` through the same browser without changing the
container. Example alternate host publications:

```bash
WEB_PORT=18000 MODBUS_PORT=15020 POWER_PORT=15021 OPCUA_PORT=14840 docker compose up --build -d
python scripts/read_opcua.py --endpoint opc.tcp://127.0.0.1:14840/n3/
```

Do not set a global Modbus port/unit override when selecting multi-interface
installations: it is rejected as ambiguous. `MODBUS_HOST` is likewise the legacy
single-interface override. Container bind adjustment uses the separate explicit
`INTERFACE_BIND_HOST` setting and validates the resulting endpoint collisions.
The original legacy configuration can still be selected; the bind override also
makes that listener reachable through its published port.

Hybrid RTU is initially disabled. See [serial setup](serial.md) for a host PTY pair,
explicit `compose.serial.yaml` device mapping and non-root UID permissions. Device loss and resource
mapping are separate from network port forwarding; no TCP surrogate is used for RTU.
