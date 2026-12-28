# PR33 Transaction 253 — LT-AUDIT-MIG-001 / CAP-001 Growth Engine V2 Command API

**Disposition:** IMPLEMENTED_GUARDED_NATIVE_COMMAND / HISTORICAL_PARITY_UNVERIFIED / ACCEPTANCE_PENDING
**Date:** 2026-10-18
**Source:** Learning Thor C02/C03 Cold-Start Runtime Contract v1.1

## Implementation
Exact `Run Growth Engine V2.` command through `POST /api/relational/runtime/growth-engine-v2/execute`. Only `command`, `relation_id` and boolean `confirm_execute: true` are allowed. The existing relational mutation role policy applies; operator acknowledgement is **not** independent proof of authenticated owner acceptance. No implicit invocation, aliases, user-supplied dates, metadata, evidence, receipt overrides, or migration ingest.

The CAP-001 dispatcher uses the America/Chicago day and invokes the existing `RELATIONAL_RUNTIME.cold_start`, not a duplicate engine. Native runtime owns boot preflight, analytic ordering, feature/dashboard states, persistence, writeback, readback and consistency. Success requires native PASS with bound run/relation/day, both boot and writeback receipts, and explicit consistency PASS. Incomplete native status is reported `NATIVE_RESULT_UNVERIFIED`, with no fabricated receipt. Readback remains `GET /api/relational/runtime/runs/{run_id}`.

Added mocked/nonexecuting `tests/test_growth_engine_v2_command.py` and canonical route contract entry. Tests **not run** in this commit; no GitHub Actions started.

## Unverified
Actual host live run, source C02/C03 semantic/output parity, independent operator authentication where deployment role checks are disabled, owner acceptance, private fixture parity, and final full 00–255 executable validation. Previous owner-triggered run #14 remains FAILED; CAP-224 trajectory JS mismatch is separately outstanding.

**Next:** transaction 254 — Morning-start alias. Stop after transaction 253.
