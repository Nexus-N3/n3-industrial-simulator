# Endress+Hauser topology — independent technical and functional review

Review date: **2026-12-11**  
Disposition: **Accepted with documented non-blocking limitations.**  
Blocking findings: **None.** One confirmed **Low** presentation defect is recorded.

## 1. Executive summary

The configuration-led implementation meets the functional acquisition requirements.
Independent execution confirmed six Modbus TCP listeners, 21 logical instruments,
34 accessible measurements, all configured unit IDs, independent sampling and
endpoint lifecycle, reset/pause/stop/start, actual browser operation and existing
simulation compatibility. The complete suite passed **200 tests, one existing
warning, no failures or skips** in **141.78 seconds**.

No application, engine, protocol, lifecycle, client utility, dependency, Docker or
default-simulation changes were introduced. All 34 operating-guide mapping rows
match configuration. The new reusable definitions and maps use the existing v2
architecture appropriately. No unnecessary framework or process modelling was found.

**EH-IR-01 (Low):** SVG endpoint addresses are fixed default strings; after valid
host/port reconfiguration, they disagree with the actual listener and interface
card. This is a presentation defect with a small configuration-only correction.
It does not block acquisition or default local use. Original-image fidelity remains
unverified because that image is unavailable. The environment also lacks the pinned
build-only setuptools package; runtime/test packages match their active lock pins.

Only this report and its [review evidence directory](2026-12-11-endress-hauser-topology-review-evidence/)
were added. Existing implementation files were not corrected or otherwise edited.
No commit, push or merge was performed.

## 2. Reviewed repository state

- Branch: `feature/endress-hauser-topology`.
- HEAD: `106f998be596d3af8121fd080b287539a1e5768b`.
- Starting implementation: **5 modified tracked files and 14 untracked files**.
- Modified tracked files: `README.md`, `docs/client-testing.md`,
  `docs/interface-maps.md`, `tests/browser/test_simulation_selection_browser.py`,
  `tests/unit/test_composition.py`.
- Untracked implementation files: the operating guide, implementation report,
  implementation validation transcript; four installation files; three reusable
  device definitions; three reusable mapping files; and the integration test file.

The review inspected the untracked files themselves, not only the tracked diff.
A SHA-256 snapshot captured all **110 original tracked/non-ignored untracked files**;
final comparison found no changes to any original file. The preservation manifest
is included with the evidence. Ordinary ignored test/cache artifacts are not
implementation edits. The existing user-operated simulator, if any, was not used
or interrupted; supplementary live checks ran against disposable configuration
copies and newly allocated loopback ports.

## 3. Scope and methodology

Reviewed the original task's textual specification, implementation report and
validation transcript, operating guide, architecture/configuration documentation,
previous protocol-expansion final independent review, complete configuration,
reused sampler/encoder/client paths, and new/modified tests.

Executed independently for this review:

```bash
git branch --show-current
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all
git diff
.venv/bin/python --version
.venv/bin/pytest -q
.venv/bin/python -m pip check
PYTHONPYCACHEPREFIX=/tmp/eh-review-pycache .venv/bin/python -m compileall -q src scripts tests
git diff --check
.venv/bin/python /tmp/eh_review_static.py
.venv/bin/python /tmp/eh_review_live.py
```

The two supplementary probes are retained as
[static-probe.py](2026-12-11-endress-hauser-topology-review-evidence/static-probe.py)
and [live-probe.py](2026-12-11-endress-hauser-topology-review-evidence/live-probe.py).
They can be run from the repository root with `.venv/bin/python` and the retained
path. They are review evidence, not changes to the repository test suite. The live
probe copies the simulation tree to a temporary directory, remaps network ports,
starts a separate simulator process, executes external clients and actual Chrome,
and cleans up its own processes. No dependencies were installed or changed.
Socket/browser execution used approved execution outside the restricted sandbox.

The first supplementary browser run had an inadequate asynchronous reset wait:
its check accepted the already-running state before the reset generation changed,
so a subsequent selection raced reset. Correcting only the temporary probe to wait
for the new generation produced the successful retained run. This was not treated
as an implementation defect or a passing first attempt. The independent full
repository suite passed without changes.

