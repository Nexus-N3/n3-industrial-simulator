# Endress+Hauser topology implementation report — 2026-12-11

## Starting state and baseline

The repository started on `main` at `106f998` with a clean working tree. Created
`feature/endress-hauser-topology` before implementation. Git metadata is read-only
in the workspace sandbox; the requested branch creation used an approved command.
No commits, pushes or merges were performed. No unrelated changes were present.

The system `pytest -q` used Python 3.10 and failed collection with missing protocol
dependencies. The existing project `.venv` uses Python 3.12 and supplies the locked
dependencies. Before changing files, `.venv/bin/pytest -q` completed:

```text
197 passed, 1 warning in 92.15s (0:01:32)
```

The warning is the existing Starlette/AnyIO `BlockingPortal` deprecation. After
the session restart, the sandbox prohibited local socket creation; subsequent
TCP, RTU, OPC UA and browser test runs used approved execution outside that sandbox.

## Scope and reused functionality

Added a selectable **Endress+Hauser** installation, ID
`endress-hauser-topology`, without changing the startup default. The installation
contains six Modbus TCP interfaces, 21 logical field instruments and 34 mapped
measurements. All interfaces start enabled and use independent lifecycle toggles.

Reused version 2 YAML composition, catalogue discovery, the existing equipment
behaviours and instrument sampler, Modbus mapping validation/encoding, unit-ID
routing, interface lifecycle, simulation lifecycle, SVG binding and dashboard
cards/charts. Temperature probes, flow meters and pressure sensors reuse existing
definitions and maps. The acquisition/monitoring utilities are unchanged.

**No application source, engine, protocol framework, lifecycle manager, dependency,
Docker configuration or default simulation changes were required.** The required
version 2 `equipment` document holds independent periodic/counter signal sources;
it introduces no physical process model or controls.

## New and modified files

New installation files under `simulations/installations/endress-hauser-topology/`:

- `simulation.yaml`: identity, references, bindings and six interfaces.
- `model.yaml`: deterministic independent sources and accumulation rates.
- `presentation.yaml`: four charts and six representative live SVG values.
- `visualisation.svg`: custom switched network topology.

New reusable definitions under `simulations/devices/`:
`flow-total-meter.yaml`, `pulse-meter.yaml`, `thermal-energy-meter.yaml`.
Their corresponding maps under `simulations/mappings/` are
`flow-total-modbus.yaml`, `pulse-meter-modbus.yaml`, `thermal-energy-modbus.yaml`.

New tests: `tests/integration/test_endress_hauser.py`. Modified
`tests/unit/test_composition.py` to account for the new discovered installation.
Modified `tests/browser/test_simulation_selection_browser.py` to allocate TCP ports
for additional interfaces, adjust the catalogue count and check this installation
in a real browser, including an SVG screenshot in pytest's temporary directory.

New documentation: `docs/endress-hauser.md`, this report and the accompanying
`2026-12-11-endress-hauser-topology-validation.txt` transcript. Updated `README.md`,
`docs/interface-maps.md` and `docs/client-testing.md` with discovery links.

## Configuration, instruments and endpoints

All listeners use `127.0.0.1`. Host, port, enabled state, logical unit IDs and
mapping references are configurable in the installation manifest.

| Interface | Network-visible device | Port | Unit IDs |
|---|---|---|---|
| `rh33_tcp` | Endress+Hauser RH33 Heat Calculator | 5030 | 1–4 |
| `hart_tcp` | HART-TCP Gateway | 5031 | 1–5 |
| `pulse_tcp` | Pulse-TCP Gateway | 5032 | 1 |
| `rtu_tcp` | RTU-TCP Gateway | 5033 | 11–13 |
| `hart_mux_tcp` | HART-Modbus TCP Gateway c/w MUX | 5034 | 21–23 |
| `rsg45_tcp` | Endress+Hauser RSG45 Flow Computer & Gateway | 5035 | 1–5 |

