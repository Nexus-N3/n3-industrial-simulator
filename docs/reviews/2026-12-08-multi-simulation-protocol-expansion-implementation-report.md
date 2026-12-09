# Consolidated multi-simulation and protocol expansion implementation report

Date: 2026-12-08  
Status: implemented locally for integrated independent review; no commit, push or merge

References: [architecture review](2026-12-08-multi-simulation-architecture-review.md),
[assessed Stage 1 report](2026-12-08-stage-01-simulation-selection-implementation-report.md).

## 1. Starting repository state and executed baseline

Development continued on `feature/multi-simulation-support`, HEAD `59621c8`
(`Document multi-simulation architecture review`). The working tree already
contained the accepted, uncommitted Stage 1 implementation and report. Those
changes were retained and extended, not reset or replaced. Recent committed history
also included `21f4be0` (the reusable Modbus reader/monitor), `e528dfa`, `680b70e`
and `4bab5d3`.

The full baseline was actually executed before changes:

```text
.venv/bin/pytest -q
119 passed, 1 warning in 12.97s
```

Both Modbus utilities were present. Unlike Stage 1, this iteration explicitly
extends them for composition, device/interface selection and RTU. A temporary copy
of Stage 1 source/scripts was retained outside the repository for comparison.
The original numerical engine, behaviour implementation and legacy YAML/SVG
fixtures remain unchanged. The v1 loader now uses duplicate-key-rejecting safe YAML,
as required for the expanded configuration validation.

## 2. Implemented functionality and available installations

Stages 2, 3, 4, 5 and 7 are implemented in one iteration. Stage 6/IO-Link is absent.

| Catalogue identity | Installation | Interfaces |
| --- | --- | --- |
| `chiller-modbus` | Primary Chiller — PLC / Modbus TCP | `plc_tcp`, loopback port 5020, PLC unit 1 |
| `chiller-opcua` | Chiller — PLC / OPC UA | `plc_ua`, loopback port 4840, namespace `urn:nexus-n3:chiller` |
| `chiller-hybrid` | Chiller — PLC / Modbus TCP with independent sensors | PLC unit 1 and temperature unit 11 on 5020; power meter unit 2 on 5021; RTU units 11/12/13 on one serial interface |
| `test-bench` | Retained generic regression bench | Original v1 TCP map |
| `water-chiller-01` | Retained legacy compatibility chiller | Original v1 path/map/behaviour |

The three primary chiller configurations share one equipment model, one reusable
PLC definition, the existing schematic/presentation and protocol-specific maps.
Legacy entries are labelled v1 compatibility in the selector. The composed TCP
chiller is the default when present; `SIMULATION_PATH` and the original legacy
path still work. No duplicate selectable IDs or IO-Link placeholder entries exist.

The hybrid includes reusable temperature, pressure, flow and electrical power
instruments. RTU is intentionally **disabled initially** so selecting the hybrid
does not require a pre-existing serial pair. The instruments still sample while
their interface is disabled. After creating a pair, enable `instruments_rtu` using
the same independent interface controls. This default is explicit in the manifest,
UI and documentation; no successful serial interface is implied while disabled.

## 3. Architecture and component responsibilities

The existing `SimulationManager` remains the only application-level lifecycle
manager. Its active resource owner now holds a dictionary of named protocol
instances, while retaining the Stage 1 transition lock, shielded owned operation,
readiness gate, generation/sequence handling, restoration and engine supervision.
There is no second manager, plugin discovery, service container, broker or database.

| Component | Responsibility |
| --- | --- |
| `configuration/yaml_io.py` | Safe loading, duplicate/merge-key rejection and source-file errors |
| `configuration/installation.py` | Typed v2 documents, direct-reference resolution, binding/type/unit/map/endpoint validation and resolved installation |
| `configuration/catalogue.py` | Existing discovery/ID selection with v1/v2 preparation and captured assets |
| `configuration/clients.py` | Static, runtime-independent interface/device selection shared by external utilities |
| `engine/__init__.py`, `behaviours/__init__.py` | Unchanged equipment numerical execution and six behaviours |
| `engine/instruments.py` | Alias projection, independent sample deadlines/RNGs, values/sample times/revisions/ages |
| `runtime.py` | The existing manager extended to multiple adapters, startup unwinding, degraded operation, isolated interface recovery and complete cleanup |
| `protocols/base.py` | Small `start/stop/status` lifecycle conventions, desired/readiness/error state and owned worker supervision |
| `protocols/modbus/__init__.py` | Shared TCP/RTU register encoder/read-only context, addressed device maps and real PyModbus resources |
| `protocols/opcua/__init__.py` | Real in-memory asyncua server, stable nodes/units, read-only access and publication of authoritative reading revisions |
| `web` | Existing FastAPI/WebSocket/plain-JavaScript presentation, extended with generic devices/interfaces/maps |
| `scripts` | External single-read/monitoring utilities and Linux raw-PTY transport setup |

