# PR38-02 — Calendar candidate review atomicity

**Disposition:** PARTIAL — one functional repair and regression witness; no full PR38-02 closure. Baseline PR38-01 candidate `de0a08e12d766be22b1ee21b849abf6b8da1ac9c`, exact originally accepted Calendar store blob preserved in baseline inventory. No schema changes.

## Finding and repair

A normal approval previously committed the Calendar event in a separate transaction before recording the candidate decision and its audit. An interrupted synthetic review left a pending candidate with a committed event; the expected zero-event assertion failed on the pinned original source. The repair reserves the write transaction before reading pending state and reuses its connection for the existing event write. Event, review and audit commit together, or all roll back. Ordinary event and bounded batch paths still own their prior transaction boundaries. A previously inconsistent pending candidate with a pre-existing event is held for manual review rather than silently relabeled; no historical record is removed.

## Evidence

- Before repair: 2/3 selected synthetic review cases passed; interrupted review failed (expected no event, observed one).
- After repair: 5/5 new review cases: interruption/rollback and retry; success/reopen; conflicting second decision preserves prior outcome; duplicate concurrent review produces exactly one event; pre-existing event holds review for separate recovery.
- Existing Calendar, Financial and Identity store regression checks: 22/22. Total 27/27 selected checks with local synthetic temporary stores and audit hook refusing external network/subprocesses, DB access and writes outside fixture root.
- Existing native API authorization and per-route behavior need independent validation on the repaired candidate. Source-scope, stale-revision and revoked-grant behaviors, exact replay receipt semantics, integration and owner visual/host acceptance remain pending; none claimed passed by these fixtures.

No real accounts, production DB, external notifications, schema migration, real service changes, Actions dispatch or deployment. Restore prior code if needed through a separately reviewed branch change; do not attempt automatic data repair.

Next: finish remaining PR38-02 requirements or record blocked dependencies explicitly before moving to the next independent eligible transaction.
