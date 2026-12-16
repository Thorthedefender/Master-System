# Workstream 10 — Performance, scalability and operational acceptance

**PR37-451–PR37-500 · 50 major targets · OPEN**

Original scope trace: Workload hardening; reliability; release verification.

Candidate surfaces to inspect: scripts; tests; .github/workflows; ops/maintenance; ops/auto-update; docker-compose.yml; Dockerfile; server_runtime.py.

Master AI is the active system-wide intelligence responsible for the entire operational MSC project, not a parallel AI service. Lab AI is the separate sandbox for simulators, experiments and eventual self-building. PR37 includes Master-side Lab discovery, authorized request/response contracts, evidence review and promotion governance only; Lab internal development is out of scope. No unapproved production self-modification, expanded data access, autonomous approval, or weakened PR36 safeguards. Proposed repair targets are not assertions of confirmed defects. Inspect native implementation first; if existing behavior satisfies the criterion, verify and document rather than duplicate it.

| Transaction | Major fix / upgrade | Proposed minimum acceptance criterion | Status |
|---|---|---|---|
| PR37-451 | Performance baseline protocol | Revision, host resources, workload, duration and metrics; live/synthetic separate. | OPEN |
| PR37-452 | End-to-end cycle benchmark | Median and tail latency for repeatable reasoning-to-result workload. | OPEN |
| PR37-453 | Cognitive stage profiling | CPU/time attribution to retrieval, reasoning, verification and execution. | OPEN |
| PR37-454 | Event volume baseline | Unique events, occurrences, duplicate ratio and bytes measured. | OPEN |
| PR37-455 | Queue age/throughput baseline | Arrival, completion, held and oldest age per subsystem. | OPEN |
| PR37-456 | Database query profiling | Identify costly plans and rows using representative fixture. | OPEN |
| PR37-457 | Measured index optimization | Demonstrate benefit, migration compatibility and write cost. | OPEN |
| PR37-458 | Bounded write batching | Transaction size and lock duration capped; receipts preserved. | OPEN |
| PR37-459 | Pagination scalability | Stable bounded ordering under concurrent insert. | OPEN |
| PR37-460 | Connection management | Bound lifetime/count; leak stress test. | OPEN |
| PR37-461 | Read cache correctness | Authorized revisioned result only; invalidation verified. | OPEN |
| PR37-462 | Cache capacity/eviction | Byte/count limits; mandatory constraints not silently dropped. | OPEN |
| PR37-463 | Allocation profiling | Peak RSS measured under fixed workload. | OPEN |
| PR37-464 | Long-run leak detection | Repeated bounded cycles track steady-state RSS and resources. | OPEN |
| PR37-465 | CPU scheduling controls | Limit intensive concurrency, yield under pressure. | OPEN |
| PR37-466 | Disk efficiency benchmark | Write amplification/staging cost measured; hashes preserved. | OPEN |
| PR37-467 | Disk reserve test | Admission stops before reserve exhausted. | OPEN |
| PR37-468 | Event fan-out optimization | Reduce duplicate processing without losing unique transitions. | OPEN |
| PR37-469 | Retry amplification benchmark | Failure injection confirms bounded attempts. | OPEN |
| PR37-470 | Scheduler scale test | Due selection/dispatch measured at increasing inventory sizes. | OPEN |
| PR37-471 | Context assembly benchmark | Retrieval cost, payload size and relevance under larger corpus. | OPEN |
| PR37-472 | Semantic retrieval benchmark | Authorized recall, latency and index footprint by scale. | OPEN |
| PR37-473 | Relational query benchmark | Depth/branching performance with enforced authorization. | OPEN |
| PR37-474 | Learning review benchmark | Intake, dedupe and pagination under increasing load. | OPEN |
| PR37-475 | Ingest-to-Master benchmark | Representative authorized synthetic downstream stage outcomes. | OPEN |
| PR37-476 | Tool invocation load | Synthetic adapter latency/faults with bounded concurrency. | OPEN |
| PR37-477 | Connector capacity fixture | Authenticated proxy and configured limits in isolation. | OPEN |
| PR37-478 | Control Center load test | Paged endpoint and UI rendering under large inventory. | OPEN |
| PR37-479 | Dashboard polling efficiency | Bound frequency/size; unchanged state avoids recomputation. | OPEN |
| PR37-480 | Maintenance cost measurement | Reconciliation, retention preview and probes within budget. | OPEN |
| PR37-481 | Pressure degradation benchmark | CPU/memory/disk constraints preserve priority and safe failure. | OPEN |
| PR37-482 | Mixed workload fairness | Concurrent ingest, memory, learning and reasoning starvation measured. | OPEN |
| PR37-483 | Cold startup benchmark | Migration and readiness included, cached start distinguished. | OPEN |
| PR37-484 | Restart reconciliation time | Measure recovery duration and unresolved effects. | OPEN |
| PR37-485 | Unattended run protocol | Approved duration, workload, caps and progress criteria. | OPEN |
| PR37-486 | Synthetic soak execution | Fixed duration, resource and error samples; no hidden stalled work. | OPEN |
| PR37-487 | Capacity envelope | Supported synthetic throughput and resource bounds from evidence. | OPEN |
| PR37-488 | Regression thresholds | Baseline-relative tolerances and absolute safety limits reviewed. | OPEN |
| PR37-489 | Benchmark reproducibility | Pinned seed, revision, environment, commands and bounded artifacts. | OPEN |
| PR37-490 | Master unit verification | New/changed suites zero failures/errors; skips explained. | OPEN |
| PR37-491 | Full existing regression | Ingest, root, fabric, connector and deployment suites on candidate. | OPEN |
| PR37-492 | Contract/static gate | Schema, syntax, route, migrations, scripts and ledger validation. | OPEN |
| PR37-493 | Historical migration test | Old/candidate images preserve persisted fixture IDs and restart. | OPEN |
| PR37-494 | Container/deployment tests | Build images and validate Compose, portable and Unraid entrypoints. | OPEN |
| PR37-495 | Security and fault suite | Run negative, authorization and injected failures with redacted evidence. | OPEN |
| PR37-496 | Transaction evidence completeness | Commit, checks, artifacts and outcome per transaction. | OPEN |
| PR37-497 | Host preflight and restore drill | Owner-approved inventory and isolated restore proof before release. | OPEN |
| PR37-498 | Live Master acceptance | Verify actual native paths, health and throughput on Tower after authorized deploy. | OPEN |
| PR37-499 | Residual gap review | Partial, blocked, deferred and verified separate; owner decides residual risk. | OPEN |
| PR37-500 | Final owner acceptance | Verified commit, CI, migration/rollback, live evidence and explicit approval; no auto-merge. | OPEN |

## Evidence

Record inspected baseline, observed defect or upgrade rationale, changed paths or verified no-change finding, commit, test and measured result, dependencies and limitations per transaction. No live effect without authorization. See [master ledger](README.md).