Protocol adapters receive their explicit interface/device mappings and authoritative
value/snapshot callbacks. The original `ModbusInterface(engine)` constructor remains
for v1 compatibility; expanded adapters do not reach into unrelated equipment
configuration to discover mappings.

### State, sampling and consistency

`InstrumentEngine` subclasses the existing engine rather than reimplementing its
numerical calculations. Model execution uses its original RNG, ordering, controls
and deadlines. Explicit identity aliases retain exactly the model value, sample
time and revision: no extra noise, rounding or sampling latency.

Sampled instruments initialize at simulated time zero and then use independent
positive intervals. Stable SHA-256 streams derived from a JSON tuple of
seed/device/measurement isolate them from the model and unrelated instruments.
Their optional uniform noise and bounds are applied once in backend sampling;
protocols and browsers never generate readings. Unit/type bindings are exact, with
no implicit conversion or expression language.

A synchronous backend tick advances equipment, samples due instruments and makes
values/times/revisions readable without awaits. State exposes model samples and
device readings (`value`, units/type, `sampled_at`, `revision`, simulated `age`).
On-change aliases change source revision only when their value changes. Scheduled
constant readings may represent a new sample without a changed value.

Each Modbus request captures one value view and encodes its complete response
synchronously. Separate requests and different protocols need not see the same
revision. OPC UA publication is asynchronous (50 ms default), and browser snapshots
are up to 5 Hz. Source measurement rate, protocol acquisition rate, UA subscription
publication period and browser refresh are distinct. Neither Modbus polling nor
default UA value/status subscriptions guarantees every generated sample.

## 4. Configuration schema and migration decisions

[Version 2 configuration guide](../configuration-v2.md) describes the exact fields.
The format consists of direct installation references to `equipment`, `device`,
`modbus_mapping`/`opcua_mapping` and `presentation` documents inside the trusted root.
References resolve relative to their containing file and through symlinks before
containment checks. Shared SVGs are allowed within that root; v1 retains its
original sibling-directory asset rule.

There is no recursive inheritance, arbitrary deep merge, YAML merge keys, executable
code or general dependency expression system. Models retain ordered signal
references. Device inputs bind directly to model signals. PLC exposure lists every
alias explicitly; adding a model signal does not automatically expose it. Missing
references, unsupported versions/types, duplicate keys/IDs, incompatible bindings,
register overlaps, duplicate unit/NodeIds and endpoint collisions fail preparation
before runtime interruption. Errors identify the file and relevant device/interface.

The legacy chiller file and SVG remain unchanged. Its ordered controls, initial
values, behaviours, rates, units, seed and interlocks were mechanically copied into
`simulations/models/chiller/model.yaml`; its map was extracted into a dedicated
mapping document. All composed chiller variants reference that model. Their
catalogue IDs are distinct from the retained v1 fixture.

Resolved definitions/SVGs are captured in memory until explicit re-selection.
The fingerprint includes effective configuration and asset content. Catalogue
refresh never mutates active state. Runtime objects are internal Python objects,
not a user-editable live configuration API.

### Compatibility proof

Automated fixed-step comparisons run the old engine and composed instrument engine
through 100 steps, control changes, pump/compressor enables, faults and restart,
then repeat after reset. Every step compares model values, controls, RNG state and
update deadlines exactly; PLC aliases are equal to those model values.

A real independent TCP client checks the complete initial 16-register input block,
7 °C setpoint holding words and both discrete inputs against independent raw
fixtures. Supply 12 °C remains `[0x4140, 0x0000]`, speed 2900 remains `[0x0B54]`,
setpoint 7 °C remains `[0x40E0, 0x0000]`. All original binary encodings, scaling,
word order and read-only handlers remain. Existing protocol/client tests continue
covering all configured integer/bool/float encoding cases and write variants.

## 5. Protocol implementations and supported capabilities

### Modbus TCP

PyModbus remains **3.11.4**. Each listener uses multiple unit-specific read-only
contexts with explicit device maps. Addresses can overlap between units/listeners.
The hybrid demonstrates both multiple units on one listener and a separate power
meter listener. Client reads are genuine request/response exchanges. Writes remain
rejected, and polling does not drive sample creation.