## 4. Architectural compliance

`git diff --exit-code HEAD --` over `src`, `scripts`, both lock files,
`pyproject.toml`, `Dockerfile`, both Compose files and existing simulation/model
paths returned **0**, with no diff. The complete untracked inventory contains no
additional application/protocol/client implementation. Thus the report's claims of
no changes to these areas are confirmed. The startup default remains
`chiller-modbus` through the unchanged web factory.

The installation composes a local `model.yaml`, local presentation, reusable typed
instruments and separate reusable Modbus maps. References resolve under the
simulation root; there is no reference to another installation. Generic
flow-total, thermal-energy and pulse definitions contain only input/sample
contracts. They do not embed addresses, gateway identities or model-source names.
Their mappings can be reused with compatible device definitions.

Repeated HART/RSG45 source definitions express separate independent readings;
reusing a single source would change that intent. Their common waveform parameters
are acceptable representative configuration, not shared mutable state. No material
coupling or unnecessary architectural duplication was established.

## 5. Original reference diagram comparison

**The original image is unavailable.** No image was attached to the review request
or retained earlier in the conversation, and a repository asset search found no
PNG/JPEG/PDF/WebP reference image. Image fidelity was **not verified**. This report
compares the implemented SVG and configuration with the explicit textual inventory
and topology requirements only.

All six named devices are present: RH33 Heat Calculator, HART-TCP, Pulse-TCP,
RTU-TCP, HART-Modbus TCP Gateway c/w MUX, and RSG45 Flow Computer & Gateway.
RH33 heat instrumentation, both five-instrument HART/flow groups, pulse source,
three generic RTU instruments and three generic HART MUX instruments are grouped
beside their associated acquisition device. No manufacturer/model was invented
for unidentified instruments.

Separate device links terminate at the industrial Ethernet switch, followed by
edge and data out. BMS/PLC/SCADA with Allen-Bradley CompactLogix L2 is a separate
switch branch. HART, Modbus RTU, Pulses, Heat measurement, Modbus TCP and JSON labels
are present in the appropriate connection groups. Manufacturer names are plain
text, without logos. The diagram is a switched network, not a common field bus.
No material discrepancy against the textual topology was identified.

## 6. Configuration and instrument review

| Interface | Default host/port | Logical units | Measurements |
|---|---|---|---:|
| `rh33_tcp` | 127.0.0.1:5030 | 1–4 | 5 |
| `hart_tcp` | 127.0.0.1:5031 | 1–5 | 10 |
| `pulse_tcp` | 127.0.0.1:5032 | 1 | 3 |
| `rtu_tcp` | 127.0.0.1:5033 | 11–13 | 3 |
| `hart_mux_tcp` | 127.0.0.1:5034 | 21–23 | 3 |
| `rsg45_tcp` | 127.0.0.1:5035 | 1–5 | 10 |

Catalogue resolution succeeded for all six supplied simulations. The installation
has the requested ID/name, **21 devices, 34 distinct bound model sources and 34
mapped device measurements**. Each source is used by exactly one device
measurement. All devices use scheduled sampling rather than PLC identity aliases.
Bindings have matching input/source/output data types and engineering units.

All maps are read-only input registers (FC04), scale 1.0, high word first and
big-endian bytes. Pulse count is uint32; the other 33 values are float32. Each value
occupies two registers. Addresses 0/2/4 are valid and non-overlapping within each
unit; reuse across separate units/listeners is correct. All unit IDs are unique
within their endpoint. HART-side logical unit IDs are intentionally illustrative.

The temperatures, flow, power, energy and consumption values are reasonable
representative development inputs. Generic RTU/MUX measurement types are identified
as generic. Gas/steam volume units are explicitly illustrative; reference-condition
compensation is outside the agreed scope. No serial transport or hardware is needed.

The switch, BMS/PLC/SCADA, CompactLogix L2, edge and data-out names have no device,
source, register-map or interface entries. Only the six requested TCP interfaces
are configured. There is no PLC backend, edge acquisition application or publisher.

