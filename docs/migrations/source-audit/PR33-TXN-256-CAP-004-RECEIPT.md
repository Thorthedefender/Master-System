# PR33 Transaction 256 — LT-AUDIT-MIG-004 / CAP-004 Run Naughty Test command

**Disposition:** IMPLEMENTED_GUARDED_NATIVE_SIMULATOR_COMMAND / SOURCE_PARITY_UNVERIFIED / ACCEPTANCE_PENDING
**Date:** 2026-10-18
**Source:** Learning Thor C08 and Volume 01 CMD-005; Volume 02 CAP-004.

## Implementation

`POST /api/relational/simulator/naughty-test/command` accepts **exactly** `command: "Run Naughty Test"`, `relation_id`, `request_id` and literal Boolean `confirm_execute: true`, under the current relational mutation role policy. The command is not generalized natural-language interpretation. `Run the Naughty Test`, implicit `run that back again`, EOD/morning, unknown commands, unbounded input, non-Boolean acknowledgement, and unrecognized fields are rejected before simulator invocation. The authenticated device header, when present, is the actor context; an unverified fallback operator label does not prove owner identity.

`services/system/msc_naughty_test_command.py` calls MSC-owned CAP-200 `resolve` with **no user-selected profile**, requiring native receipt readback and `RESOLVED_CURRENT_COMPATIBLE_HEADS`. Missing/stale/incompatible inputs leave only a CAP-200 diagnostic receipt and a clearly blocked command result; they **never launch Monte Carlo**. When ready it calls CAP-202 `run` with a scoped deterministic request identity to execute the existing production-only **1,000,000-draw** seeded CAP-201 core, not a new sampler. It requires native CAP-202 receipt identity, exact draw count, non-test production mode and verified readback before CAP-208 `run` verifies the seeded result's simulator-visible zero mutation. Each component retains its own durable receipts and retry semantics; the command does not fabricate success after any native failure.

Only after CAP-200, CAP-202 and CAP-208 verification may the command report `NATIVE_SIMULATION_VERIFIED`. The response is compact, containing receipt IDs, run ID, fixed draw count and boundaries — not unreviewed model findings. All simulation output remains **TIER3 / MODEL-DERIVED**, never source evidence, consent, formal wall movement, a real person's outcome probability, automatic behavior or calibration promotion. CAP-208 proof pertains only to its **simulator-visible frozen authority snapshot**, not global absence of concurrent writers. CAP-203–207 remain distinct analytic/receipt contracts, not newly certified by this dispatcher.

A separate `tests/test_naughty_test_command.py` contains **14 mocked/nonexecuting** boundary cases including current-head failures, run-size/test-mode rejection, zero-mutation failure, strict command/confirmation, scoped idempotency, routing and authority. Tests **not executed** and **no GitHub Actions launched**.

## Still unverified

Historical C08 source-case parity and full simulator reporting, independently authenticated operator/owner acceptance, actual production-sized host run and performance, CAP-203–207 aggregate verification, final 00–255 verification acceptance and unresolved separate CAP-224 trajectory frontend error. Previous verification #14 remains FAILED. There is no evidence that native end-to-end runtime passed on this change.

**Next:** transaction 257 — `Run that back again` contextual rerun. Stop after 256.
