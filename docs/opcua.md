# OPC UA interface and external clients

Select `chiller-opcua`. The same equipment model and explicit PLC aliases used by
the Modbus installation are exposed by asyncua 1.1.8 on
`opc.tcp://127.0.0.1:4840/n3/` (unless configured/overridden).

The namespace URI is **`urn:nexus-n3:chiller`**. Resolve it to a namespace index on
each connection; do not assume index 2 across arbitrary servers. The device object
has string NodeId `device:plc`. Each variable has string NodeId `plc.<measurement>`.
A separate `<NodeId>.units` read-only `EngineeringUnits` property contains the
measurement's `EUInformation` display/description. UnitId 0 in the simulator's
`urn:nexus-n3:units` unit namespace is illustrative, not a UN/CEFACT unit-code claim.
See [complete maps](interface-maps.md) for all supplied variables and types.

Model booleans use UA Boolean, integers use Int64, and floats use Double. Modbus
float32 rounding is specific to its wire encoding; the underlying state is shared.
Variables and units properties are read-only to external clients. Only anonymous
identity tokens and NoSecurity are supported; remote administrator elevation is
disabled. This is a trusted-network acquisition interface, not a public endpoint.
No database, shelf file, historian or persistent server store is configured.

## Timing and quality

Backend sampling is independent of UA clients. A 50 ms default publisher copies
only new reading revisions (or a reset epoch) into UA variables. `SourceTimestamp`
is the runtime/reset UTC epoch plus that reading's **simulated sample time**;
simulated time excludes pause/stop downtime. `ServerTimestamp` is actual UTC
publication time. Unchanged/on-change aliases retain their source revision/time.
A scheduled constant instrument can have a new sample revision without a changed
value. Default UA value/status subscriptions need not notify on timestamp-only
changes; they do not guarantee every generated sample.

Quality starts `BadWaitingForInitialData` while activation is gated, then becomes
`Good` when the selected authoritative sample is published. Pause keeps the last
valid data Good, with unchanged source timestamps. During stop/failure the adapter
marks cached variables `BadOutOfService` before closing sessions/sockets where
possible; the runtime still shows diagnostic last values. A failed interface does
not stop sampling or other interfaces. Publication is asynchronous and may lag
backend state by its publisher interval; there is no cross-protocol atomicity claim.

## Single-read and continuous clients

```bash
python scripts/read_opcua.py
python scripts/monitor_opcua.py --interval 0.2
python scripts/monitor_opcua.py --interval 1 --poll
```

All support `--simulation`, `--interface`, `--device`, `--simulation-root`, and
`--endpoint`. Defaults select the supplied OPC UA installation. Multiple eligible
interfaces/devices require explicit IDs. For Docker remapping, for example:

```bash
python scripts/read_opcua.py --endpoint opc.tcp://127.0.0.1:14840/n3/
```

The reusable `read_opcua.read_measurements(client, definition)` accepts an existing
connected external client and returns actual protocol values, units, Variant type,
quality, namespace/NodeId and source/server/acquisition timestamps. It does not
read simulator state or call the web API. The monitor reuses it and subscribes to
data changes by default. `--interval` controls subscription publication period
requested from the server, or polling delay with `--poll`. Periodic acquisitions
also check connection health while values are unchanged. Errors are reported and
connections/subscriptions are recreated after failures. Ctrl+C cleans up and exits.
The single-read script has no polling loop.

### Scalar representability

The OPC UA boundary converts integral numeric readings to Python integers for
Int64 without changing the model/alias value. Fractional, non-finite and out-of-
Int64-range readings are never truncated into a Good integer. Mapped initial
values are checked before the old runtime is interrupted. Independently sampled
initial readings include their noise/clamp/round transformation contract.

A later unrepresentable reading publishes a Null `BadOutOfRange` DataValue with
source/server timestamps. Its explanation appears in the interface's
`value_errors` status. Other nodes/interfaces continue; a subsequent valid sample
restores Good quality and clears that reading's diagnostic. This is measurement
quality, separate from a transport/publisher failure that makes an interface
unavailable. The adapter uses the same scalar conversion for node creation and
publication.