### OPC UA

**asyncua 1.1.8** supplies the actual server and independent client/subscription
library. Device objects use string NodeIds `device:<id>`; variables use configured
string identifiers and a stable namespace URI, resolved to a namespace index on
each connection. Floats are Double, integers Int64 and booleans Boolean. Read-only
`EngineeringUnits` properties expose the actual units in EUInformation.

Only anonymous identity tokens/NoSecurity are offered; remote administrator
elevation is disabled. External value and metadata writes are not enabled. There
is no credential database or unrelated authentication infrastructure. This is a
trusted-network acquisition interface, not a public hardened endpoint.

Source timestamps are reset/runtime UTC epoch plus simulated sample time; pause
and stop downtime do not advance that clock. Server timestamps record actual UTC
publication. Initial gated data is BadWaitingForInitialData, published samples are
Good, and stop/failure marks cached values BadOutOfService before closing sessions
where possible. Pausing keeps the last valid data Good with unchanged source time.
Units use a custom simulator namespace and illustrative UnitId 0, not a claim of
UN/CEFACT unit-code conformance. See [OPC UA semantics](../opcua.md).

### Modbus RTU feasibility and implementation

Before adapter implementation, the pinned library was probed using a real serial
server/client and two raw Linux PTYs connected by byte relay. Addresses **11, 12,
13** returned independently specified values over one virtual connection at
**9600 8N1**. Thus no PyModbus upgrade or TCP substitution was needed.

The production RTU adapter uses `ModbusSerialServer`, the same register contexts and
encoder as TCP, and pyserial **3.5**. It supports configured device path, baud rate,
data bits, parity, stop bits and addressed device maps. The supplied temperature,
pressure and flow profiles all use float32 at addresses 0–1 with units °C/bar/m³/h.

`scripts/virtual_serial.py` uses standard Linux `pty`/`termios` and byte forwarding;
it never parses or synthesizes Modbus packets. Real serial clients generate and
verify the actual RTU exchanges. The pinned transport retains a transport object
after serial loss, so the adapter additionally detects its closed `sync_serial`
handle. This version-specific integration detail is tested and should be revisited
if PyModbus changes. There is no uncontrolled serial auto-reconnect after stop.

Virtual verification is not physical RS485 verification: no claim is made about
wiring/termination, transceiver control/timing, electrical multipoint operation or
bus reliability. Other serial parameters are passed through to the library but
have not been certified on hardware.

## 6. Lifecycle, degraded operation and presentation

All configured-enabled interfaces must start before an installation becomes active.
If a later interface fails, the same active-runtime owner closes earlier resources
in reverse order, keeps uncertain ownership references and restores the previous
engine/state/interface intent only after candidate cleanup. Disabled interfaces
allocate no transport but still require valid static configuration.

An active interface failure records its error, gates publication and closes only
that interface. Sampling and unaffected interfaces continue. The manager reports
`degraded` and failed readiness; enabling retries that named interface. Engine
failure still closes all interfaces and retains diagnostic values/catalogue access.
Stop closes resources while retaining values/desired flags; start resumes; reset
restores initial model/instrument clocks/RNGs and does not silently enable disabled
interfaces. Intentionally stopped resources are healthy even if previous errors
remain available for diagnosis. Readiness may transiently be 503 while resources
are quiescing; HTTP/catalogue availability is separate from industrial readiness.

The existing SVG and bounded charts remain. New generic cards show explicit PLC
aliases versus independent instrument readings, sample ages/revisions, interface
endpoints/status/errors, independent toggles and protocol-specific maps. Generation
reconstruction destroys obsolete cards/maps/charts/SVG state. Sensor values are
shown in independent cards rather than duplicating the equipment SVG into new
instrument-specific drawings. There is no graphical editor or frontend framework.

## 7. Independent external utilities

- `read_modbus.py`: original single-read CLI and connection flags retained; v1/v2
  input, explicit `--interface`/`--device`, TCP/RTU transport, `--serial`, static-root
  selection, units/raw words and acquisition timestamps. Reusable functions still
  accept an existing client and group contiguous reads within protocol limits.
- `monitor_modbus.py`: reuses that acquisition/decoding and transport factory,
  retains persistent connections, interval/raw output, reconnection and Ctrl+C.
- `read_opcua.py`: reusable external acquisition and one-shot CLI returning actual
  values, units, types, quality, stable node metadata and source/server/acquisition
  timestamps from UA sessions.
