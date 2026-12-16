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

## Heavy engineering packages — mandatory scope per transaction

Each package extends, rather than replaces, its original acceptance criterion. Investigate the named failure modes in native paths; repair confirmed defects and implement missing upgrades, preserve verified existing behavior, and run the specified negative/fault scenario. Record before/after evidence, regression and compatibility tests, affected paths, version/permission boundaries, migration or rollback impact, and measurable limits. Missing evidence remains partial or blocked.

| Transaction | Repair investigation and correction | Major upgrade deliverable | Required adverse scenario / evidence |
|---|---|---|---|
| PR37-451 | Audit incomparable benchmarks, unknown environment and synthetic results labeled live | Versioned baseline protocol recording commit, fixture seed, resources, duration and metrics | Repeat fixed synthetic workload and report variance; host evidence separately labeled |
| PR37-452 | Find average-only latency hiding stalls and partial work | End-to-end native cycle benchmark with verified completion, p50/p95/p99 and timeout counts | Compare baseline/candidate under same workload; report unresolved effects |
| PR37-453 | Audit CPU/time bottlenecks hidden by aggregate cycle duration | Instrument retrieval, inference, verification and execution stage boundaries with bounded redacted metrics | Profile fixed workload, identify measured hotspots and validate targeted changes |
| PR37-454 | Find event volume counting retries/duplicates as new useful activity | Measure unique logical events, occurrences, effects, retained bytes and duplicate amplification | Replay same workload; unique effect counts remain stable |
| PR37-455 | Audit backlog counters hiding old held work or mixing arrival/completion rates | Per-subsystem queue baseline with age distribution, state, arrivals, throughput and freshness | Reconcile metrics against actual bounded inventory; unknown source explicit |
| PR37-456 | Find expensive scans, N+1 queries and unindexed hot predicates | Capture representative query plans, row counts and timing; prioritize measured bottlenecks | Compare same seeded data/query set before and after optimization |
| PR37-457 | Audit indexes added speculatively or missing migration compatibility | Implement only measured index improvements with query plan, write overhead and historical migration evidence | Verify candidate faster where claimed; old fixture remains compatible |
| PR37-458 | Find giant transactions, partial writes and excessive lock duration | Bound native write batches with atomic units, per-record receipts and resumable checkpoints | Inject mid-batch fault; no phantom committed receipt or lost record |
| PR37-459 | Audit offset/full-table pagination and duplicate/missing rows during concurrent updates | Stable keyset or bounded cursor pagination with deterministic tie-break and revision semantics | Concurrent insertion/deletion fixture preserves defined traversal guarantees |
| PR37-460 | Find leaked connections and unconstrained worker connection pools | Bound connection lifetime/count, cleanup on exceptions and contention telemetry | Stress concurrent tasks and injected failures; open connections return to baseline |
| PR37-461 | Audit cache hits serving revoked or stale scoped state | Revision/permission-bound read cache with explicit invalidation and correctness verifier | Change source or revoke grant; stale cache cannot serve |
| PR37-462 | Find unbounded cache bytes or eviction silently dropping required context | Byte/count limits, measured eviction policy and protected mandatory context | Fill cache under load; memory bounded and hard constraints preserved |
| PR37-463 | Audit memory allocations and copied payloads causing peak RSS growth | Profile allocation hotspots and reduce measured redundant copies with integrity checks | Compare peak RSS and output digests on identical fixture |
| PR37-464 | Find slow resource leaks across repeated cycles and retries | Long-run bounded leak harness tracking RSS, handles, threads and connections | Measure steady-state slope and final resource release; no unsupported claim of zero leak |
| PR37-465 | Audit CPU-intensive tasks monopolizing service threads | Bound worker concurrency, cooperative yield and priority/health reserve | Mixed CPU-heavy workload retains health response and eligible progress |
| PR37-466 | Find repeated archive copying or excessive database write amplification | Profile I/O paths and implement measured streaming/batching without weakening durability | Compare bytes written, latency and source/receipt digests |
| PR37-467 | Audit reserve calculation omitting temporary copies or transaction overhead | Conservative admission estimate and disk-pressure benchmark at threshold | New work held before reserve breach; existing data unchanged |
| PR37-468 | Find duplicate event fanout consuming CPU and storage | Measure per-transition deliveries and optimize redundant noncritical processing with dedupe | Unique state transitions/effects preserved while duplicate work reduced |
| PR37-469 | Audit retry amplification across layered adapters and schedulers | Integrated failure benchmark with cumulative attempt cap and jitter telemetry | Transient fault storm cannot multiply retries beyond defined bound |
| PR37-470 | Find scheduler due selection degrading with historical task count | Indexed due-query and bounded dispatch benchmark across increasing inventories | Measure selection latency, query plan and fairness by scale |
| PR37-471 | Audit context assembly retrieving excessive irrelevant/private payload | Bound permission-first retrieval, context budget and measured relevance/latency profile | Larger distractor corpus retains required facts and excludes unauthorized sources |
| PR37-472 | Find semantic benchmark measuring latency alone or counting duplicate hits | Pinned multi-scale corpus with authorized precision/recall, latency and index/update cost | Candidate compared against same labels/seed; zero unauthorized results |
| PR37-473 | Audit relational traversal exponential growth or permission bypass at depth | Bound graph queries and profile branching/depth, cache and edge filtering | Dense cyclic fixture terminates within limits; foreign edge excluded |
| PR37-474 | Find learning review performance hiding duplicates or unbounded list operations | Benchmark native candidate intake, dedupe, review paging and effect verification | Increasing repeated/unique workload reports actual throughput and queue age |
| PR37-475 | Audit ingest-to-Master benchmark stopping at staged artifact or mock success | Isolated representative native ingest-to-authorized-effect workload with per-stage receipts | Trace verified completion/holds and measure latency/throughput by stage |
| PR37-476 | Find tool load test ignoring timeouts, concurrency and uncertain effects | Synthetic local adapter with controlled latency, fault mix and measurable resource cap | Measure tail latency, bounded queue and no duplicate uncertain dispatch |
| PR37-477 | Audit connector stress tests reaching real external endpoints or bypassing auth | Isolated authenticated proxy workload, bounded request sizes and concurrency | Valid load served within caps; invalid credentials denied |
| PR37-478 | Find Control Center full-table responses and costly rendering with large state | Profile paged native endpoints and representative UI render workload; optimize measured bottlenecks | Measure response bytes/latency and rendering without hiding held states |
| PR37-479 | Audit polling repeating expensive computation despite unchanged state | Revision-aware conditional refresh, bounded cadence and cached redacted projection | Unchanged poll avoids recompute; revision change refreshes actual state |
| PR37-480 | Find background maintenance competing with critical tasks or running unbounded | Measure reconciliation, retention preview and probe cost; bounded scheduler budget | Maintenance under mixed load respects time/resource cap and fairness |
| PR37-481 | Audit resource-pressure degradation causing unsafe cleanup or false health | Inject CPU/memory/disk limits and verify admission, throttling and degraded state | Critical health retained, no protected deletion or unauthorized fallback |
| PR37-482 | Find mixed workload prioritization starving slower subsystems | Repeatable concurrent ingest/memory/learning/reasoning fixture with per-lane metrics | Measure progress, oldest age and starvation bound; document unmet target |
| PR37-483 | Audit cold-start measurement skipping migrations or cached readiness | Benchmark fresh historical fixture startup through actual dependency/migration barrier | Record elapsed time and original record preservation; cached start separate |
| PR37-484 | Find restart speed reported before unresolved effects reconciled | Crash/restart benchmark measuring readiness, checkpoint repair and held-effect inventory | Measure actual reconciliation duration and no duplicate committed effects |
| PR37-485 | Audit indefinite unattended run with no stop criteria or approved resource bounds | Versioned owner-reviewable duration/workload/cap/abort protocol and progress metrics | Plan includes measurable completion and explicit abort conditions |
| PR37-486 | Find soak test hiding stuck tasks or only recording aggregate uptime | Fixed-duration isolated mixed workload with periodic resource/error/queue samples and final reconciliation | Every task classified; no silent stalled worker or untracked effect |
| PR37-487 | Audit capacity promises extrapolated beyond tested workloads | Derive supported synthetic capacity envelope from repeatable measurements and observed bottlenecks | Publish tested ranges, uncertainty and unsupported host claims separately |
| PR37-488 | Find performance tolerances undefined or safety weakened for speed | Owner-reviewed baseline-relative thresholds plus absolute safety/resource constraints | Regression comparison fails on exceeded hard cap even if faster |
| PR37-489 | Audit nonreproducible benchmark setup and unbounded artifacts | Pin seed, commit, environment, commands, duration and bounded evidence manifest | Independent repeat yields comparable metrics within recorded variance |
| PR37-490 | Find new code lacking focused tests or skipped tests counted as passed | Run all Master-specific added/changed suites with exact totals, skips and failed-case evidence | Zero failures/errors required; each skip documented and coverage gap tracked |
| PR37-491 | Audit existing suite selection omitting ingest/root/fabric/connector regressions | Full candidate suite inventory and explicit workflow matrix with preserved pin gates | All required suites execute; no zero-test or missing suite accepted |
| PR37-492 | Find syntax-only checks hiding schema, route or ledger drift | Compile/validate contracts, migrations, UI, deployment scripts and all transaction evidence structure | Deliberately malformed contract/row/script fails required gate |
| PR37-493 | Audit migration verified only against fresh database | Historical persisted-state fixture, candidate migration and isolated old/new restart comparison | Record identities/counts preserved; rollback-write proof distinguished |
| PR37-494 | Find container/deployment checks using mismatched source revision or partial images | Build exact candidate images and test Compose, portable and Unraid entrypoints in disposable environment | Artifact/revision identities match tested head; startup/health evidence captured |
| PR37-495 | Audit security/fault tests disconnected from final candidate regression matrix | Integrate scoped authorization, negative, interruption and failure-injection suites with redacted results | Unauthorized effects remain zero and failure receipts reconcile |
| PR37-496 | Find transaction statuses promoted without implementation or actual validation evidence | Complete per-ID traceability ledger linking baseline finding, commit, checks, results and limitations | All 500 IDs match evidence or explicit open/partial/blocked disposition |
| PR37-497 | Audit host release preflight missing backups, capacity and restore verification | Owner-approved read-only Tower inventory and isolated restore drill with exact manifest | No live mutation; missing host access or restore proof blocks corresponding gate |
| PR37-498 | Find successful deployment inferred from CI or synthetic integration | Owner-authorized live native path, actual image/health, integrity and measured workload acceptance protocol | Record actual host evidence and outstanding unknowns; no fabricated live pass |
| PR37-499 | Audit residual gaps hidden in aggregate green status | Classify incomplete/blocked/deferred items, dependencies and risk with explicit owner decision | Every remaining gap visible; no automatic acceptance from passing regression |
| PR37-500 | Find final acceptance conflated with merge or deployment alone | Require verified candidate identity, CI, migration/rollback evidence, live measurements and explicit owner acceptance | All mandatory evidence satisfied or owner-approved residual disposition; no automatic merge |