## 7. Measurement behaviour verification

A separate in-memory probe advanced the unmodified configuration through **6000
0.1-second ticks (600 simulated seconds)**. All **204,000 sampled-value encodings**
fit the configured numeric types. All **13 cumulative device readings** stayed
non-decreasing. There are **21 periodic sources and 13 counters**, with separate
model state, 34 instrument deadlines and 34 independent RNG objects.

The probe specifically perturbed the HART gas source and sampled that instrument;
the corresponding identical-baseline RSG45 instrument retained its own value.
Reset restored the original complete device snapshot. Repeating the same fixed
step sequence after reset reproduced values, sample times and revisions exactly.
Existing sampler source inspection confirms the per-instrument random stream is
keyed by seed/device/measurement, and protocol reads do not invoke sampling.

Live acquisition left clients idle for 2.2 seconds: all 13 externally read totals
advanced. Examples were pulse count **10000 → 10020**, pulse consumption
**10 → 10.020131 m³**, and thermal energy **1000 → 1000.156006 kWh**. Identical
HART/RSG45 counters advanced identically because they have equal nominal rates;
they have different bindings and mutable state. This is intentional and acceptable.

Pause kept listeners readable and repeated raw values unchanged. Stop/start/reset
were exercised through actual browser controls, and repository integration tests
verified retained values, listener closure/reopening and initial reset state.
For **each** disabled endpoint, at least one of its own instrument sample revisions
advanced while the other five listeners remained readable. All attached units were
read again after enable. No interface-owned sampling dependence was found.

## 8. Independent external Modbus TCP verification

The successful supplementary live run began **2026-12-11 07:20:17 UTC**.
[execution.json](2026-12-11-endress-hauser-topology-review-evidence/execution.json)
contains all CLI output, all 34 frozen raw/decoded measurement records, all 13
cumulative before/after pairs and browser geometry. The compact sequence is in
[execution.log](2026-12-11-endress-hauser-topology-review-evidence/execution.log).

| Interface | Temporary review port | Units actually read |
|---|---:|---|
| `rh33_tcp` | 43641 | 1, 2, 3, 4 |
| `hart_tcp` | 52109 | 1, 2, 3, 4, 5 |
| `pulse_tcp` | 49097 | 1 |
| `rtu_tcp` | 39243 | 11, 12, 13 |
| `hart_mux_tcp` | 54417 | 21, 22, 23 |
| `rsg45_tcp` | 40633 | 1, 2, 3, 4, 5 |

**21 separate OS processes** ran the unchanged `scripts/read_modbus.py` concurrently,
one for each logical instrument. Each process returned success with decoded units
and raw words. A second client path used PyModbus directly and standard-library
`struct`, without the simulator encoder or reader decoder. It read all 34 mappings
while paused and matched every wire pair against independently packed sampled
values. The HTTP snapshot was only a frozen comparison oracle; genuine TCP reads
were required and separately recorded for every measurement.

Representative independently decoded results:

| Interface/unit/address | Raw words | Decoded value |
|---|---|---|
| RH33 / 4 / 0 | 17291, 37628 | 279.148315 kW |
| RH33 / 4 / 2 | 17530, 0 | 1000 kWh |
| Pulse / 1 / 0 | 0, 10000 | 10000 pulses (uint32) |
| RTU / 11 / 0 | 16840, 18946 | 25.036137 °C |
| RTU / 12 / 0 | 16528, 9970 | 4.504754 bar |
| RTU / 13 / 0 | 16640, 9772 | 8.009319 m³/h |

For every endpoint in turn, disable caused a new socket connection to be refused,
all other endpoints remained readable, sampling continued, and enable restored
all unit reads. The unchanged persistent `monitor_modbus.py --interval 0.2 --raw`
recorded an established-connection acquisition error at **07:20:26.200**, refusals,
and **Connected** again at **07:20:26.802**, followed by advancing pulse counts.
See [monitor.txt](2026-12-11-endress-hauser-topology-review-evidence/monitor.txt).
The monitor process was not restarted between interruption and recovery.

