# PR33 Transaction 250 — LT-AUDIT-MIG-241 / CAP-241 Cross-Regression Runner

**Disposition:** IMPLEMENTED_GATED_OPERATOR_RUNNER / NOT_EXECUTED / SOURCE_PARITY_PENDING  
**Source:** Learning Thor C03 local repair and cross-regression obligations  
**Date:** 2026-10-18

## Cross-owner fixture plan

CAP-238 provides local fault routing and related cross-domain scopes. CAP-239 pins eight checked-in native unittest baseline definitions, and CAP-240 provides one-Fixture operator-gated focused execution. CAP-241 composes these with explicit logical-scope mapping, including `EVIDENCE_PROVENANCE → PROVENANCE` and `PERSISTENCE → RUNTIME`. Duplicate mapped owners are removed, order is stable, and an unknown scope, drifted fixture, or fewer than two mapped test suites fails closed. **Mapping a logical scope to a native test module does not prove C03 behavioral parity or independent cross-domain coverage.**

## Execution and safety boundaries

`services/system/msc_cross_regression_runner.py` offers nonexecuting default CLI and `GET /api/repair/cross-regression/preview` (three bounded enum query labels). No HTTP execution or GitHub Actions trigger. An explicit operator CLI `--execute` needs an absolute staged working tree containing the CAP-240 marker, independently isolated operating system/network environment, all fixture pins verified before *any* test launches, `REPRODUCED` claim, operator acknowledgement and separate safety acknowledgement for sensitive faults. Execution calls CAP-240 for each mapped owner sequentially with bounded timeouts and stops at the first failed/zero-test/timed-out child. No dynamic shell commands, caller-controlled test files, raw stdout/stderr or implicit source state changes by the coordinator.

The local all-pass status `ALL_LOCAL_SUITES_PASSED_UNVERIFIED` never asserts source-project C03 parity, root cause fixed, cross-regression acceptance, owner/safety authority, side effects absent, live validation, or freeze clearance. The staged marker is not OS/network isolation; tests may mutate their separately isolated staging environment.

Added `tests/test_cross_regression_runner.py` (32 mocked/nonexecuting regression fixtures), updated migration ledgers, and this receipt. **No actual regression suites or GitHub Actions were run in this transaction.**

## Open validation obligations

Private representative C03 fixture parity, meaningful cross-system coverage, actual safely isolated local execution and durable receipt, owner-approved fixture and repair decisions, side-effect audits, pending live validation, migration-freeze defect closure and full 00–255 verification remain **UNVERIFIED**. Previous owner-triggered verification run #14 is still **FAILED**; separate CAP-224 JS trajectory mismatch is open.

**Next:** transaction 251 — Pending-live-validation state. Stop after 250.
