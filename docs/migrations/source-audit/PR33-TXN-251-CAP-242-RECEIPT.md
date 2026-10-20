# PR33 Transaction 251 — LT-AUDIT-MIG-242 / CAP-242 Pending-Live-Validation State

**Disposition:** IMPLEMENTED_DURABLE_PENDING_STATE / OWNER_APPROVAL_PENDING / LIVE_EVIDENCE_NOT_VERIFIED  
**Source:** Learning Thor C03 — pending-live-validation  
**Date:** 2026-10-18

## Reconciliation and new state

CAP-238 local-fault routing, CAP-239 pinned native fixtures, CAP-240 focused runner, and CAP-241 cross-runner do not establish native live validation or a source-authenticated repair PASS. `services/system/msc_pending_live_validation.py` adds an independent SQLite ledger under MSC Runtime / Persistence, with locally generated opaque case IDs and exact allowlisted CAP-238 owner/fault keys. It persists event history for registration, declared observation and deferral, and allows bounded list/get/history readback. Case states cannot become PASS, RESOLVED, ACCEPTED, CLOSED or migration-freeze-cleared; the *most optimistic* observation label remains **OBSERVATION_RECORDED_UNVERIFIED**.

A local-only CLI with explicit operator acknowledgement allows registering, recording categorical observations, or deferring a case. This is self-declaration, *not* authenticated owner identity or proof that the system queried live telemetry. Only short enumerated categories are persisted; no private message/source values, files, stack traces, identifiers, hashes, correction contents or raw output are accepted. No independent evidence, consent gates, actual repairs, legacy owner authority or freeze states are modified. The separate runtime `GET /api/repair/pending-live-validations` is read-only, owner-role-policy guarded and bounded to 200 cases.

Dedicated tests `tests/test_pending_live_validation.py` (31 methods) cover durable restarts, append-only history, fake PASS refusal, operator gate, deferred and conflicting observations, query bounds and no runner invocation. Test methods were added **but not run**; no GitHub Actions executed. Note that the database's append-only behavior is an application contract, not independently verified cryptographic tamper protection.

## Outstanding debt

Real live observation sources, source-project C03 behavioral parity, owner identity verification and approval, live replay/date/knowledge-cutoff verification, actual CAP-240/241 fixture PASS and side-effect checks, secure deployment of the CLI, durable native backup/restore acceptance, CAP-243 freeze-defect handling and full 00–255 verification remain **UNVERIFIED**. Historical owner run #14 remains FAILED; CAP-224 JS index mismatch remains separate.

**Next:** transaction 252 — Migration-freeze defect register. Stop after 251.
