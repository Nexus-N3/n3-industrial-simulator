# Canonical distributed chiller: implementation report

Date: 2026-12-20. Approved scope: [implementation plan revision 2](../distributed-chiller-implementation-plan.md).
Baseline: branch `feature/endress-hauser-topology`, HEAD
`802d023cb85d78ae7d47c485b33d90aafcc4205d`. Changes are uncommitted; no push/release.

## Result

The existing application now supports `chiller-network` as a local simulation or
as an alternative remote Modbus acquisition source. The installation has exactly
five independent instruments on `gateway_tcp:5020`: supply temperature unit 11,
return temperature 14, power 2, outlet pressure 12 and flow 13. It has no PLC.
The two probes reuse the existing temperature definition/register map with separate
model bindings and instrument sampling state.

A small optional v2 `remote_presentation` map explicitly binds those acquired
instrument measurements into existing equipment cards/SVG/charts, with inherited
quality/source metadata. Remote mode creates no engine or industrial listener,
generates no local values, and rejects equipment/interface changes and Pause/Reset.
Host equipment controls and existing installations retain local behavior.

## Implementation and ownership

- Reused existing server multi-unit contexts, equipment/instrument engines,
  register mappings, device definitions, model and shared presentation/SVG assets.
  These existing source/configuration files are unchanged.
- Moved independent client configuration/grouping/decoding/transport factory into
  `industrial_simulator.acquisition.modbus`. Existing reader script exports/CLI,
  monitor injection seams, TCP and RTU client behavior remain compatible. Optional
  stop checks between grouped requests and transport-error classification support
  lifecycle ownership; nonfinite wire numbers are rejected before JSON publication.
- Added `RemoteRuntime`, selected process-wide by the existing factory environment
  style. One synchronous worker owns the persistent client; the ASGI loop only
  reads small locked snapshots. Sequential requests, no catch-up polling and a
  retained next-device cursor bound work and prevent starvation after timeouts.
- The I/O future is separate from its supervisor, shielded and joined during Stop,
  shutdown and unexpected supervisor cancellation. Stop prevents later requests.
  The 5-second cleanup deadline exceeds the existing 3-second request timeout;
  uncertain cleanup retains manager ownership and blocks replacement.
- Reused the manager's serialized/shielded operations, rollback, generations,
  catalogue and observer. Added a narrow runtime snapshot boundary and explicit
  remote-only action guards. Existing inspection aliases remain for local mode;
  `app.state.engine` is `None` remotely.
- Added per-device freshness/current-null values, labelled diagnostic last values,
  endpoint, counts, UTC attempt/success times, age and response durations. Errors
  affect the attempted device; others age independently. Skipped devices do not
  accrue failed-request counts. Readiness is distinct from HTTP availability.
- Retained dashboard layout/style and four charts. Remote mode is labelled read-only,
  displays source health, hides interface toggles, disables unsupported lifecycle
  actions and creates no equipment control inputs. Unknown states are visually
  unavailable, not false/all-clear. Charts use acquisition changes and null gaps;
  histories remain bounded to 300 points. WebSocket disconnect clears live values.

## Verification performed locally

Python 3.12.13, existing PyModbus 3.11.4 and locked runtime versions; installed
Google Chrome via the existing headless CDP test infrastructure. No remote endpoint
was used. Sandbox socket denial on an initial integration invocation was an
execution-environment failure; rerunning with local socket execution permitted
passed. No application workaround bypasses network permissions.

| Verification | Result |
| --- | --- |
| Initial unchanged baseline `.venv/bin/pytest -q` | 200 passed, one existing Starlette/AnyIO warning, 144.09 s |
| Existing lifecycle/application/external reader integration subset | 22 passed, one existing warning, 19.94 s |
| New remote integration + configuration + real browser focused run | 20 passed, 20.16 s |
| Expanded configuration/malformed projection/nonfinite/mode validation subset | 18 passed, 0.56 s |
| Review-correction/client/configuration/remote subset | 67 passed, 13.58 s |
| Relocated-package CLI/configuration/client/correction subset | 64 passed, 1.27 s |
| Complete regression run | 220 passed, one existing warning, 169.02 s; collected before three additional malformed/mode configuration tests, which passed in the 18-case subset above |
| Independent final complete suite | **225 passed, one existing warning, no skips, 170.69 s** |
| Independent final configuration/client/correction subset | 64 passed, 1.43 s |
| Whitespace validation | `git diff --check` passes |

The focused loopback integration tests verify exact five-device maps/units,
independent temperature RNG/deadlines/deterministic reset, float32 wire values
against paused **device** snapshots, authoritative equipment projection, source
quality inheritance and absent engine/servers. Host pump changes propagate through
actual protocol reads. Unacquirable states remain null. Device exception isolation,
initial endpoint absence, interface shutdown/restart, stale age during a blocked
read, reconnect fairness, actual worker joining and unexpected supervisor
cancellation/recovery are covered. Direct API tests reject remote mutations and
verify healthy/stopped/unavailable readiness and catalogue compatibility.
The blocked-unit/fairness case injects a bounded silent-read failure into the
receiver's acquisition call; subsequent healthy-unit acquisitions use real TCP.
Actual whole-endpoint loss and per-unit Modbus exception isolation use the real
loopback server. This distinction avoids claiming a physical or wire-delay test.

