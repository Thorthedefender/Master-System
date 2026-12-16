# PR33 Transaction 249 — LT-AUDIT-MIG-240 / CAP-240 Focused Regression Runner

**Disposition:** IMPLEMENTED_EXPLICIT_CLI_RUNNER / NOT_EXECUTED / SOURCE_PARITY_PENDING  
**Date:** 2026-10-18  
**Source:** Learning Thor C03

CAP-238 routes a declared local fault to one of eight native MSC owners, and CAP-239 identifies the corresponding single Git-pinned unittest fixture. CAP-240 implements the operator-triggered local runner in `services/system/msc_focused_regression_runner.py`. Default CLI and `GET /api/repair/focused-regression/preview` return a plan only. **No HTTP execution endpoint** and **no GitHub Actions**.

### Execution safeguards
One allowlisted pinned test filename is selected by the router, never by free-form caller paths or shell commands. Explicit `--execute` requires a distinct absolute staged working tree containing the designated marker (a safeguard, **not OS/network isolation**), declared `REPRODUCED` claim, matching Git object pin, `--operator-acknowledged` and `--safety-acknowledged` for source-integrity/consent/cross-scope faults. Tests run as a single local `python -m unittest discover` process with 5–180 second timeout, inherited credentials excluded from child env, stdin closed, and only exit/count/hashed output returned (no raw fixture output).

A nonzero exit, zero tests, timeout, spawn failure, missing stage, missing owner acknowledgement or mismatched pin cannot be marked as `LOCAL_SUITE_PASSED`. Even a reported local PASS is not source parity, independently established reproduction, owner authority, cross regression, live acceptance or migration-freeze resolution.

Dedicated test source `tests/test_focused_regression_runner.py` adds 30 mocked fixture tests; the ledger and this receipt document exact bounds. Neither focused suites nor GitHub Actions were executed in this PR transaction.

**UNVERIFIED:** private C03 behavioral parity, actual staged test run and authentic result receipt, OS/network isolation, complete dependency pinning, safety and owner review, cross-system regression, live validation and final 00–255 acceptance. Historical run #14 remains FAILED; CAP-224 trajectory UI defect remains independent.

**Next:** 250 — LT-AUDIT-MIG-241, Cross-regression runner. Stop after 249.
