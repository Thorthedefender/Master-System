# PR36 workstream 06 — Relational memory acceptance report

**Implementation checkpoint 251–300; executable and production acceptance pending.**

The new scoped technical relational memory extension keeps original relationship assertions authoritative. An independently provisioned per-occurrence destination grant, exact source identity/revision and current graph eligibility are required. Explicit preview-bound review, an atomic decision receipt and a durable pull-and-ack notification record prevent silent automatic approval or duplicate logical conversion. Withdrawn, stale, expired, conflicting and unverified source records are excluded from current reads. This is a non-person technical extension, not a migration of existing personal or calibration records.

| Measurement | Fresh baseline | Fresh after |
|---|---|---|
| Eligible unique authorized assertions | Not measured | Not measured |
| Accepted eligible unique assertions | Not measured | Not measured |
| Eligible conversion rate | Not measured | Not measured |
| Held, pending, declined, retired and failed counts | Not measured | Not measured |
| Legacy unverified/missing-source inventory | Not measured | Not measured |
| Notification backlog and acknowledgement | Not measured | Not measured |
| Synthetic conversion and retrieval latency | Not measured | Not measured |

The historical zero-relational-memory observation is not a verified current value. Zero current eligible assertions, a denied scope, an unavailable service and a zero acceptance rate are distinct. The denominator is unique eligible assertions for the current exact destination grants, not raw fabric events. An empty denominator yields an undefined rate, not a success or failure percentage.

## Verification gates

Commands (not executed):
- `python -m unittest discover -s tests -p 'test_pr36_technical_relationships.py'`
- `python -m unittest discover -s tests -p 'test_pr36_technical_relational_memory.py'`
- `python -m unittest discover -s tests -p 'test_pr36_legacy_relational_memory_audit.py'`
- `python -m scripts.bench_pr36_technical_relational_memory --size 100`
- `python -m scripts.bench_pr36_technical_relational_memory --size 999`
- `python -m ops.maintenance.msc_legacy_relational_memory_audit /path/to/authorized/memory-fabric-copy.sqlite3`

Verify synthetic fixtures, two startups and rollback on authorized historical copies, current scope/revocation boundaries, browser empty-state and history behavior, fault recovery, benchmark measurements and current reconciliation counters before acceptance.

Residual limitations: notification pull/ack is implemented, but no native downstream consumer or external delivery verification exists; recovery is explicit retry/poll, not an unattended worker. No auxiliary technical search/cache is used; native Memory Fabric integration is pending. Legacy inventory is read-only and all legacy evidence remains unverified for this extension; actual native migration and authorization review are not implemented. No physical erasure, production data conversion, merge or deployment. Local git ls-remote failed with Could not resolve host: github.com; no test or benchmark execution claimed. No manual GitHub Actions dispatched.
