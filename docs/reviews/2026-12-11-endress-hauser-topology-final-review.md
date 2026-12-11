# Endress+Hauser topology — final independent acceptance review

Review date: **2026-12-11**  
Disposition: **Accepted with documented non-blocking limitations — ready for merge.**  
EH-IR-01: **Closed.**  
Remaining blockers: **None identified.**

## 1. Reviewed repository state and scope

Reviewed branch `feature/endress-hauser-topology`, HEAD
`106f998be596d3af8121fd080b287539a1e5768b`. At review start, the complete working
tree contained five modified tracked files and 32 untracked files, including the
installation, reusable definitions/maps, tests, guides and previous review evidence.
The implementation remains uncommitted. Inspection included untracked content,
not only `git diff`.

Reviewed the original textual specification, implementation report, independent
review, corrections report and operating guide. The original reference image was
not supplied for this final review; its previously documented verification
limitation is retained and does not block functional acceptance.

A SHA-256 snapshot captured all **128 pre-existing tracked/non-ignored untracked
files**. Final comparison confirmed all remained unchanged during this review.
Only this report and fresh final-review evidence were added. No implementation
file, prior report or prior evidence was modified. No commit, push or merge was
performed.

## 2. EH-IR-01 closure assessment

**Closed.** The SVG contains exactly one standalone text label for each stable
identifier: `rh33_tcp`, `hart_tcp`, `pulse_tcp`, `rtu_tcp`, `hart_mux_tcp`,
`rsg45_tcp`. The six hardcoded host/port strings are absent.

An independent reconstruction restored only the six old address prefixes and
removed the normalized final newline. Its SHA-256 matched the original SVG hash
in the prior independent review's preservation manifest. This confirms equipment
names, field instrumentation, groupings, protocol labels, connections, geometry,
styling and live measurement elements were otherwise preserved byte-for-byte.
The presentation definition and all six measurement bindings are unchanged.

The guide's only correction is the three-line clarification that topology labels
use stable IDs and actual configured addresses belong in interface cards and the
installation configuration. That accurately describes the revised behaviour.

The strengthened static/browser assertions cover stable labels, absent hardcoded
endpoints, actual remapped addresses in the cards and correctness of all live
bindings. Existing assertions were retained. No dynamic endpoint-binding mechanism
or application change was introduced.

## 3. Actual verification and fresh evidence

Executed from the repository root:

```bash
git branch --show-current
git rev-parse HEAD
git status --short
git ls-files --others --exclude-standard
git diff
.venv/bin/python --version
.venv/bin/pytest -q
.venv/bin/python /tmp/eh_final_static.py
.venv/bin/python /tmp/eh_final_browser.py
git diff --check
```

The temporary static probe performed hash/content comparisons and label checks.
The focused browser probe reran the retained correction verification approach with
its output redirected to a **new final-review evidence directory**. It used the
existing real Chrome/CDP fixture, a disposable simulation copy, remapped ports and
separate external reader processes. Approved execution outside the restricted
sandbox enabled local sockets/browser processes. The previous extensive sampling,
all-endpoint interruption and endurance-style supplementary probes were not rerun;
the correction presented no reason to repeat them.

### Browser closure verification

A fresh real browser session loaded Endress+Hauser and confirmed all six stable
labels, no stale default endpoint text, all six actual endpoint addresses in their
interface cards, and no uncaught browser exceptions. All six live values matched
their configured source bindings and advanced during the 1.2-second observation.
For example, thermal power changed **279.00 → 279.29 kW**, pulse rate
**10.00 → 10.01 Hz**, and RSG45 water flow **18.00 → 18.02 m³/h**.

Visually inspected fresh evidence:

- [Complete remapped topology](2026-12-11-endress-hauser-topology-final-review-evidence/remapped-topology.png).
- [Actual remapped interface cards](2026-12-11-endress-hauser-topology-final-review-evidence/remapped-interface-cards.png).

At a 1360-pixel desktop viewport, the complete topology measured approximately
1223×692 CSS pixels. All six groups, equipment names, interface IDs, protocol labels,
context nodes and connections remain readable without new overlap or clipping.
The shorter labels remove endpoint ambiguity without changing topology layout.

### Representative external Modbus TCP acquisition

