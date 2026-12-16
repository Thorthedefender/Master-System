# Workstream 8 — Self-diagnostics, fault recovery and continuity

**PR37-351–PR37-400 · 50 major targets · OPEN**

Original scope trace: Reliability; failure recovery; workload hardening.

Candidate surfaces to inspect: services/system/msc_local_fault_router.py; msc_focused_regression_runner.py; msc_cross_regression_runner.py; msc_regression_fixture_registry.py; ops/maintenance; ops/auto-update.

Master AI is the active system-wide intelligence responsible for the entire operational MSC project, not a parallel AI service. Lab AI is the separate sandbox for simulators, experiments and eventual self-building. PR37 includes Master-side Lab discovery, authorized request/response contracts, evidence review and promotion governance only; Lab internal development is out of scope. No unapproved production self-modification, expanded data access, autonomous approval, or weakened PR36 safeguards. Proposed repair targets are not assertions of confirmed defects. Inspect native implementation first; if existing behavior satisfies the criterion, verify and document rather than duplicate it.

| Transaction | Major fix / upgrade | Proposed minimum acceptance criterion | Status |
|---|---|---|---|
| PR37-351 | Unified fault taxonomy | Stable typed severity and eligibility; unknown not autoretried. | OPEN |
| PR37-352 | Fault owner routing | Actual owner and scope or manual triage. | OPEN |
| PR37-353 | Health probe contract | Liveness, readiness, dependencies and degraded capabilities separately measured. | OPEN |
| PR37-354 | Fault correlation | Causal identifiers group related failures, not text alone. | OPEN |
| PR37-355 | Incident deduplication | Repeated fault increments bounded occurrence count. | OPEN |
| PR37-356 | Incident state machine | Detected, triaged, contained, recovered and verified with evidence. | OPEN |
| PR37-357 | Severity policy | Impact and uncertainty drive escalation. | OPEN |
| PR37-358 | Recovery objective definition | Owner-reviewed time/data-loss targets measured against fixtures. | OPEN |
| PR37-359 | Recovery decision tree | Authorized actions and prerequisites only. | OPEN |
| PR37-360 | Recovery action catalog | Versioned reversible action, effects, constraints and owner. | OPEN |
| PR37-361 | Recovery preflight | Exact revision, health, scope and backup requirement before mutation. | OPEN |
| PR37-362 | Recovery idempotency | Same key and payload same receipt; altered conflict. | OPEN |
| PR37-363 | Recovery budget | Per-incident/component cap; exhaustion requires review. | OPEN |
| PR37-364 | Repair backoff | Bounded jitter and breaker prevent storms. | OPEN |
| PR37-365 | Recovery fencing | Stale recovery worker cannot commit. | OPEN |
| PR37-366 | Interrupted recovery | Resume durable checkpoint; uncertain effect reconciled. | OPEN |
| PR37-367 | Recovery postconditions | Execution alone never labeled recovered. | OPEN |
| PR37-368 | Escalation view | Exact blockers, attempted actions and safe alternatives. | OPEN |
| PR37-369 | Restart authorization | Only preauthorized service restart with quiescence checks. | OPEN |
| PR37-370 | Restart reconciliation | Interrupted leases and effects resolved without duplicate send. | OPEN |
| PR37-371 | Startup corruption isolation | Malformed persisted state scoped; no destructive automatic reset. | OPEN |
| PR37-372 | Database integrity preflight | Approved read-only integrity/FK checks block unsafe writes. | OPEN |
| PR37-373 | Database contention | Bound busy retries and expose lock pressure. | OPEN |
| PR37-374 | Disk exhaustion control | Reserve preflight protects existing source and receipts. | OPEN |
| PR37-375 | Memory pressure controls | Throttle workers; retain health response. | OPEN |
| PR37-376 | Dependency outage fallback | Approved degraded behavior, no false success. | OPEN |
| PR37-377 | Network partition reconciliation | Differentiate failed connection and uncertain commit. | OPEN |
| PR37-378 | Partial write recovery | Fault injection proves rollback or explicit repair receipt. | OPEN |
| PR37-379 | Journal crash continuity | Durable outbox and cursor survive process death. | OPEN |
| PR37-380 | Clock jump resilience | Forward/backward jumps do not create runaway scheduling. | OPEN |
| PR37-381 | Configuration recovery | Failed activation restores prior revision and reports active state. | OPEN |
| PR37-382 | Migration preflight | Verify historical schema, indexes, columns and counts. | OPEN |
| PR37-383 | Migration restart test | Interrupt and restart; original IDs retained. | OPEN |
| PR37-384 | Rollback compatibility | Old runtime starts on isolated migrated state; permitted rollback writes tested separately. | OPEN |
| PR37-385 | Backup integrity | Manifest enumerates/hashes stores; mismatch blocks restore. | OPEN |
| PR37-386 | Isolated restore drill | Restore into separate target and verify data/invariants. | OPEN |
| PR37-387 | Disaster recovery procedure | Ordered backup, restore, health and rollback owner gates. | OPEN |
| PR37-388 | Recovery dashboard | Last verified backup/restore, unresolved effects and blockers. | OPEN |
| PR37-389 | Focused regression wiring | Pinned fixture and execution grant; zero tests not pass. | OPEN |
| PR37-390 | Cross-regression wiring | Serial dependency suites, timeout and stop-on-failure. | OPEN |
| PR37-391 | Fixture pin governance | Review changes and explicitly re-pin; drift remains blocked. | OPEN |
| PR37-392 | Diagnostic redaction | Synthetic secrets and protected payload absent from output. | OPEN |
| PR37-393 | Live/synthetic evidence labels | Host measurement not inferred from fixture. | OPEN |
| PR37-394 | Fault injection harness | Process death, malformed data, denial, locks and timeouts deterministic. | OPEN |
| PR37-395 | Recovery races | Competing repair cannot overwrite newer state or reset budget. | OPEN |
| PR37-396 | Bounded recovery soak | Mixed faults reconciled with resource/error evidence. | OPEN |
| PR37-397 | Shutdown continuity | Drain/checkpoint, unresolved in-flight not false success. | OPEN |
| PR37-398 | Tower health verification | Owner-approved actual revision, readiness, data and queue progress. | OPEN |
| PR37-399 | Rollback readiness gate | Isolated proof and remaining live-write limits separately documented. | OPEN |
| PR37-400 | Reliability acceptance | Measured recovery time, preservation and actual owner evidence. | OPEN |

## Evidence

Record inspected baseline, observed defect or upgrade rationale, changed paths or verified no-change finding, commit, test and measured result, dependencies and limitations per transaction. No live effect without authorization. See [master ledger](README.md).
