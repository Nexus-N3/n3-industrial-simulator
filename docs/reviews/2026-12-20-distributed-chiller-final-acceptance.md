# Canonical distributed chiller: independent final acceptance

Date: 2026-12-20. Assessor: independent final-acceptance agent, separate from the
implementation and implementation-review agents.

**Disposition: accepted for the local engineering scope; ready for subsequent
human-led Raspberry Pi deployment and live network validation.**

No remaining confirmed implementation finding, acceptance blocker, material plan
deviation or proposed implementation deferral was identified. DC-IR-01 and
DC-IR-02 are independently closed. Physical validation is not claimed.

## Assessed scope

Assessed the original engineering requirements with the approved revision-2
independent-instrument composition and presentation changes, approved plan,
implementation report, review findings and correction reports, tracked and
untracked implementation/configuration/tests/guides, and retained evidence.
Baseline HEAD is `802d023cb85d78ae7d47c485b33d90aafcc4205d`; changes remain uncommitted.
No implementation files were changed by this assessor.

The implementation reviewer independently closed both DC-IR-01 (incorrect skipped
flags after prior successful attempts) and DC-IR-02 (script default configuration
path with a relocated installed package). This assessor inspected the corrected
attempted-device logic and script-relative wrapper defaults. Fresh independent
correction/client/configuration unit verification passed **64 tests in 1.43 seconds**.
The wrapper delegates decoding/acquisition and retains existing monitor/reader
selection behavior without requiring scripts in the application's import path.

## Fresh final verification

Executed `.venv/bin/pytest -q` independently on the completed tree, with local
socket/Chrome execution permitted: **225 passed, 1 warning in 170.69 seconds**.
No failures or skips. This final suite includes both review-correction regressions,
real two-process remote browser verification, all independent client tests and the
retained PLC/local simulation/TCP/virtual RTU/OPC UA/lifecycle/browser cases.
The warning is the existing Starlette/AnyIO `BlockingPortal` deprecation.
[Full independent output](2026-12-20-distributed-chiller-evidence/final-acceptance/pytest-full.txt)
is retained. The final 64-case unit subset also passed independently after the
CLI correction (**1.43 seconds**), explicitly covering relocated-package defaults.

## Requirements assessment

| Requirement | Assessment and local evidence |
| --- | --- |
| Revised FR-01 | Exactly supply/return probes, power, pressure and flow; unit IDs 11/14/2/12/13; one `gateway_tcp:5020` interface; existing FC04 float32 register maps, address 0, scale 1, big word order; no PLC or serial attachment |
| FR-02 | Existing headless engine/instrument sampling and host controls reused; two temperature instances have distinct bindings and sampling/RNG state; independent sampling/reset tests and unchanged engine code |
| FR-03 | Concrete remote runtime creates no engine or listener; packaged reader performs actual grouped Modbus requests; real loopback tests compare decoded receiver values against controlled device snapshots, with no simulation fallback |
| Revised FR-04 | Optional explicit `remote_presentation` pairs map five instrument sources into equipment variables; static source/target/map/type/unit checks; snapshots inherit source freshness; existing SVG/four charts and individual identities retained; unknown states/setpoint/inlet pressure remain null/unavailable |
| FR-05 | Process-wide mode, backend guards and UI prevent equipment/interface changes and Pause/Reset; remote Start/Stop own acquisition only; host controls retain local operation |
| FR-06 | Single owned worker, sequential requests and retained cursor; per-device current/null/last-value quality, times, age, errors, counts and duration; device exception isolation, outage/reconnect, blocked-read freshness/fairness and actual worker-join tests; skipped-device correction regression |
| FR-07 | Existing engine, protocol implementations, device/maps/model/presentation assets and old installations unchanged; complete legacy/PLC/TCP/RTU/OPC UA/lifecycle/client/browser regression retained |
| Analytics correspondence | Explicit five-stream/source table; unit tokens °C→degC and m³/h→m3/h, power port 5021 versus shared 5020, rate/polling differences, identity/context, float32 precision, host timing and archive contracts documented; no interoperability claim or Analytics/Core changes |
| Local-only verification | Separate host/receiver processes, loopback Modbus and real headless Chrome; whole-endpoint loss and per-unit exceptions use actual protocol connections. Silent-unit blocking/fairness uses bounded injected failure, with healthy subsequent units acquired over real TCP |
| Documentation | Supported mode/env options, two-instance commands, start/stop, all-five device commands and recovery checks; separate Pi/workstation human guide includes SCP instructions, Python/locked dependency preparation before isolation, explicit bind/endpoint and physical interruption procedure |

## Browser and preservation evidence

Fresh browser evidence from this acceptance suite is retained separately in
[final-acceptance evidence](2026-12-20-distributed-chiller-evidence/final-acceptance/).
The current screenshot was visually inspected: acquired supply/return/power/
pressure/flow values and units, the actual loopback endpoint, read-only controls,
unknown pump/compressor/inlet state, five instrument identities and existing four
charts are legible. Browser assertions establish DOM/SVG/card projection, unavailable
states, chart gaps during outage, recovery and host-control propagation, and check
for uncaught JavaScript exceptions. Companion snapshots distinguish received
current values from diagnostic last values.

Independent `git diff --check` passes. A `git diff --exit-code HEAD -- ...` check
returns zero over existing `simulations/models`, `simulations/devices`,
`simulations/mappings`, chiller hybrid/Modbus/OPC UA and Endress+Hauser installation
directories, engine/protocol code, `pyproject.toml` and both lock files. No protocol
server, sampling-engine, dependency or existing device-map alteration was required.

## Limits and handoff boundary

Readiness concerns the accepted local simulator engineering scope only. Pi 5/ARM64
and Ubuntu installation, clean locked-build environment, physical Ethernet/VLAN,
actual cable interruption/recovery, reboot/autostart, sustained hardware performance
and endurance require the separate human-led activity. These are explicit scope
boundaries, not silently deferred implementation findings.

The primary packaging smoke built with available system setuptools 84.2.1 rather
than locked 80.9.0, installed the wheel under a temporary directory, and imported
application/client/runtime without scripts. This assessor does not claim to have
repeated that packaging smoke or verified a clean pinned/Pi installation. The
fresh relocated-package regression independently checks the corrected CLI edge.

Ordinary Modbus has no source timestamp/history or atomic cross-device snapshot.
Acquisition timestamps identify host completion; polling does not promise every
sample or synchronized time. Full recording/archive, ClockMesh, graph, adapter/
plugin and Analytics integration are future activities outside this change.

No deployment, SSH/SCP execution, external dependency installation, physical test,
network/switch configuration, Core/Analytics modification, Git push or publication
was performed by this assessor. Operational guide commands remain instructions
for subsequent human execution.
