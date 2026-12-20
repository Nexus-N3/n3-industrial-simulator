# Independent Modbus client verification

Start the simulator, then run a separate process:

```bash
source .venv/bin/activate
python scripts/read_modbus.py --host 127.0.0.1 --port 5020 --unit 1
```

The script uses the library client and standard `struct` decoding. It does not import server-side encoders or state. It loads all mapped measurements from the simulation YAML and groups contiguous FC04, FC03 and FC02 reads. The default chiller uses one input-register read at addresses 0–15, one holding-register read at addresses 0–1, and one discrete-input read at addresses 0–1. Units and raw values accompany each decoded value. Use `--simulation` to select another definition; connection arguments override its endpoint settings.

For continuous acquisition, run `python scripts/monitor_modbus.py --interval 1.0` or add `--raw` for raw values. The monitor reuses the reader functions, retains successful TCP connections, reports errors to stderr and reconnects after failures. UTC timestamps identify completed acquisitions. Ctrl+C closes the connection and exits.

For Nexus N3 Core or any other acquisition application, configure a Modbus TCP device with host `127.0.0.1` (or the explicitly bound private development address), TCP port `5020`, unit `1`, and the mappings in [the register map](modbus-register-map.md). Select IEEE754 float32, high word first and big-endian bytes. Use FC04 for measurement input registers, FC03 for setpoint, FC02 for states. Client applications running in other containers must use reachable container/network addresses rather than their own loopback.

Poll flow every 200 ms to observe its 5 Hz updates and other measurements every second for their 1 Hz updates. Polling faster returns repeated latest values; polling slower omits intermediate generated samples. Modbus does not stream every sample or retain history. Multiple clients can poll concurrently.

To compare exact initial representations, reset and immediately pause using the web API. Initial 12.0 °C supply is `[0x4140, 0x0000]`, 7.0 °C setpoint is `[0x40e0, 0x0000]`, and compressor speed is `[0x0B54]` (2900). Boolean inputs 0 and 1 are true. Engine reset is deterministic for the same sequence of steps; live timing and noise change later samples.

Disable Modbus with the web button or `POST /api/modbus {"enabled":false}`. Existing connections close while simulation continues. Re-enable, reconnect the client, and verify fresh readings. External writes must receive exception 01 and cannot change controls; use the web API for setpoint or equipment controls. Read requests crossing unmapped addresses receive exception 02.

## Composed and additional protocols

The Modbus reader/monitor accept `--interface`, `--device`, `--simulation-root` and
`--serial` in addition to the original connection flags. V2 configurations with
multiple eligible interfaces/devices require explicit IDs; disabled interfaces
are not silently filtered to guess the user's target. Unit overrides still use
the selected device's map. `--serial` chooses the client half of a serial pair;
`--host`/`--port` apply only to TCP. Single-read results include an acquisition UTC
timestamp, units, wire-order raw values and mapping metadata. Reader and monitor
share acquisition/decoding and the same transport factory.

The new OPC UA reader/monitor use static NodeId/namespace definitions but acquire
values, units, types, quality and timestamps from actual external UA sessions.
See [OPC UA utilities](opcua.md), [RTU utilities](serial.md) and
[complete supplied maps](interface-maps.md). Client-side Modbus decoding remains
independent standard `struct` decoding; no utility reads internal runtime state
or the web API as a substitute for an industrial connection.

## Endress+Hauser instrumentation topology

The selectable `endress-hauser-topology` installation exposes six independent Modbus TCP
endpoints on loopback ports 5030–5035, with 34 measurements and no active PLC.
See [topology, complete maps and acquisition instructions](endress-hauser.md).

## Five-instrument gateway and remote dashboard

`chiller-network` exposes units 11/14/2/12/13 on one port (5020). Select
`--interface gateway_tcp --device supply_probe` (or `return_probe`, `power_meter`,
`pressure_probe`, `flow_probe`) explicitly; no PLC is needed. All use FC04 address
0, two float32 registers, big word order and scale 1. See
[complete five-device commands and two-instance recovery checks](distributed-chiller.md).
The reusable reader implementation now lives in `industrial_simulator.acquisition.modbus`;
existing `scripts/read_modbus.py` imports/commands remain supported. An optional
`stopped` predicate permits owners to stop between grouped requests; omitted by
existing clients, it leaves their behavior unchanged. Nonfinite numeric responses
are rejected as acquisition errors rather than becoming invalid JSON measurements.