This review did not use ports 5030–5035 or any user-operated simulator instance.
Their configuration values were checked statically; genuine protocol behaviour
was verified on isolated equivalent temporary ports. All review server/client/
browser processes were shut down afterwards.

## 9. Actual browser and SVG review

Executed real headless Chrome using the existing CDP transport and independent
supplementary assertions, in addition to the complete repository browser suite.
Verified selection/discovery, six interface cards, 21 instrument cards, **34
register-table rows**, live source and sampled-device values, independent HART
endpoint toggles, all lifecycle buttons, absence of process inputs, and switching
to the existing chiller and back. No uncaught browser exception occurred.

Evidence inspected visually:

- [1360×1000 dashboard](2026-12-11-endress-hauser-topology-review-evidence/dashboard-1360.png).
- [1920×1080 dashboard](2026-12-11-endress-hauser-topology-review-evidence/dashboard-1920.png).
- [Complete topology at 1360 viewport](2026-12-11-endress-hauser-topology-review-evidence/topology-1360.png).
- [Complete topology at 1920 viewport](2026-12-11-endress-hauser-topology-review-evidence/topology-1920.png).

At viewport widths 1360 and 1920, the SVG measured approximately **1223×692** and
**1278×723 CSS pixels**. `max-height:none` was effective; document scroll widths
were 1345 and 1905, with no horizontal overflow. Complete SVG captures include
all six rows and the footer; normal viewport screenshots require vertical scrolling
for lower page content. This is ordinary page layout, not clipping. Labels and
connection groups were readable at these desktop sizes, without material overlap.
After switching to the chiller, computed SVG `max-height` returned to **490px**;
the installation-specific override did not leak into the existing schematic.

Presentation bindings select thermal power, HART gas-meter flow, pulse rate,
RTU instrument-1 temperature, MUX instrument-2 pressure and RSG45 water flow.
They deliberately display **model sources**. The device cards display **sampled
instrument values**, including probe noise and sample revisions. Both were compared
against the same browser state and were correct. Small differences are expected,
not protocol/display divergence. The guide explicitly explains this distinction.
The topology alone does not identify which member of a multi-instrument group is
the representative live value; the binding configuration and units resolve that
choice. This is acceptable overview detail for the intended development use.

The fixed endpoint labels are the sole confirmed presentation defect (EH-IR-01).

## 10. Automated tests, regression and checks

```text
.venv/bin/pytest -q
200 passed, 1 warning in 141.78s (0:02:21)
```

No failures or skips. This independently reproduces the implementation's 200-case
result; the historical 197-case baseline was read from the earlier records, not
rerun against a reconstructed pre-implementation tree. The one warning is the
existing Starlette/AnyIO `BlockingPortal` deprecation.

The run includes real existing Modbus TCP, virtual serial RTU and OPC UA cases,
legacy model/encoding fixtures, selection and failure/recovery lifecycle tests,
external utility tests and all seven actual Chrome cases. No prior behavioural
or raw-word assertion was removed or weakened. The changed catalogue counts reflect
the added entry; browser fixture changes correctly distinguish additional TCP
interfaces from RTU serial configuration. The added integration checks use real
sockets and the independent acquisition decoder. Supplementary review checks add
all-six endpoint isolation, independent raw packing and complete documentation
reconciliation beyond the repository's representative assertions.

Compilation and `git diff --check` passed. `pip check` returned **No broken
requirements found** (with a cache-permission warning). A stricter lock audit found
**37 of 38 active pinned requirements installed at the exact locked versions**;
`setuptools==80.9.0` is absent. This is an existing local build-environment limitation,
not a dependency change by this implementation. Runtime/test dependencies match;
fresh package-building with the pinned build backend was not verified. Nothing
was installed to conceal the discrepancy. See
[regression.txt](2026-12-11-endress-hauser-topology-review-evidence/regression.txt)
and [static-checks.txt](2026-12-11-endress-hauser-topology-review-evidence/static-checks.txt).

## 11. Documentation reconciliation

A programmatic ordered comparison matched **all 34 rows** in `docs/endress-hauser.md`
against the resolved interface/device/unit/measurement/address/encoding/engineering
unit/initial-value/sample-interval tuples. Input table, two-word widths, scale 1.0
and big-word order are consistent across all maps and the guide. Source initial
values are nominal before probe noise, which the behaviour section explains.