- `monitor_opcua.py`: reuses the reader, subscribes by default, optionally polls,
  checks health during unchanged values, reconnects and cleans sessions/subscriptions
  on cancellation/Ctrl+C.

Ambiguous interface/device choices are errors; disabled interfaces are not filtered
away to guess a target. Static resolution is reusable because it has no runtime or
server dependency. Modbus decoding remains independent standard `struct` decoding;
no client obtains readings from internal state or the web API.

## 8. Open-source dependencies and licences

New direct dependencies: asyncua **1.1.8** (LGPLv3-or-later) and pyserial **3.5**
(BSD). Existing PyModbus **3.11.4** and other application pins remain. Both lock
files include resolved transitive pins and the image builds from the runtime lock.
The repository's original code already carries Apache-2.0; dependency licences
remain separate and their distribution notices/licence files are retained.

asyncua 1.1.8 was evaluated as a compatible stable release and tested on CPython
3.12. Its upstream dependencies include aiosqlite (MIT), aiofiles (Apache-2.0),
cryptography (Apache-2.0 OR BSD-3-Clause), pyOpenSSL (Apache-2.0), date/time helpers
and sortedcontainers. **No SQLite/history/shelf file or persistence is configured:**
server initialization uses the in-memory address space and no historian. Importing
a library's SQLite helper does not establish an application database requirement.
pyserial-asyncio is not needed; pinned PyModbus uses pyserial directly.

