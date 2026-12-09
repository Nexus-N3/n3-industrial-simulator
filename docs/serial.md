# Modbus RTU and virtual serial setup

The simulator uses genuine PyModbus 3.11.4 RTU framing over pyserial character-device
transport. Before integration, a real probe verified addresses 11, 12 and 13 on one
paired raw Linux PTY connection. The integration suite repeats communication,
read-only writes, known float32 words, unknown addressing, disable/re-enable and
serial-loss recovery. TCP is not substituted for serial.

## Create a serial pair

In a terminal from repository root:

```bash
source .venv/bin/activate
python scripts/virtual_serial.py
```

This opens two raw pseudo-terminals using standard Linux `pty`/`termios` and relays
bytes between their master descriptors. It creates `/tmp/n3-rtu-server` and
`/tmp/n3-rtu-client` symlinks, prints the actual endpoints, refuses existing links,
and removes its own links on Ctrl+C. It never interprets or fabricates Modbus frames.
Keep it running while using serial. A second terminal runs `industrial-simulator`.
Select `chiller-hybrid`, then enable `instruments_rtu` in the interface panel.
The interface is deliberately disabled in the supplied YAML so the hybrid TCP
installation can start without a pre-existing serial pair. Sampling continues
while an interface is disabled.

If socat is installed, an alternative is:

```bash
socat -d -d pty,raw,echo=0,link=/tmp/n3-rtu-server pty,raw,echo=0,link=/tmp/n3-rtu-client
```

Use either mechanism, not both with the same link names. The automated test path
uses the included raw-PTY helper and does not require socat or physical equipment.

## Read and monitor real RTU values

```bash
python scripts/read_modbus.py \
  --simulation simulations/installations/chiller-hybrid/simulation.yaml \
  --interface instruments_rtu --device supply_probe --serial /tmp/n3-rtu-client
python scripts/monitor_modbus.py \
  --simulation simulations/installations/chiller-hybrid/simulation.yaml \
  --interface instruments_rtu --device pressure_probe --serial /tmp/n3-rtu-client \
  --interval 1 --raw
```

The **server** uses the server half; the external **client** uses the client half.
Do not attempt to open the server's own serial endpoint as the client. A PTY pair
is one serial link: use one request-producing client at a time. The serial settings
must match (supplied: 9600 baud, 8 data bits, no parity, 1 stop bit). Measurement
addresses 0–1 are float32, high word first, scale 1, for each unit: 11 temperature
°C, 12 outlet pressure bar, 13 flow m³/h. All are externally read-only.

## Loss, cleanup and recovery

Stopping the pair removes the underlying PTY and makes the RTU interface fail.
The runtime reports degraded operation, closes the failed serial resource and
continues equipment sampling and the TCP interfaces. Start a replacement pair
with the same symlink names, then enable `instruments_rtu` again. The pinned
PyModbus transport keeps a transport object after serial loss; the adapter checks
its closed serial handle as well as listener loss. This pinned-library detail is
covered by the real disconnect/recovery test. There is no uncontrolled background
reconnect allocating resources after stop.

## Container access

Create the pair on the host. Map the actual server PTY into the container at the
configured path, and run as a UID permitted to open that host-owned device:

```bash
RTU_SERVER_DEVICE="$(readlink -f /tmp/n3-rtu-server)" \
SIMULATOR_UID="$(id -u)" SIMULATOR_GID="$(id -g)" \
docker compose -f compose.yaml -f compose.serial.yaml up --build
```

Do not run a second Compose instance on the same host ports. The client stays on
the host using `/tmp/n3-rtu-client`. The normal image user is unprivileged; overriding
the UID here grants no extra capabilities and avoids changing host device modes.
The optional `compose.serial.yaml` grants access to the exact character device and
bind-mounts its actual host inode at the configured path. For PTYs, recreating only
a device node in a different devpts namespace returns input/output errors; the
bind mount preserves its relationship to the host master. No privileged mode is
needed. Compose run does not accept Docker run's `--device` flag; use the overlay.
An individually mapped PTY does not follow a replacement device after host-pair
recreation: recreate that container mapping. For real serial hardware, use the
appropriate device path and user/group permissions, without blanket privileged
mode or world-writable devices.

These tests verify virtual serial data transport, addressing and RTU framing.
They do not validate physical RS485 wiring, termination, electrical behaviour,
transceiver direction/timing or industrial bus reliability. Other serial parameter
combinations are passed to the library but have not been hardware-certified.