Selection/startup commands, interface/device client arguments, units, timing,
reset to initial rather than zero values, pause/stop/start semantics and independent
interface controls are accurate. Context-only nodes and illustrative commercial
representations are explicit. The global override restriction is correct for the
existing manager. Local execution needs no serial pair or extra hardware. Docker
port publishing is accurately described as unchanged, without claiming the six
ports are automatically published.

README/client-testing/interface-map additions lead to the complete guide. The
implementation report and its transcript are consistent with the configuration
and this review's newly executed results. This review's raw examples/timings are
separate evidence, not copied implementation validation results.

## 12. Findings and severity

### EH-IR-01 — SVG endpoint addresses do not follow configured endpoints

**Severity: Low. Confirmed presentation defect; non-blocking.**

**Description and locations:**
[visualisation.svg](../../simulations/installations/endress-hauser-topology/visualisation.svg#L14)
contains literal `127.0.0.1:5030` through `127.0.0.1:5035` at lines 14, 27, 38, 50,
62 and 76. The existing presentation binds only six measurement values, so changing
interface host/port in the manifest does not update these visible address strings.
The guide explicitly supports editing those endpoints.

**Evidence:** The review's actual RH33 listener used **43641** and the RTU listener
**39243**; both were read successfully by external clients. The retained topology
screenshots still show **5030** and **5033**, respectively. The interface cards and
resolved configuration use the actual temporary ports. The same discrepancy would
occur when a user legitimately edits bundled host/port configuration.

**Impact:** Users can copy an incorrect endpoint from the topology after
reconfiguration. Default local use, routing, values, controls and acquisition remain
correct; interface cards remain authoritative. There is no architectural/protocol
failure, so this does not block the intended acquisition environment.

**Proportionate correction:** Remove host/port literals from the SVG and retain
stable interface IDs, directing users to the existing interface cards; alternatively
mark them explicitly as defaults. No new binding mechanism or application source
change is necessary. A follow-up should check remapped endpoint presentation.
No correction was performed during this review.

No Critical, High or Medium finding was established. Missing reference imagery,
absent local build tooling and intentional simulation limits are verification
limitations, not additional implementation defects.

## 13. Accepted limitations

The agreed scope remains accepted: illustrative maps and commercial names,
conceptual field protocols, no HART stack or RTU forwarding, independent simplified
sources with fixed nominal accumulation, distinct localhost TCP ports, no gateway
fault/latency model, no network isolation and no active PLC/edge/publishing backend.
Equal representative readings do not imply shared state.

Finite uint32 capacity and declining float32 total precision at very large values
are documented and do not affect representative execution. This review executed
600 simulated seconds of encoding checks plus short live operation, not an
endurance or commercial conformance qualification. Virtual RTU regression is not
physical RS485 verification. Python 3.12 and desktop Chrome were executed; no new
Python/platform/browser certification or Docker rebuild was required or claimed.

## 14. Outstanding verification

- Direct comparison with the original Endress+Hauser reference image remains
  unavailable. All textual inventory/protocol/topology checks passed; no assertion
  of original-image fidelity is made.
- The local environment lacks pinned build tool setuptools; fresh package-build
  execution under the complete build lock was not performed. All active runtime/
  test pins and dependency consistency were checked without modifying the environment.
- EH-IR-01 remains an uncorrected Low visual limitation when endpoints are remapped.

These items do not block local acquisition development with the reviewed
configuration. No unverified protocol/lifecycle acceptance item remains hidden
behind the implementation transcript.

## 15. Final disposition

**Accepted with documented non-blocking limitations.**

Six endpoints and all 34 measurements work through genuine external Modbus TCP;
all-six independent lifecycle checks, monitor recovery, browser review and the
200-case regression suite passed. EH-IR-01 is a recommended small presentation
correction for a follow-up, not a blocker to the intended development use. Direct
image comparison remains explicitly unverified. No implementation correction,
commit, push or merge was performed by this review.
