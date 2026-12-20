# Distributed chiller: review correction

Date: 2026-12-20. Finding: **DC-IR-01** from the
[independent implementation review](2026-12-20-distributed-chiller-implementation-review.md).
Status: **DC-IR-01 and DC-IR-02 independently closed.** No remaining review blockers.

## Correction

The worker now tracks identities actually attempted in the current cycle.
Transport-error handling marks only the remaining unattempted devices as skipped.
Prior successes and the failed attempted device keep `skipped=False`. The next
attempt clears a previous skip flag. Success/failure counts, cursor advancement,
retained values, freshness and connection recovery are unchanged.

The regression reproduces the reviewer's scenario: successful supply acquisition
on unit 11, transport failure on return unit 14, then an interrupted cycle. It
asserts attempts `[11,14]`, supply successes 1 with no skip/failure, return failures
1 with no skip, and three unattempted devices skipped with no fabricated attempts
or failures. The client is closed. No network is needed for this deterministic
boundary case; the existing real-TCP tests remain alongside it.

Documented the flag's meaning in the operating guide. No material deviation or
scope deferral was needed.

## Local verification

```bash
.venv/bin/pytest -q tests/unit/test_remote_runtime.py tests/unit/test_remote_configuration.py tests/integration/test_remote_acquisition.py tests/unit/test_modbus_clients.py tests/unit/test_expanded_clients.py
```

**67 passed in 13.58 seconds.** This includes the focused correction, expanded
configuration validation, existing independent client compatibility and real
loopback acquisition/failure/shutdown tests. The earlier complete regression was
220 passed; final independent acceptance will identify its own final-tree checks.
No external operations or changes to Core/Analytics were performed.

## Independent closure

The original implementation reviewer checked the correction and independently
reran correction/configuration/client tests: **63 passed in 1.03 seconds**.
The reviewer confirmed cursor fairness, freshness and counts preserved and
recorded readiness for independent final acceptance in the implementation review.

## Additional CLI default-path compatibility correction (DC-IR-02)

During final self-check, the primary agent identified that the packaged reader's
default configuration path depends on where the package is installed. Importing
that default directly in the existing script would break its original default
YAML selection after a non-editable wheel installation, although editable/source
operation passed. This is a confirmed utility compatibility issue within scope.

The thin `scripts/read_modbus.py` wrapper now retains its original script-relative
default path. Its loader delegates to the shared implementation with an explicit
path; its argument helper delegates and then supplies the script's original parser
default. Existing monitor imports use the same compatible wrapper. Decoding,
grouping, client construction and acquisition remain shared.

A regression copies the actual package into a separate temporary library tree,
imports it from outside the repository, executes the existing script exports,
and checks that default loading and argument parsing still select the repository's
legacy YAML. This needs no sockets, builds or external dependencies.

Configuration/client/both-correction tests: **64 passed in 1.27 seconds**.
The original reviewer independently checked the relocated-package case and
compatibility suite: **64 passed in 1.18 seconds**, with clean whitespace checks.
DC-IR-02 is closed, with shared acquisition logic preserved. Both corrections
are independently closed before final acceptance; neither is an open deferral.
