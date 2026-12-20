# Human deployment and operation: Pi 5 and workstation

This guide is for a separate, human-led operation **after engineering acceptance**.
Its commands are instructions, not evidence they have been executed. Do not change
switch/VLAN/address settings as part of this guide. Established connectivity is a
prerequisite; retain the existing acquisition addresses:

| Role | Host | Address |
| --- | --- | --- |
| Simulation | `nexus-n3-master-02`, Raspberry Pi 5, Ubuntu Server | `10.42.20.50` |
| Acquisition/dashboard | `rs-app-server`, workstation | `10.42.20.250` |

## Prepare and transfer the accepted source

On the workstation, from the accepted repository root, create a source bundle
without its virtual environment or Git state. Review the accepted working tree;
this command includes uncommitted accepted source files too.

```bash
tar --exclude=.git --exclude=.venv --exclude=__pycache__ --exclude=.pytest_cache \
    --exclude=dist --exclude=build --exclude='*.egg-info' \
    -czf /tmp/n3-industrial-simulator-accepted.tar.gz .
scp /tmp/n3-industrial-simulator-accepted.tar.gz YOUR_PI_USER@10.42.20.50:~/
```

Use the actual Pi account in place of `YOUR_PI_USER`. On the Pi, through a
human-operated terminal/SSH session, extract to a fresh directory:

```bash
mkdir -p ~/n3-industrial-simulator-accepted
tar -xzf ~/n3-industrial-simulator-accepted.tar.gz -C ~/n3-industrial-simulator-accepted
cd ~/n3-industrial-simulator-accepted
```

## Install before isolation

While the Pi still has internet/package repository access, prepare Python 3.11+
(Python 3.12 is the locally verified development baseline). Ubuntu package names
below assume the distribution's supported Python 3; confirm `python3 --version`.

```bash
sudo apt update
sudo apt install python3 python3-venv python3-pip
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
python -m pip install --no-deps --no-build-isolation -e .
python -c 'from industrial_simulator.acquisition.remote import RemoteRuntime; print("Imports OK")'
```

The runtime lock includes the pinned setuptools build dependency. If preparing a
fresh environment, ensure it is installed before the editable-install command.
Keep the repository directory with its simulation YAML/assets; run commands from
its root. Do not transfer or reuse the x86 workstation virtual environment on ARM64.

Complete dependency installation/import checks before moving to the isolated
acquisition network. No internet access is needed for running the application or
vendored dashboard charts. For offline restoration, prepare a wheelhouse while
online on the Pi itself (same OS/Python/ARM64), and transfer/store it alongside the
source bundle:

```bash
python -m pip download --only-binary=:all: -r requirements.lock -d /tmp/n3-pi-wheelhouse
```

Only use that offline route if every locked requirement resolves to a suitable
wheel; otherwise finish online installation/build preparation before isolation.
On the matching offline Pi environment the corresponding dependency command is:

```bash
python -m pip install --no-index --find-links=/tmp/n3-pi-wheelhouse -r requirements.lock
```

The wheelhouse path is an example of a directory the human must preserve/transfer;
`/tmp` is not persistent across reboot. Native package/toolchain needs must be
resolved while online. Do not introduce unreviewed version upgrades as a workaround.

Prepare the workstation environment similarly using its Python interpreter and
accepted source; its own existing development environment may already suffice.

## Start the simulation host

On the Pi, from the accepted repository root:

```bash
source .venv/bin/activate
SIMULATION_PATH=simulations/installations/chiller-network/simulation.yaml \
INTERFACE_BIND_HOST=10.42.20.50 WEB_HOST=10.42.20.50 WEB_PORT=8000 \
industrial-simulator
```

`INTERFACE_BIND_HOST` binds the industrial listener to the acquisition address;
port 5020 comes from the YAML. `WEB_HOST` separately makes the existing host
controls available at `http://10.42.20.50:8000` on the trusted acquisition network.
Leave web binding at its default loopback if only a Pi-local browser or a separately
human-configured tunnel is wanted. These unauthenticated development interfaces
must not be exposed publicly. No port 502 root privileges, serial hardware, PLC
connection or RTU gateway is needed.