RH33 has supply/return probes, water flow and a thermal power/energy instrument.
Both HART-TCP and RSG45 provide gas, compressed air, gas flow, steam flow and water
flow instruments with flow and consumption. Pulse-TCP supplies count, rate and
consumption. RTU-TCP and the HART MUX each expose generic temperature, pressure
and flow instruments. No unidentified manufacturer/model has been invented.

All measurements are read-only FC04 input registers, zero-based addresses,
scale 1.0, big-endian bytes/high word first, two registers each. Pulse count uses
uint32; all others use float32. Each logical instrument has its own unit ID,
including those sharing HART/RH33 endpoints. These IDs are illustrative logical
addresses, not claims about the commercial devices. The complete per-device
addresses, encodings, engineering units, initial values and sampling intervals are
in [the operating guide](../endress-hauser.md#endpoints-and-illustrative-register-maps).

Instantaneous sources vary periodically by ±0.5%, with existing probe noise where
applicable. Independently scheduled samples range from 0.2 to 1 second. Counters
have positive constant rates and no noise. Totals remain non-decreasing and reset
to representative initial values via the ordinary reset action. There are no
relationships between unrelated instruments or process controls.

## SVG and dashboard

The SVG groups field instruments beside their associated endpoint, with separate
connections to switch ports. Switch → edge → data out proceeds left to right;
the BMS/PLC/SCADA branch is separate. All specified protocol labels are present,
including conceptual HART, heat measurement, pulses and Modbus RTU, acquisition
Modbus TCP and contextual JSON output. Full product names use plain text.

Field instruments are green, gateway/network nodes blue, external context purple.
The SVG overrides the existing 490px height cap through its own inline style so
six rows remain readable at dashboard width. No global styling was changed.
Browser inspection prompted splitting long instrument lists and moving protocol
labels clear of network lines. Six existing text bindings show representative
model source values; instrument cards separately show sampled values, units,
ages and revisions. The ordinary interface cards contain maps, status and toggles.
No installation-specific controls were added.

The industrial switch, edge, data out, BMS/PLC/SCADA and Allen-Bradley CompactLogix
L2 exist only in the SVG. There is no PLC device, interface or register map, no
internal external-client substitute and no JSON publishing.

## Automated verification

Added configuration/discovery checks, complete measurement mapping coverage,
unit-ID checks, independent sample revisions, monotonic source/device totals and
reset checks. Real TCP tests read every instrument concurrently through the
existing independent decoder, leave polling idle while sampling proceeds, verify
all totals increase, exercise endpoint disable/re-enable and unaffected listeners,
and cover pause/reset/stop/start and repeated switching to existing installations.
Browser checks cover selection, six interface cards, 21 device cards, loaded SVG,
live text, lack of process controls, multi-unit map display and interface toggles.
The rendered SVG is captured under pytest's temporary directory for inspection.

The first complete post-implementation run completed:

```text
200 passed, 1 warning in 137.20s (0:02:17)
```

The final SVG browser check completed `1 passed, 6 deselected in 2.76s` before
small final label adjustments. After those adjustments, the final complete suite
completed:

```text
200 passed, 1 warning in 142.45s (0:02:22)
```

The final browser screenshot was also visually inspected: field lists, protocol
labels, six switched connections and the external-context branch are readable.
`git diff --check` passed.
The full suite includes actual existing Modbus TCP, virtual serial RTU, OPC UA,
legacy configurations, lifecycle and browser regression coverage, with no skips
in the completed 200-test run. Early new-test failures involved a test checking a
nonexistent adapter property; corrected the test to inspect actual listeners.
No production code correction was needed.

## External acquisition evidence

[Full captured client output](2026-12-11-endress-hauser-topology-validation.txt)
records the successful run beginning **2026-12-11 06:31:00 UTC**. A separate Uvicorn
process hosted the installation on its configured ports; 21 separate processes
ran the unchanged `scripts/read_modbus.py` concurrently. They acquired every one
of the 34 mapped measurements, including RTU endpoint units 11/12/13. The transcript
contains UTC timestamps, engineering values and original raw register words.
The web API was used only for lifecycle actions, never to obtain measurements.

Examples actually acquired externally:

| Read | Acquired value | Raw words |
|---|---|---|
| RH33 thermal power, 5030/unit 4/input 0 | 279.147 kW | 17291, 37597 |
| RH33 thermal energy, 5030/unit 4/input 2 | 1000 kWh | 17530, 0 |
| RTU instrument 1, 5033/unit 11/input 0 | 25.0239 °C | 16840, 12520 |
| RTU instrument 2, 5033/unit 12/input 0 | 4.50475 bar | 16528, 9970 |
| RTU instrument 3, 5033/unit 13/input 0 | 8.01282 m³/h | 16640, 13442 |

After reset, pulse reads at 06:31:01.333 and 06:31:03.753 showed **10000 → 10020**
pulses and **10 → 10.0201 m³**, with a 2.2-second interval containing no client
polling. Pulse rate also changed from **10.0021 → 10.026 Hz**. A persistent
`scripts/monitor_modbus.py --interval 0.2 --raw` process was then connected.
Disabling `pulse_tcp` closed its established connection and port 5032 refused a
new connection; separate readers still acquired data from each other endpoint.

The monitor recorded an acquisition error at **06:31:04.762**, connection refusals,
and **Connected** again at **06:31:05.966** after re-enable. Subsequent reads showed
**10040**, then **10050** pulses. Thus the original monitor process automatically
recovered and sampling continued while its listener was disabled. The server and
client processes were terminated after validation. The first one-off harness run
read all devices successfully but had an incorrect output-label assertion;
the retained transcript is from the corrected, fully successful run.

## Local execution and reproduction

From the repository root with its existing environment:

```bash
SIMULATION_PATH=simulations/installations/endress-hauser-topology/simulation.yaml .venv/bin/industrial-simulator
```

Open <http://127.0.0.1:8000>, or start normally and select **Endress+Hauser**.
In another terminal:

```bash
.venv/bin/python scripts/read_modbus.py --simulation simulations/installations/endress-hauser-topology/simulation.yaml --interface rtu_tcp --device rtu_instrument_1
.venv/bin/python scripts/read_modbus.py --simulation simulations/installations/endress-hauser-topology/simulation.yaml --interface rtu_tcp --device rtu_instrument_2
.venv/bin/python scripts/read_modbus.py --simulation simulations/installations/endress-hauser-topology/simulation.yaml --interface rtu_tcp --device rtu_instrument_3
.venv/bin/python scripts/monitor_modbus.py --simulation simulations/installations/endress-hauser-topology/simulation.yaml --interface pulse_tcp --device pulse_source --interval 0.2 --raw
.venv/bin/pytest -q
```

Use the guide's interface/device table to read every remaining instrument or run
monitors in parallel. Disable/re-enable `pulse_tcp` with its ordinary dashboard
toggle while monitoring another endpoint to reproduce isolation/reconnection.
Independent tests allocate temporary ports and leave bundled YAML unchanged.
Global Modbus endpoint overrides are ambiguous for six listeners and must be
unset; edit per-interface YAML to choose local ports. No serial hardware is used.

## Limitations, deviations and review focus

The original reference image was not attached or found in the repository. Visual
and instrument fidelity has been checked against the detailed textual inventory
in the task, not against the original artwork. This is the only reference-fidelity
deviation; comparison with the original diagram remains for independent review.
No commercial firmware/map compatibility is claimed or tested.

Flow totals use nominal fixed rates, not integration of instantaneous oscillation;
gas/steam volumes use illustrative m³ without density/reference compensation.
RH33 power and energy are representative values without thermodynamic calculation.
Float32 total precision decreases at high magnitudes; uint32 pulse count is finite
(roughly 13.6 years at the configured nominal rate). No rollover, persistence,
gateway faults, transport latency or field protocol stacks are implemented.
Docker publishing remains unchanged; this installation is validated locally.
Nexus N3 itself, real hardware and commercial product compatibility were not tested.

Independent review should focus on comparison with the missing original image,
acceptability of logical unit IDs on all gateways, representative units/initial
values, source-versus-sampled SVG values, and readability at the intended display
size. Confirm all 34 documented mappings and that only the six requested endpoints
are active. There are no application-code changes to justify or new dependencies.
