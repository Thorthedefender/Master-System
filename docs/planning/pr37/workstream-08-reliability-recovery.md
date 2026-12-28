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

## Heavy engineering packages — mandatory scope per transaction

Each package extends, rather than replaces, its original acceptance criterion. Investigate the named failure modes in native paths; repair confirmed defects and implement missing upgrades, preserve verified existing behavior, and run the specified negative/fault scenario. Record before/after evidence, regression and compatibility tests, affected paths, version/permission boundaries, migration or rollback impact, and measurable limits. Missing evidence remains partial or blocked.

| Transaction | Repair investigation and correction | Major upgrade deliverable | Required adverse scenario / evidence |
|---|---|---|---|
| PR37-351 | Audit broad exception classes, misleading success and unclassified retries | Canonical typed fault registry with severity, affected capability and recovery eligibility | Unknown error enters manual triage, not transient retry |
| PR37-352 | Find fault ownership guessed from message text or obsolete routes | Resolve actual registered owner, scope and dependency impact with typed handoff | Unknown owner yields explicit triage without arbitrary repair |
| PR37-353 | Audit liveness conflated with readiness and stale dependency probes | Versioned probe contracts, deadlines, freshness and degraded capability reporting | Process alive with failed database reports not-ready for writes |
| PR37-354 | Find unrelated incidents grouped by generic message or shared timestamp | Correlation graph linking actual operation, component and parent cause | Same text across independent operations stays separate |
| PR37-355 | Audit identical errors flooding incident store and notification queue | Stable scoped fingerprint, bounded occurrence aggregation and escalation hysteresis | Fault storm retains count and distinct changes without unbounded records |
| PR37-356 | Find incidents closed before verification or reopened without revision | Durable detected/triaged/contained/recovered/verified lifecycle and transition fence | Executed repair without postcondition remains unverified |
| PR37-357 | Audit severity guessed from exception name and unknown impact minimized | Impact/evidence-based severity policy with conservative escalation | Unmeasured high-impact scope triggers review |
| PR37-358 | Find unsupported recovery-time promises and no measured data preservation targets | Define owner-reviewed recovery time/data-loss objectives per capability and benchmark protocol | Synthetic recovery reports actual duration and data checks against declared target |
| PR37-359 | Audit recovery paths invoking unapproved or unsuitable actions | Typed recovery decision tree bound to registered action, prerequisites and grant | Unknown/nonreversible action held for review |
| PR37-360 | Find arbitrary recovery commands and missing effect definitions | Versioned reversible recovery catalog with exact scope, owner and postconditions | Unregistered command cannot become repair execution |
| PR37-361 | Audit recovery preview ignoring active workers, backup and revision | Read-only scoped preflight, quiescence and backup evidence with digest fence | Change state after preview; recovery denied |
| PR37-362 | Find repeated incident repair keys causing duplicate effects | Durable operation digest and idempotent effect receipts | Concurrent duplicate recovery has one valid effect |
| PR37-363 | Audit retry budget reset per process or incident alias | Persistent per-incident/component cap and owner recovery gate | Restart or requeue preserves exhausted budget |
| PR37-364 | Find high-frequency repair loops and simultaneous component restart storms | Capped backoff, jitter, circuit/hysteresis and bounded concurrency | Repeated transient faults stay within rate and attempt caps |
| PR37-365 | Audit late recovery completion overwriting newer healthy state | Lease generation and expected-revision commit fence | Expired repair worker cannot overwrite verified new state |
| PR37-366 | Find crash during recovery losing phase/effect identity | Durable stage checkpoints, reconciliation of uncertain effect and safe resume | Kill before dispatch and after commit; no duplicate correction |
| PR37-367 | Audit repair execution treated as resolved incident without evidence | Independent postcondition verification with bounded retries and typed unresolved result | Recovery command succeeds but health remains bad; no closure |
| PR37-368 | Find opaque failure notices omitting exact blockers and prior attempts | Redacted incident detail, actionable prerequisites and scoped recovery preview | Owner can identify held operation without sensitive payload |
| PR37-369 | Audit autonomous restart impacting unapproved components or active effects | Preauthorized restart allowlist, drain/lease/quiescence and dependency checks | In-flight uncertain write blocks unsafe restart |
| PR37-370 | Find startup blindly requeueing interrupted leases and dispatched operations | Native restart reconciliation scan with phase-aware holds and verified receipt join | Crash after send; restart does not repeat external effect |
| PR37-371 | Audit malformed row causing global startup failure or destructive reset fallback | Scope-aware persisted validation/quarantine and read-only degraded mode | Corrupt fixture isolated, unaffected data readable, no automatic deletion |
| PR37-372 | Find incomplete integrity checks and validation opening stores writable | Approved read-only database integrity/FK preflight and explicit blocked result | Corrupt/locked store cannot proceed to unsafe mutation |
| PR37-373 | Audit unbounded SQLite busy waits or retries without telemetry | Bound lock timeout/backoff, contention metrics and typed error handling | Competing writer yields bounded wait and no lost committed record |
| PR37-374 | Find disk admission ignoring staged source copies and transaction overhead | Measured reserve and conservative write estimate integrated at native intake | Synthetic low space refuses new write; source and receipts intact |
| PR37-375 | Audit unbounded workers under memory pressure or health process starved | Resource monitor with hysteresis, worker throttle and protected health capacity | Injected memory pressure limits workers and keeps status responsive |
| PR37-376 | Find fallback returning fake success or weakening required policy | Capability-specific degraded path preserving authorization and uncertainty | Required dependency fails; only independent permitted work continues |
| PR37-377 | Audit network timeout treated as definite no-effect | Classify pre-send versus uncertain dispatch, reconcile remote receipt before retry | Lost response after effect held until verified |
| PR37-378 | Find partial multi-store effect hidden by generic rollback claim | Durable effect/compensation plan and independently verified correction receipts | Inject failure after first commit; exact partial state and recovery recorded |
| PR37-379 | Audit journal cursor loss and committed intent missing after crash | Atomic native outbox/checkpoint persistence and bounded reconciliation | Crash around commit; no lost committed event or duplicate verified effect |
| PR37-380 | Find wall-clock jumps expiring all leases or causing repeated scheduled work | Monotonic durations, UTC persisted timestamps and conservative uncertainty recovery | Forward/backward clock jump preserves bounded dispatch and fencing |
| PR37-381 | Audit config activation failure leaving mixed old/new settings | Atomic revision activation and fenced last-known-good recovery | Fault mid-activation leaves prior config; concurrent newer revision preserved |
| PR37-382 | Find schema migration assumes columns/indexes exist in historical databases | Read-only legacy schema inventory and ordered migration prerequisites | Fixture missing required old columns migrates safely or fails explicitly |
| PR37-383 | Audit interrupted migration repeating destructive step or duplicating records | Idempotent migration journal and transaction/restart boundaries | Kill during each migration stage; original IDs and counts preserved |
| PR37-384 | Find rollback startup test mistaken for rollback-write compatibility | Separate isolated old/candidate startup and authorized compatible write/return checks | Old runtime writes permitted fixture operation only if compatibility proven; no live claim |
| PR37-385 | Audit backup hashes missing stores and incomplete manifests accepted | Canonical required-store manifest, integrity verification and failure receipts | Tamper one backup or omit required store; restore blocked |
| PR37-386 | Find restore targeting active path or overwriting newer state | Isolated restore target, verification and explicit promotion boundary | Restore fixture without touching active state; parity evidence captured |
| PR37-387 | Audit recovery procedure without exact dependencies, rollback or owner gates | Versioned runbook with preflight, backup/restore, health, verification and abort steps | Tabletop test each documented failure and decision point |
| PR37-388 | Find dashboard stale backup timestamps and false recovery completion | Native incident and backup/restore readiness view with source age and unresolved effects | Missing restore proof cannot display fully ready |
| PR37-389 | Audit focused runner executing changed/unpinned fixture or zero tests marked pass | Preserve pin/owner gates and wire actual scoped runner with bounded output/time | Pin drift, missing approval and zero collected tests fail closed |
| PR37-390 | Find cross-regression dependency suite omitted or continuing after failure | Ordered pinned native suite graph, aggregate timeout and stop-on-failure receipt | Fail middle suite; later suites not launched |
| PR37-391 | Audit fixture changes invalidating registry pins or auto-repinning unreviewed code | Explicit reviewed old/new blob update process and exact hash verification | Modified fixture blocks runner until reviewed repin; other guards unchanged |
| PR37-392 | Trace secrets, source text and private intermediate diagnostics into logs | Structured reason codes, redacted bounded diagnostics and output hashing | Synthetic secret absent in errors, reports and runner summaries |
| PR37-393 | Find synthetic benchmarks reported as Tower/live validation | Typed evidence class, environment/revision/workload metadata and explicit acceptance status | Fixture receipt cannot satisfy live-host requirement |
| PR37-394 | Audit reliance on clean mocks that skip actual crash and contention behavior | Deterministic isolated fault harness for worker death, denial, corrupt input, lock and timeout | Each injected fault exercises native failure path and receipt |
| PR37-395 | Find concurrent repair overwriting newer state or resetting retry budget | Race fixtures around claim/preview/commit, revision fencing and invariant assertions | Two repairs compete; stale one rejected, attempts preserved |
| PR37-396 | Audit long-run recovery tests without unresolved-state reconciliation | Bounded mixed workload soak with fault schedule, resource samples and final receipt inventory | All effects classified verified/held/failed; no hidden active lease |
| PR37-397 | Find shutdown abandoning active work while reporting clean stop | Durable drain/checkpoint protocol with deadline and unresolved effect list | Kill or timeout during drain; restart reconciles exact state |
| PR37-398 | Audit release health inferred from green CI or desired commit | Owner-approved Tower actual image, readiness, database integrity and queue-progress checklist | Host evidence records actual revision and time; no access means blocked |
| PR37-399 | Find rollback-readiness claim missing restore or write compatibility proof | Separate migration/startup/restore/write evidence and explicit residual blockers | Rollback-write test either independently passes or remains unverified |
| PR37-400 | Audit reliability acceptance without measured recovery or preservation | Native and synthetic recovery evidence matrix with measured timing, counts and remaining host/owner gates | Every recovery scenario has actual outcome and unresolved limitation |
