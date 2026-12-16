# Workstream 1 — Architecture and system awareness

**PR37-001–PR37-050 · 50 major targets · OPEN**

Original scope trace: Core reasoning/orchestration; reliability.

Candidate surfaces to inspect: server_runtime.py; server_integrated.py; services/fabric/msc_cognitive_runtime.py; msc_world_model.py; services/system/msc_system_registry.py.

Master AI is the active system-wide intelligence responsible for the entire operational MSC project, not a parallel AI service. Lab AI is the separate sandbox for simulators, experiments and eventual self-building. PR37 includes Master-side Lab discovery, authorized request/response contracts, evidence review and promotion governance only; Lab internal development is out of scope. No unapproved production self-modification, expanded data access, autonomous approval, or weakened PR36 safeguards. Proposed repair targets are not assertions of confirmed defects. Inspect native implementation first; if existing behavior satisfies the criterion, verify and document rather than duplicate it.

| Transaction | Major fix / upgrade | Proposed minimum acceptance criterion | Status |
|---|---|---|---|
| PR37-001 | Runtime ownership map | Trace deployed entrypoints to authoritative owners; no overlapping write authority. | OPEN |
| PR37-002 | Canonical runtime context | Version project, principal, run, policy and component revision; reject incomplete context. | OPEN |
| PR37-003 | Entrypoint consistency | Supported entrypoints expose equivalent health and decision contracts. | OPEN |
| PR37-004 | Actual component inventory | Distinguish configured, implemented, reachable and placeholder capabilities. | OPEN |
| PR37-005 | Write ownership arbitration | Conflicting owners hold mutation and produce typed conflict. | OPEN |
| PR37-006 | Topology discovery | Map configured dependencies and missing, disabled or unhealthy nodes. | OPEN |
| PR37-007 | Capability registry | Revisioned capabilities and permission requirements; unknown capability cannot schedule. | OPEN |
| PR37-008 | Compatibility negotiation | Reject incompatible schemas before dispatch. | OPEN |
| PR37-009 | Boot readiness state machine | Required stores and dependencies verified before ready; degraded paths identified. | OPEN |
| PR37-010 | Lifecycle coordinator | Serialize boot, run, drain and stop; recover interrupted transition. | OPEN |
| PR37-011 | Persistent world model | Restore bounded last committed observations without claiming freshness. | OPEN |
| PR37-012 | Observation freshness | Expire stale evidence for current-state decisions. | OPEN |
| PR37-013 | Fact versus inference | Store observations, hypotheses and declarations separately. | OPEN |
| PR37-014 | Source authority hierarchy | Preserve conflicting evidence and apply documented authority. | OPEN |
| PR37-015 | Cross-service clock integrity | Detect skew; causal order independent of wall time alone. | OPEN |
| PR37-016 | State revision fences | Concurrent change invalidates stale decision or write. | OPEN |
| PR37-017 | Capability health matrix | Report availability, permission, readiness and evidence separately. | OPEN |
| PR37-018 | Degraded-mode mapping | Safe permitted read work continues when write dependencies fail. | OPEN |
| PR37-019 | State subscription checkpoints | Resume from durable cursor; duplicates have no repeated effect. | OPEN |
| PR37-020 | Reconciliation sweep | Bound paged orphan/missing-state detection; scoped repair only. | OPEN |
| PR37-021 | Configuration schema | Reject unknown critical keys and conflicting limits. | OPEN |
| PR37-022 | Configuration provenance | Report effective value source and revision without secrets. | OPEN |
| PR37-023 | Config rollout preview | Failed compatibility or impact check leaves active revision intact. | OPEN |
| PR37-024 | Atomic config activation | Expected revision guards all-or-nothing activation and rollback receipt. | OPEN |
| PR37-025 | Feature dependency matrix | Invalid feature flag combinations rejected. | OPEN |
| PR37-026 | Synthetic dependency injection | Fixtures use isolated endpoints, never production credentials. | OPEN |
| PR37-027 | Component contract catalog | Document versioned requests, responses and errors; drift tests fail. | OPEN |
| PR37-028 | Master namespace isolation | Cross-project read and write adversarial tests deny. | OPEN |
| PR37-029 | Principal context propagation | Nested dispatch cannot replace or lose caller identity. | OPEN |
| PR37-030 | Operation lineage | Decision, task, dispatch and result share correlation and parent IDs. | OPEN |
| PR37-031 | Cross-store snapshot consistency | Record per-store revisions and partial results, not false atomicity. | OPEN |
| PR37-032 | Lifecycle evidence | Bounded start, stop, readiness and fault receipts. | OPEN |
| PR37-033 | State invariant suite | Random illegal transitions and terminal reopening rejected. | OPEN |
| PR37-034 | Startup migration registry | Dependency-ordered idempotent migrations on old fixture. | OPEN |
| PR37-035 | Inspection endpoint boundaries | Bounded redacted status never triggers mutation. | OPEN |
| PR37-036 | State export schema | Authorized versioned export round-trips without granting writes. | OPEN |
| PR37-037 | Corruption detection | Invalid persisted shape or digest isolated before use. | OPEN |
| PR37-038 | Missing-state reconstruction | Preview authorized reconstruction without fabricating history. | OPEN |
| PR37-039 | Topology Control Center | Real health, last observation and gaps visible. | OPEN |
| PR37-040 | Cross-version compatibility | Old/new supported APIs interoperate or stop safely. | OPEN |
| PR37-041 | Environment separation | Production, synthetic and Lab roots cannot share writable state accidentally. | OPEN |
| PR37-042 | Lab interface registry | Master discovers approved capabilities only, no sandbox control. | OPEN |
| PR37-043 | Master-to-Lab request schema | Exact scope, data permissions, budget and result expectation. | OPEN |
| PR37-044 | Lab result trust boundary | Treat results as evidence, never auto-apply code or configuration. | OPEN |
| PR37-045 | Operational coverage audit | Map active components to awareness, invocation and recovery owners. | OPEN |
| PR37-046 | PR36 native integration map | Distinguish actual coordinator/journal/memory call paths from harnesses. | OPEN |
| PR37-047 | Runtime convergence | Repeated isolated boot from same state yields equivalent stable snapshot. | OPEN |
| PR37-048 | System invariants fault suite | Stale, missing and conflicting dependency state produces conservative outcomes. | OPEN |
| PR37-049 | Historical architecture migration | Candidate and old runtime start against isolated persisted fixture. | OPEN |
| PR37-050 | Architecture acceptance | Publish traced ownership, tested contracts, native gaps and actual evidence. | OPEN |

## Evidence

Record inspected baseline, observed defect or upgrade rationale, changed paths or verified no-change finding, commit, test and measured result, dependencies and limitations per transaction. No live effect without authorization. See [master ledger](README.md).
