# Endress+Hauser topology — corrections report

Date: **2026-12-11**  
Finding: **EH-IR-01 (Low) — corrected; ready for final independent review.**

## 1. Starting repository state

Continued on `feature/endress-hauser-topology` at HEAD
`106f998be596d3af8121fd080b287539a1e5768b`. The original implementation and
independent review/report evidence were already uncommitted in the working tree.
Preserved those changes. No commit, push, merge or branch change was performed.
A pre-correction SHA-256 snapshot supports the scope check below.

Reference: [independent review](2026-12-11-endress-hauser-topology-independent-review.md).
That report and all its evidence remain unchanged.

## 2. EH-IR-01 and correction

Removed the six literal endpoint prefixes from the topology SVG. The labels now
contain only their stable interface identifiers:

| Before | After |
|---|---|
| `127.0.0.1:5030 • rh33_tcp` | `rh33_tcp` |
| `127.0.0.1:5031 • hart_tcp` | `hart_tcp` |
| `127.0.0.1:5032 • pulse_tcp` | `pulse_tcp` |
| `127.0.0.1:5033 • rtu_tcp` | `rtu_tcp` |
| `127.0.0.1:5034 • hart_mux_tcp` | `hart_mux_tcp` |
| `127.0.0.1:5035 • rsg45_tcp` | `rsg45_tcp` |

An exact before/after comparison confirmed that only those prefixes were removed,
plus normalization of the SVG's final newline. Equipment names, instrumentation,
protocol labels, six live measurement elements, positions, styling and connection
paths are unchanged. No dynamic endpoint bindings or presentation mechanism was
introduced. Existing interface cards remain authoritative for actual endpoints.

## 3. Files modified

Only four pre-existing files changed during this correction:

- `simulations/installations/endress-hauser-topology/visualisation.svg`: six labels.
- `docs/endress-hauser.md`: three lines clarifying stable identifiers and where to
  find actual configured hosts/ports.
- `tests/integration/test_endress_hauser.py`: assert each interface ID appears exactly
  once as an SVG text label and configured endpoint strings are absent.
- `tests/browser/test_simulation_selection_browser.py`: assert stable SVG labels,
  absence of hardcoded addresses, correct remapped endpoint text in all six cards,
  and correctness of all six live bindings.

Added this report and a correction-specific evidence directory containing two
screenshots, browser/Modbus results and the temporary verification probe. No
existing review evidence was replaced.

## 4. Actual browser verification

Used the existing real Chrome/CDP browser fixture with its disposable expanded
simulation tree and remapped TCP ports. The repository browser test passed within
the complete suite. A separate correction-specific probe also executed:

```bash
.venv/bin/python /tmp/eh_corrections_browser.py
```

The retained [browser probe](2026-12-11-endress-hauser-topology-corrections-evidence/browser-probe.py)
can be rerun from the repository root with `.venv/bin/python` and that path.
Socket/browser execution used approved execution outside the restricted sandbox.

Actual checks confirmed all six stable identifiers, no hardcoded host/port labels,
correct actual addresses in all six interface cards, and no browser exceptions.
All six live bindings matched their configured model-source values and visibly
advanced across the 1.2-second observation; for example, RH33 thermal power changed
**279.00 → 279.29 kW**, and pulse rate **10.00 → 10.01 Hz**.

The [complete topology screenshot](2026-12-11-endress-hauser-topology-corrections-evidence/remapped-topology.png)
was visually inspected at a 1360-pixel desktop viewport. Its rendered size was
approximately **1223×692 CSS pixels**. Names, field groups, protocol labels and the
shorter interface identifiers remain readable without new overlaps or clipping.
The [interface-card screenshot](2026-12-11-endress-hauser-topology-corrections-evidence/remapped-interface-cards.png)
shows actual remapped addresses and existing register tables.

## 5. Remapped endpoint validation

The correction-specific browser session used the following actual loopback ports;
no user-operated simulator or default endpoint was used:

| Stable SVG identifier | Actual endpoint shown in its card | External read |
|---|---|---|
| `rh33_tcp` | 127.0.0.1:34775 | Passed, unit 1 |
| `hart_tcp` | 127.0.0.1:57705 | Passed, unit 1 |
| `pulse_tcp` | 127.0.0.1:41639 | Passed, unit 1 |
| `rtu_tcp` | 127.0.0.1:55943 | Passed, unit 11 |
| `hart_mux_tcp` | 127.0.0.1:41089 | Passed, unit 21 |
| `rsg45_tcp` | 127.0.0.1:36233 | Passed, unit 1 |

The unchanged `scripts/read_modbus.py` ran as a separate process for a representative
instrument on each endpoint. All six commands returned success with decoded values
and raw words. The complete suite separately exercised all 21 instruments, all 34
measurements and multi-unit routing. The topology showed only stable interface IDs,
so the remapping no longer produced conflicting topology endpoint information.

[Captured browser state and client output](2026-12-11-endress-hauser-topology-corrections-evidence/browser-validation.json)
records all six card texts, exact labels, live before/after values and external reads
at approximately **2026-12-11 07:53:57–07:53:58 UTC**. The disposable server, browser
and client processes were shut down after validation.

## 6. Complete automated test results

Executed after the SVG, guide and regression assertion changes:

```text
.venv/bin/pytest -q
200 passed, 1 warning in 138.19s (0:02:18)
```

No failures or skips. This includes actual browser verification, all six topology
endpoints, existing Modbus TCP, virtual serial RTU, OPC UA, legacy compatibility,
selection, lifecycle and recovery tests. The warning remains the existing
Starlette/AnyIO `BlockingPortal` deprecation. Test count is unchanged because the
new assertions strengthen existing tests.

`git diff --check` passed. The separate SVG comparison passed after accounting for
the added final newline; no topology or live-binding content changed beyond the
six intended labels. Hash comparison against the starting snapshot confirmed only
the four listed pre-existing files changed.

## 7. Scope preservation

No application source, engine, protocol, lifecycle, client utility, dependency,
Docker, model, instrument definition, register mapping, installation endpoint
configuration or default-simulation change was necessary. No additional controls,
features or protocol behaviour were introduced. The independent review report and
all prior review evidence were preserved byte-for-byte.

## 8. Remaining limitations and readiness

Previously accepted simulation decisions and verification limits remain unchanged,
including unavailable original reference imagery and the existing build-environment
limitation. Neither was reopened as correction work. Actual endpoints belong in
the existing cards/configuration; the SVG now consistently communicates topology
and stable interface identity.

**EH-IR-01 is corrected and the implementation is ready for final independent
acceptance review.** No additional finding or correction scope was introduced.