The engine continues without a browser. Keep the foreground terminal running.
Start/Pause/Stop/Reset and equipment controls on this host retain local semantics.
A service manager/reboot autostart is a later operational decision, not supplied
by this activity.

## Start the acquisition workstation

On `rs-app-server`, from the same accepted repository root:

```bash
source .venv/bin/activate
MEASUREMENT_SOURCE=remote-modbus \
SIMULATION_PATH=simulations/installations/chiller-network/simulation.yaml \
REMOTE_MODBUS_HOST=10.42.20.50 REMOTE_MODBUS_PORT=5020 \
REMOTE_POLL_INTERVAL=0.2 REMOTE_STALE_AFTER=5 \
WEB_HOST=127.0.0.1 WEB_PORT=8001 industrial-simulator
```

Do not carry simulation-host `INTERFACE_BIND_HOST` or `MODBUS_*` override variables
into this command's shell. Open <http://127.0.0.1:8001> on the workstation. It must
identify remote acquisition, the Pi endpoint and five devices. It starts no local
engine or industrial listener. Remote Start/Stop affects acquisition only; controls
and Reset/Pause are unavailable. Normal Ctrl+C shutdown of both processes releases
their resources; stop the receiver first.

## Verify the five instruments

In another workstation terminal with the environment activated:

```bash
python scripts/read_modbus.py --simulation simulations/installations/chiller-network/simulation.yaml --interface gateway_tcp --device supply_probe --host 10.42.20.50 --port 5020
python scripts/read_modbus.py --simulation simulations/installations/chiller-network/simulation.yaml --interface gateway_tcp --device return_probe --host 10.42.20.50 --port 5020
python scripts/read_modbus.py --simulation simulations/installations/chiller-network/simulation.yaml --interface gateway_tcp --device power_meter --host 10.42.20.50 --port 5020
python scripts/read_modbus.py --simulation simulations/installations/chiller-network/simulation.yaml --interface gateway_tcp --device pressure_probe --host 10.42.20.50 --port 5020
python scripts/read_modbus.py --simulation simulations/installations/chiller-network/simulation.yaml --interface gateway_tcp --device flow_probe --host 10.42.20.50 --port 5020
```

Check units 11/14/2/12/13, FC04 at address 0, float32 and °C/°C/kW/bar/m³/h.
There is no unit 1 device. Confirm both probe identities and distinct temperatures.
On the receiver check current status, successful acquisition counts, advancing
acquisition timestamps and response times. Its equipment values must match the
corresponding acquired instrument values; operating states/inlet pressure/setpoint
remain unavailable. Charts must advance without browser errors.

Change pump/setpoint/fault only through the Pi's existing dashboard and observe the
resulting measurements on the receiver. Do not expect remote operating states to
be inferred. Restore intended simulation controls afterwards. The default 1-second
poll is supported, but 0.2 seconds better observes nominal 5 Hz flow; it does not
promise every instrument sample or synchronized acquisition.

## Physical interruption and recovery (human validation)

After normal observation succeeds, record the endpoint, five device statuses,
last-success timestamps and baseline response durations. Disconnect only an agreed
acquisition Ethernet cable in the documented Pi–unmanaged-switch–GS308EPP port 5 /
VLAN 20 / port 8–workstation path. Do not change switch or host network settings.

Observe loss of readiness (`/health` 503), device errors and increasing acquisition
age, then unavailable/stale current values and chart gaps. Previously acquired
values may remain as labelled diagnostics. The dashboard should remain accessible
on workstation loopback. A 3-second request timeout and five-second freshness limit
mean detection is not instantaneous for every device. No manual restart should
be necessary.

Reconnect the cable. Verify automatic connection recovery, renewed successes and
timestamps for **all five** devices, current projected values and chart continuation
with a visible gap. Confirm no growing duplicate connections or overlapping polling.
Repeat with a human-operated Pi application stop/start if desired. Record actual
recovery times and any deviations; these physical results are prerequisites for
live acceptance and are not established by loopback tests.

See [reference operation and Analytics boundaries](../distributed-chiller.md) for
freshness details, lifecycle semantics, five-stream correspondence and limitations.