The real Chrome test starts separate host and receiver application processes with
remapped temporary loopback ports; only Modbus TCP carries acquired values. It
checks distinct temperature probes, card/SVG/measurement consistency, four charts,
read-only controls, unknown operating states, outage labels/chart gaps, recovery
and host-control measurement propagation. The browser fixture checks uncaught
JavaScript exceptions and terminates all owned processes. Screenshots were visually
inspected for current and stale modes; values/units, read-only state, five instrument
cards and unavailable states are legible in the retained existing design.

Evidence from the successful focused browser run:

- [Current receiver](2026-12-20-distributed-chiller-evidence/remote-current.png)
  and [received snapshot](2026-12-20-distributed-chiller-evidence/remote-current.json).
- [Stale receiver](2026-12-20-distributed-chiller-evidence/remote-stale.png)
  and [received snapshot](2026-12-20-distributed-chiller-evidence/remote-stale.json).
- [Recovered receiver](2026-12-20-distributed-chiller-evidence/remote-recovered.png)
  and [received snapshot](2026-12-20-distributed-chiller-evidence/remote-recovered.json).

These images precede a cosmetic remote-map subtitle; behavioral assertions cover
the same source/quality contracts. Retained JSON records actual loopback endpoints,
all five device readings, source metadata, timestamps, failures and recovery.

Packaging smoke verification used existing **system setuptools 84.2.1**:

```bash
python3 -m pip wheel --no-build-isolation --no-deps --wheel-dir /tmp/n3-distributed-wheel .
python3 -m pip install --no-deps --no-index --target /tmp/n3-distributed-installed /tmp/n3-distributed-wheel/n3_industrial_simulator-0.1.0-py3-none-any.whl
```

Using the existing runtime interpreter from `/tmp`, with the temporary installed
wheel on `sys.path` and no repository/scripts path, imports of packaged client,
remote runtime and web factory succeeded. Verified the module originated under
`/tmp/n3-distributed-installed` and neither CLI script module was imported. No
packages were downloaded. This checks package inclusion/import isolation, not a
fresh locked build: the development venv lacks setuptools, and the locked build
version is 80.9.0. No dependency pins were changed or dependencies fetched.

## Documentation and integration boundary

Updated README, architecture, development, client-testing, v2 configuration and
interface-map documentation. Added [complete local operation](../distributed-chiller.md)
and a separate [human-led Pi deployment guide](../deployment/chiller-network-raspberry-pi.md)
with supported commands, source transfer, pre-isolation dependency preparation,
explicit bind/destination settings, all five unit checks, dashboard observation,
physical interruption/recovery procedures and orderly shutdown.

The local Analytics demo was inspected read-only. Documentation maps simulator
sources to the five canonical streams and records equivalent unit-token differences,
power port 5021 versus shared 5020, nominal instrument versus acquisition cadence,
identity/context separation, float32 precision and host timestamp provenance.
Archive/timeline/metadata/atomic-publication contracts remain subsequent integration
work. No archive, graph, Core adapter/plugin or Analytics interoperability is claimed.

## Deviations, limitations and operational boundary

No material scope deviation or proposed implementation deferral. Shared monitor
CLI scheduling remains intact; remote mode applies the same no-burst/retry policy
while adding multi-device fairness and managed lifecycle. The unmodified monitor
now reaches packaged reader logic through its compatible existing reader imports.
The implementation uses only existing dependencies.

Pi 5/ARM64, Ubuntu fresh locked dependency/build installation, physical Ethernet/
VLAN behavior, actual network interruption/recovery, reboot persistence, sustained
hardware performance and endurance remain for the separate human-led validation.
The local wheel smoke used the available newer system build tool as stated above;
it is not a Pi deployment artifact or proof of the pinned clean build environment.
Modbus has no source sample timestamps/history or atomic cross-device snapshot;
no guaranteed every-sample delivery or synchronized measurement time is asserted.

No SSH/SCP, deployment, remote package installation, physical/network configuration
operation, Core/Analytics modification, Git push or publication was performed.
Independent implementation review and final acceptance are recorded separately.

## Independent review correction

The [implementation review](2026-12-20-distributed-chiller-implementation-review.md)
identified DC-IR-01: devices already successful earlier in an interrupted cycle
were incorrectly marked skipped. The worker now marks only unattempted devices;
the failed attempted device and earlier successes are not skipped. A deterministic
regression and fresh focused verification passed. See the
[corrections report](2026-12-20-distributed-chiller-corrections-report.md).
Final packaging self-check also found a script default-YAML path regression for
non-editable installations (DC-IR-02). The wrapper now retains the original
script-relative defaults while delegating to packaged helpers. A relocated-package
subprocess regression and 64-case focused suite passed. The original reviewer
independently reran 64 cases in 1.18 seconds and closed DC-IR-02. Both findings are
independently closed; no remaining review blockers or proposed deferrals.

## Final engineering disposition

The separate [independent acceptance assessment](2026-12-20-distributed-chiller-final-acceptance.md)
accepts the local engineering scope as ready for subsequent human-led Pi deployment
and live network validation. Its final complete suite passed 225 tests with no
failures/skips and one existing warning. Both findings are independently closed;
no remaining blocker, material deviation or proposed deferral. Physical/platform
and fresh locked-install validation remain the documented operational boundary.