See [dependency/licence details](../dependencies.md) and the
[asyncua 1.1.8 release/licence metadata](https://pypi.org/project/asyncua/1.1.8/).
Redistribution and modifications of LGPL dependencies should receive particular
attention in the integrated review; no upstream library source was modified here.

## 9. Actual verification and results

| Verification | Executed result |
| --- | --- |
| Starting full suite | **119 passed, 1 warning in 12.97 s** |
| Final full suite: `.venv/bin/pytest -q` | **151 passed, 1 warning in 56.80 s** |
| Real browser cases included in that suite | **3 passed**, none skipped locally |
| Python compilation: `python -m compileall -q src scripts tests` | Passed |
| Installed dependency consistency: `pip check` | No broken requirements |
| `git diff --check` | Passed |
| Protected legacy engine/behaviour/YAML/SVG comparison | Unchanged |
| Docker image build with locked dependencies | Passed; final image rebuilt after stopped-state health correction |
| Network/container/PTY smoke verification | Passed, including actual host PTY mounted into an unprivileged container |

The sole warning is the pre-existing Starlette/AnyIO BlockingPortal alias
deprecation. No requested equipment-free verification was skipped in this local
Linux environment. Physical hardware verification and additional browser/platform
coverage were not performed and are not implied.

There are 32 added cases: 16 composition/migration/sampling/configuration cases,
6 client-selection/argument cases, 9 real expanded protocol/monitor cases and one
new integrated browser case. Existing Stage 1 catalogue/API/browser fixtures now
explicitly isolate the two legacy entries to preserve their original assertions;
the new catalogue/browser tests separately validate the expanded installation set.
The Chrome DevTools harness retains its awaited evaluation promise to avoid a
Chrome garbage-collection error; assertions were not suppressed or replaced by
HTTP-only evidence.

Protocol evidence includes real multi-unit/multi-listener TCP, full initial raw
PLC fixtures, write rejection, active client/session cleanup, stable UA namespace
browse/types/units/source timestamps, UA subscriptions and external write rejection
(including unsupported admin identity), multiple UA device objects, shared sampled
readings across TCP/UA and TCP/RTU, three addressed RTU sensors, known RTU raw words,
unknown addressing, actual serial loss/reopen and external UA monitor reconnection.
Fault injection supplements real resources for publication failure and startup
unwinding; no fake successful protocol response replaces interoperability tests.

The browser actually executes JavaScript and verifies selection, schematic/charts,
PLC/instrument card replacement, sample ages, interface maps/toggles and degraded
RTU-error presentation with unaffected TCP interfaces. Old generation and delayed
HTTP/SVG response checks continue passing.

The container smoke selected all three primary configurations on host loopback
ports **18000/15020/15021/14840**, ran both single readers, the UA subscription
monitor, TCP and RTU Modbus monitors, Ctrl+C and pause/stop/start/reset. RTU used an
actual host slave PTY and external client on its paired endpoint. A plain OCI PTY
device node initially failed with EIO due to devpts namespace isolation. The optional
Compose serial override now grants rw access to that exact device and bind-mounts
the host inode. That configuration passed without privileged mode or changed host
device permissions, using the matching unprivileged host UID/GID. The smoke
container auto-removed after stop; its unused network was removed separately.

## 10. Compatibility, limitations and deviations

- Existing unversioned files, numerical behaviour, random sequences, map units,
  encoding and read-only access remain supported. The composed default is a
  deliberate migration; the old path/ID remain visibly compatibility entries.
- Global Modbus host/port/unit overrides remain only for a single TCP listener and
  device. Multi-interface use rejects ambiguity. The new explicit
  `INTERFACE_BIND_HOST` changes bind addresses only for container deployment and
  revalidates effective endpoint collisions; local defaults remain loopback.
- Stage 1 generation guards remain optional for legacy HTTP callers; the browser
  always sends them. Generations are process-local and clients resynchronise after
  reconnect/restart. No second lifecycle manager was introduced.
- Runtime configuration is captured, not a persistent/live editor. Static resolution
  is synchronous for small trusted directories. Only model-to-device source
  bindings are supported, without expressions, conversions or arbitrary overrides.
- RTU is genuinely supported for the tested virtual topology. It is disabled by
  default in the hybrid until a real/virtual endpoint exists, and physical RS485
  assertions are intentionally excluded. Container PTY replacements require the
  file mapping/container to be recreated for the new inode.
- OPC UA is anonymous/NoSecurity and read-only, without historian, database or
  certification claims. Units use an explicit simulator namespace/illustrative
  UnitId. There is no secure/public deployment authentication project here.
- Library cleanup is cooperative. A failed cleanup remains explicit/owned and
  blocks unsafe activation; extreme library/OS failures may require process restart.
- This implementation retains model-only schematic/chart bindings and uses device
  cards for independent sensors. Additional SVG annotations were optional and were
  not needed to display the new readings clearly.
- No IO-Link configuration or implementation, MQTT, S7, EtherNet/IP, Nexus Core
  modification, process optimisation, PLC programming, historical persistence,
  dynamic sensor editor or simultaneous active installations was added.

## 11. Local execution and independent verification

Install/update the locked development environment:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.lock
pip install --no-deps --no-build-isolation -e .
industrial-simulator
```

Open <http://127.0.0.1:8000>. The composed TCP chiller starts by default. Verify
selection among the primary configurations, independent toggles and continued
sampling with browsers disconnected. For the TCP default:

```bash
python scripts/read_modbus.py --simulation simulations/installations/chiller-modbus/simulation.yaml
python scripts/monitor_modbus.py --simulation simulations/installations/chiller-modbus/simulation.yaml --interval 0.2 --raw
```

Select `chiller-opcua`, then run:

```bash
python scripts/read_opcua.py
python scripts/monitor_opcua.py --interval 0.2
```

For hybrid RTU, start `python scripts/virtual_serial.py` in another terminal,
select `chiller-hybrid` and enable `instruments_rtu`, then:

```bash
python scripts/read_modbus.py --simulation simulations/installations/chiller-hybrid/simulation.yaml --interface instruments_rtu --device supply_probe --serial /tmp/n3-rtu-client
```

For network-only Docker: `docker compose up --build -d`. For host PTY access use
`compose.serial.yaml` with the exact host device and matching UID/GID as described
in [serial setup](../serial.md). Additional host ports are controlled by
`POWER_PORT` and `OPCUA_PORT`, alongside existing `WEB_PORT`/`MODBUS_PORT`.

Run `pytest -q` for all automated cases; `pytest -q tests/browser` runs actual
Chrome/Chromium cases when available. Further details and complete supplied maps:
[configuration](../configuration-v2.md), [architecture](../architecture.md),
[interface maps](../interface-maps.md), [OPC UA](../opcua.md),
[RTU](../serial.md), [Docker](../docker.md), [client testing](../client-testing.md).

## 12. Particular attention for integrated independent review

Review the static-v2/legacy compatibility view, scoped mapping and effective-bind
validation; exact alias/model parity; per-reading sampling/RNG isolation; multi-
interface partial startup/restoration and independent failure cleanup; cached UA
quality/timestamp/read-only semantics; the pinned serial closed-handle detection;
and the container host-devpts mapping. Review retained LGPL notices/dependency
footprint and the intentional default-disabled serial interface. Verify health
readiness versus HTTP liveness, and legacy unguarded generation compatibility.

All changes remain in the working tree, including the inherited Stage 1 changes.
No commit, push or merge was performed. Local smoke services, PTY relays, browser
processes and the test container/network were stopped. The local virtual environment
and built image remain available for independent review.
