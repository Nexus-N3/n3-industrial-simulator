# Canonical distributed chiller: independent implementation review

Date: 2026-12-20. Reviewer: independent implementation-review agent.
Reviewed baseline: `802d023cb85d78ae7d47c485b33d90aafcc4205d`, with tracked and
untracked working-tree implementation, tests, guides and evidence included.
Disposition: **DC-IR-01 and DC-IR-02 closed; ready for independent final
acceptance, with no remaining blocking review finding.**

## Scope and method

Reviewed the approved revision-2 implementation plan and implementation report,
configuration composition/validation, packaged independent client, alternative
runtime, manager/action/API changes, dashboard rendering, focused tests and
operational/deployment documentation against the original requirements as revised.
No implementation file was edited. No remote endpoint, SSH/SCP, deployment,
physical/network operation, Core/Analytics modification or publication occurred.

The review inspected the complete new acquisition path, including persistent
client ownership, shielding/joining actual synchronous I/O, timeout margin,
sequential cursor fairness, cancellation supervision, per-device monotonic
freshness and acquisition-only timestamps. It examined source-to-presentation
projection, unknown-state rendering, chart gaps and backend mutation guards.

## Confirmed finding

### DC-IR-01 — Medium: a successful device is incorrectly reported as skipped

Location: `src/industrial_simulator/acquisition/remote.py`, `_poll` transport-error
handling. When one device loses transport, the code sets `skipped=True` on every
other device. This includes devices that were already attempted successfully in
the current polling cycle. Consequently the diagnostics claim an instrument was
skipped even though its successful acquisition and timestamp just advanced.

Independent deterministic reproduction used the real prepared `chiller-network`
configuration with a fake connected client and the normal runtime polling loop:
unit 11 returns one successful reading, unit 14 raises `TransportAcquisitionError`,
and the stop event ends the first cycle without network operations. Observed:

```text
wire_attempts: [11, 14]
supply_successes: 1
supply_skipped: True
return_failures: 1
```

This contradicts the plan's requirement to distinguish skipped devices from actual
attempts and makes per-device acquisition diagnostics inaccurate. Acquired values,
failure counts and freshness isolation are otherwise retained.

Correction: track the devices remaining unattempted in the current cycle and mark
only those skipped on transport failure; reset/define the flag consistently at
cycle boundaries. Add a focused regression asserting prior successful devices and
the failed attempted device are not skipped, while later unattempted devices are.
Do not change cursor fairness, retained readings or success/failure counting.

## Requirements and preservation assessment

- Exact canonical inventory is configured: supply/return temperatures units 11/14,
  power 2, pressure 12 and flow 13 on one existing TCP listener, with existing
  definitions/maps and no PLC. Existing temperature sampling logic already keys
  RNG/deadlines by device identity and separate model bindings.
- Optional strict installation `remote_presentation` is narrowly implemented with
  source/target existence, wire-map uniqueness and dtype/unit validation. It
  preserves local configuration compatibility and shared model/SVG/presentation.
- Remote execution is an alternative runtime, with no instantiated equipment
  engine or industrial listener. It uses actual independent Modbus reads and
  projects only acquired source readings. No local-value/PLC alias fallback or
  inferred equipment/control states were found.
- Backend guards reject remote controls, interface changes, Pause and Reset.
  Start/Stop manage acquisition only; catalogue compatibility and lifecycle
  generations remain in the existing manager.
- Device exceptions remain isolated, transport loss reconnects with a retained
  next-device cursor, histories/state remain bounded, and stale values become
  current-value nulls with diagnostic last readings. The supervisor/I/O separation
  supports joining a worker even after unexpected supervisor cancellation.
- Dashboard changes retain its existing design, instrument identities/units,
  schematic and charts, expose remote status, suppress unsupported controls,
  represent unknown states and chart gaps, and clear current presentation on
  WebSocket loss.
- Documentation supplies actual supported local/two-host commands and explicitly
  separates future human-operated SCP, dependency preparation, physical tests
  and deployment. Analytics correspondence records units, power-port mismatch,
  identity, precision, cadence/polling and timing/archive limitations without
  modifying Analytics or claiming complete interoperability.
- No new third-party dependencies, database, broker, telemetry service, engine,
  remote-control protocol or Core change were introduced. Existing PLC protocol
  definitions and regression tests remain.