The unchanged `scripts/read_modbus.py` executed as a separate process for a
representative logical instrument on **each** of the six remapped endpoints.
Every command returned success and decoded engineering values and original words:

| Interface | Actual loopback port | Unit read | Representative result |
|---|---:|---:|---|
| `rh33_tcp` | 43975 | 1 | 80.0913 °C; raw 17056, 11967 |
| `hart_tcp` | 38223 | 1 | 45.0745 m³/h; raw 16948, 19524 |
| `pulse_tcp` | 39203 | 1 | 10010 pulses; raw 0, 10010 |
| `rtu_tcp` | 55365 | 11 | 25.0796 °C; raw 16840, 41736 |
| `hart_mux_tcp` | 38299 | 21 | 35.0886 °C; raw 16908, 23220 |
| `rsg45_tcp` | 36855 | 1 | 45.1173 m³/h; raw 16948, 30755 |

These are newly executed results at approximately **2026-12-11 08:41:27–08:41:29
UTC**, not values copied from the correction report. The live topology displayed
only stable IDs while the cards showed these actual endpoints. Thus remapping no
longer creates conflicting address information.

[Fresh browser state and client output](2026-12-11-endress-hauser-topology-final-review-evidence/browser-validation.json)
contains all six card texts, exact stable labels, before/after live values, reader
outputs and empty browser-exception list. The probe used temporary ports rather
than an existing user-operated simulator, and its processes were shut down afterwards.

## 4. Automated regression results

Existing project environment: **Python 3.12.13**.

```text
.venv/bin/pytest -q
200 passed, 1 warning in 139.62s (0:02:19)
```

No failures or skips. This independently reproduces the previous 200-case result.
The warning is the existing Starlette/AnyIO `BlockingPortal` deprecation. The full
run includes seven actual Chrome cases, genuine Modbus TCP, virtual serial RTU,
OPC UA, legacy fixtures, selection, interface recovery, lifecycle and acquisition
utility checks. The topology integration case still exercises all 21 instruments,
34 measurements and multiple unit identifiers. The final supplementary acquisition
was intentionally limited to representative reads on all six endpoints.

`git diff --check` returned **0**, without whitespace errors. No test or
implementation changes were needed to obtain these results.

## 5. Scope preservation

Compared current files against the prior independent review's preservation hashes.
Only the four reported correction files differ: SVG, operating guide, topology
integration test and existing browser test. The changes agree with the corrections
report; no unreported implementation change was found.

A separate `git diff --exit-code HEAD --` check over `src`, `scripts`, both lock
files, `pyproject.toml`, Dockerfile/Compose files and existing simulations returned
**0**. Model/measurement definitions, reusable instruments, register maps,
installation endpoint configuration and presentation bindings also retain their
prior-reviewed hashes.

No application, engine, protocol, lifecycle, client utility, dependency, Docker or
existing-simulation change was introduced by the correction. The installation
remains a configuration-only composition of the existing v2 architecture, with no
new presentation mechanisms. The chiller startup default is unchanged.

## 6. Findings and remaining accepted limitations

**No new confirmed finding. EH-IR-01 is closed. No remaining blocker identified.**

Accepted limits remain unchanged:

- The original reference image is unavailable. Direct image fidelity is not claimed;
  the textual device/protocol inventory and prior topology assessment remain valid.
- The previously reported missing local build-only setuptools pin is retained as a
  build-environment verification limitation. No dependency installation or fresh
  package/Docker build was performed or claimed by this final review.
- Commercial maps are illustrative; field protocols are conceptual; independent
  signals and fixed nominal totals remain intentional. PLC, switch, edge and data
  out remain contextual, and there is no internal publisher or acquisition client.
- Existing numeric-capacity, physical-hardware, endurance and platform-coverage
  limits remain documented. The SVG intentionally shows model-source values, while
  instrument cards and protocols expose sampled instrument values.

These are non-blocking limitations for the intended local acquisition-development
simulator. None was reopened as additional functionality or correction work.

## 7. Final acceptance disposition

**Accepted with documented non-blocking limitations — ready for merge.**

The single confirmed finding is correctly resolved. Fresh remapped browser checks,
external reads on all six interfaces, unchanged scope and the passing complete
200-case regression suite support merge readiness. No further correction is
required by this review. Merge authorization/execution remains a separate action;
this review did not commit, push or merge.
