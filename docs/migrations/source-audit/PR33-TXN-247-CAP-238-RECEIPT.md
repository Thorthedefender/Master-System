# PR33 Transaction 247 — LT-AUDIT-MIG-238 / CAP-238 Local-Fault Router

**Disposition:** IMPLEMENTED_PURE_ROUTING / EXECUTION_NOT_AUTHORIZED / SOURCE_PARITY_PENDING / ACCEPTANCE_PENDING  
**Source:** Learning Thor C03 — local-fault router  
**Date:** 2026-10-18

## Foundation and bounded implementation

Native MSC domain directories already own ingest, relational, identity, learning, provenance, master runtime, migration and connector concerns. `services/system/msc_local_fault_router.py` provides an exact-enum, side-effect-free local-fault router with eight distinct ownership lanes, ten supported fault classes and deterministic status transitions. One local owner is chosen without scanning other project data or interpreting arbitrary prose. Unknown owners and classifications remain unrouteable, requiring manual triage.

Each output distinguishes reported reproduction from verified reproduction, includes a scoped *planned* regression inventory, and retains explicit pending states for CAP-239 fixture registration, CAP-240 focused execution, CAP-241 cross execution, CAP-242 live validation and CAP-243 freeze disposition. Safety faults recommend owner-controlled freeze review but never change the freeze, consent gates, evidence, or runtime. No shell, mutation, auto-test, automatic repair, claim of passing regression or approval bypass is enabled.

`POST /api/repair/local-fault/preview` performs the pure routing preview; it requires exactly three bounded enum strings (`subsystem`, `fault_kind`, `reproduction`), rejects extra private payloads and does not return input source references, stack traces, secrets or personal identifiers. Added `tests/test_local_fault_router.py` with 25 focused fixtures; both ledgers record this receipt. Commit includes `[skip ci]`; **no GitHub Actions started**.

## Outstanding validation

Private C03 behavioral parity, actual source-verified fault evidence, fixture registration, focused/cross-run execution, fix implementation, side-effect audits, live validation, migration-freeze/owner disposition, native durable receipt and 00–255 batch acceptance remain **UNVERIFIED**. Previous owner-triggered run #14 remains **FAILED**. CAP-224 trajectory UI regression remains separately open.

**Next:** transaction 248 — Regression fixture registry. Stop after 247.
