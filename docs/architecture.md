# Architecture

The existing `SimulationManager` remains the only application-level lifecycle
manager. One installation is active at a time; it owns one equipment/instrument
engine and a dictionary of named protocol interfaces. There is one process and
one asyncio event loop, with no broker, database or service container.

`configuration` retains strict v1 models and adds safe duplicate-key YAML loading,
v2 document types and a static resolver. It loads direct equipment, device,
mapping and presentation references under a trusted root, validates types,
bindings, scoped addresses/NodeIds and endpoint collisions, then captures resolved
configuration and SVG bytes. Static helpers import no runtime/protocol server code,
so independent external acquisition utilities can use them.

`engine.Engine` remains the original numerical engine. `InstrumentEngine` layers
instrument sampling over its unchanged controls/behaviours/deadlines/RNG. Explicit
aliases reference model values without extra work/noise. Independently sampled
devices use their own clocks and deterministic random streams. A synchronous tick
advances model state, samples due instruments and publishes readable values, times
and revisions without awaits. UI snapshots copy those values; protocol reads do
not create new samples. Interface disable does not stop any sampling.

`ActiveRuntime` owns its engine task and concrete adapters. Adapters share only
`start`, `stop`, `status` and desired/readiness/error conventions. A small explicit
constructor branch chooses the three implemented protocols; there is no dynamic
plugin system. Adapters receive their own interface/device maps and authoritative
value/snapshot callbacks rather than inspecting unrelated engine configuration.
The legacy `ModbusInterface(engine)` constructor remains as a compatibility adapter.

- Modbus TCP and RTU share the existing register encoder/read-only context and
  PyModbus 3.11.4. One context per addressed device, one server per TCP listener or
  serial endpoint. Each request captures one value view and encodes synchronously.
- OPC UA uses asyncua 1.1.8 with an in-memory server, stable namespace URI/string
  NodeIds, read-only typed variables/units and publication of actual backend sample
  revisions. Its publisher can lag backend publication; no simultaneous atomic
  publication across protocols is claimed.
- Interfaces own their server/socket/serial resources and worker tasks. Listener,
  serial or publisher failure closes only that interface and reports degraded
  operation. Engine failure freezes diagnostic state and closes all interfaces.

Selection retains Stage 1's prepare-before-interruption, readiness gating,
serialised/shielded transition ownership and rollback. Every configured-enabled
interface must start; later startup failure unwinds earlier interfaces in reverse
order. Restoration reuses retained engine/RNG/deadline state and desired enable
flags. Cleanup exceptions retain ownership and block unsafe activation; stop
retries cleanup. Observers/HTTP request cancellation do not abandon the operation.
A disabled interface has valid static configuration but allocates no resources.

`web` retains FastAPI, WebSockets, plain JavaScript, the existing SVG schematic and
bounded Chart.js histories. It displays equipment and device readings separately,
including simulated sample ages and interface-specific maps/status/toggles.
Generation/rebuild tokens protect selection/reset; envelope sequences protect
out-of-order snapshots. The same catalogue includes three composed chiller
installations, the test bench and a clearly labelled v1 compatibility chiller.
The primary default is the composed TCP PLC chiller when available; the legacy
path remains selectable and works through `SIMULATION_PATH`.

Run exactly one ASGI worker. Seeds reproduce identical time-step/control sequences,
not OS scheduling. Source sample intervals, network acquisition frequency, UA
publication/subscription intervals and the browser's up-to-5-Hz refresh are distinct.
Modbus returns latest values; UA subscriptions normally notify changes, and neither
promises delivery of every generated sample. See [v2 configuration](configuration-v2.md),
[OPC UA timing/quality](opcua.md), [RTU](serial.md) and [complete maps](interface-maps.md).

## Alternative remote measurement source

`MEASUREMENT_SOURCE=remote-modbus` selects a concrete `RemoteRuntime` in the same
manager, fixed for the process lifetime. It owns no equipment engine or industrial
server. One synchronous client worker acquires all configured unit IDs sequentially
through real TCP using the packaged independent reader/decoder in `acquisition`.
The original scripts retain compatible entry points. The owned I/O future is
shielded and joined during Stop/shutdown, including supervisor cancellation;
request timeout is 3 seconds and remote cleanup deadline 5 seconds. A retained
next-device cursor prevents starvation across transport reconnects.

V2 installations may declare `remote_presentation`, a strict equipment-measurement
name to `{device, measurement}` dictionary, validated against actual TCP maps and
declared units/types. The remote snapshot projects only those acquired readings,
with inherited source/freshness metadata. Other equipment values are null. Local
snapshots continue using the equipment model. No expressions, fallback simulation,
remote control protocol, archive writer or Analytics dependency is introduced.

See [the canonical instrument reference](distributed-chiller.md) for mode settings,
readiness, diagnostics, sampling/polling differences and integration limitations.