## Verification evidence and limits

The primary agent reports a completed full suite of **220 passed, one existing
Starlette/AnyIO warning in 169.02 seconds**, collected before three further
configuration validation tests were added. It separately reports the expanded
18-case configuration subset passing. The reviewer did not repeat the full suite
concurrently. Fresh reviewer-run configuration/client unit tests completed with **62 passed in
1.02 seconds** (`tests/unit/test_remote_configuration.py`, `test_modbus_clients.py`,
`test_expanded_clients.py`); the diagnostic reproduction above was executed directly.

The implementation report retains real Chrome two-process loopback screenshots
and receiver snapshots for current, stale and recovered operation, and reports
successful independent wire comparisons, host-control propagation, outage/recovery,
request blocking/fairness and shutdown checks. These establish local engineering
behavior, not Raspberry Pi or physical-network validation.

The package import smoke used the available system setuptools 84.2.1, while the
locked clean build tool is 80.9.0. That environment limitation is clearly disclosed;
no dependency pins were changed or downloads performed. Pi/ARM64 dependencies,
Ubuntu execution, physical Ethernet/VLAN behavior, reboot persistence, endurance,
and complete recording/graph/Analytics contracts remain outside local acceptance.

No material architectural deviation or proposed scope deferral was identified.
DC-IR-01 should be corrected and independently checked before final acceptance.

## Independent correction closure assessment

DC-IR-01: **Closed.** Reviewed the current-cycle `attempted` set in `_poll` and
its use to mark only unattempted identities skipped after transport loss. Every
actual attempt clears its prior skip flag. The correction preserves acquisition
counts, cursor advancement, retained readings and existing freshness logic.

Independently inspected and executed the focused regression, which reproduces
attempts `[11,14]` and verifies a successful supply device and failed return device
are not marked skipped; the remaining three devices are skipped with no fabricated
attempt timestamp, success or failure. Client closure is asserted. The operating
guide documents the clear-on-next-attempt flag semantics.

The focused correction plus configuration/client compatibility suite was rerun
independently: **63 passed in 1.03 seconds**.
`git diff --check` passes. The primary agent separately reports 67 passing focused
correction/client/configuration/real-TCP cases. No implementation edit was made by
the reviewer.

**Final implementation-review disposition: ready for independent final acceptance;
no remaining confirmed finding or blocking review issue.** This is implementation
review closure, not hardware acceptance or permission to deploy. The final
acceptance assessor should identify final-tree verification and retain the stated
physical/platform and clean locked-build environment limitations.


## DC-IR-02 — CLI default-path compatibility: independent correction review

Severity: **Medium; closed.** The primary agent discovered this edge after the
initial review: relocating reusable reader code into an installed noneditable
package made the CLI inherit a default YAML path relative to the installed package,
instead of relative to the repository script. The application remote path already
uses explicit resolved configuration, but the existing reader/monitor defaults
must remain compatible under both editable and ordinary package installations.

Independently inspected the thin-wrapper correction in `scripts/read_modbus.py`.
It restores the original script-relative `DEFAULT_SIMULATION`, explicitly forwards
that default from the wrapper `load_configuration`, and resets argparse's simulation
default after delegating shared argument registration. The monitor imports these
wrapper functions as before. Decoding, grouped requests, transport behavior and
configuration resolution remain delegated to the packaged implementation; no
acquisition algorithm was duplicated.

Independently inspected and executed `test_cli_default_yaml_survives_relocated_package`.
The subprocess runs outside the repository with the real package copied into a
separate library directory; it asserts the imported package originates there,
loads the default 12-measurement legacy fixture through the script, and checks
argparse selects the original repository YAML. This establishes the relevant
path isolation without network calls or package downloads.

Fresh reviewer execution of correction/configuration/reader/expanded-client unit
tests: **64 passed in 1.18 seconds**. `git diff --check` passes. The reviewer made
no implementation changes.

**Final disposition after both corrections: ready for independent final acceptance;
DC-IR-01 and DC-IR-02 closed, no remaining confirmed or blocking review finding.**
Previously documented platform, physical-validation, timing and clean locked-build
environment limits remain unchanged. Final acceptance must identify its final-tree
verification separately; this review does not authorize or claim deployment.
