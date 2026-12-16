# Workstream 3 — Planning, prioritization and decision-making

**PR37-101–PR37-150 · 50 major targets · OPEN**

Original scope trace: Autonomy and decision flow; core reasoning; approval boundaries.

Candidate surfaces to inspect: services/fabric/msc_decision_matrix.py; msc_attention_fabric.py; msc_homeostasis_fabric.py; msc_technical_run_coordinator.py.

Master AI is the active system-wide intelligence responsible for the entire operational MSC project, not a parallel AI service. Lab AI is the separate sandbox for simulators, experiments and eventual self-building. PR37 includes Master-side Lab discovery, authorized request/response contracts, evidence review and promotion governance only; Lab internal development is out of scope. No unapproved production self-modification, expanded data access, autonomous approval, or weakened PR36 safeguards. Proposed repair targets are not assertions of confirmed defects. Inspect native implementation first; if existing behavior satisfies the criterion, verify and document rather than duplicate it.

| Transaction | Major fix / upgrade | Proposed minimum acceptance criterion | Status |
|---|---|---|---|
| PR37-101 | Goal normalization | Explicit outcome, scope, constraints and completion checks required. | OPEN |
| PR37-102 | Goal decomposition | Parent cannot finish before required subgoals verify. | OPEN |
| PR37-103 | Plan graph validation | Reject cycles, missing prerequisites and unreachable mandatory steps. | OPEN |
| PR37-104 | Alternative plan generation | Compare feasible alternatives on constraints and risk. | OPEN |
| PR37-105 | Feasibility assessment | Verify capability, grant, inputs and resources for every step. | OPEN |
| PR37-106 | Immutable plan revisions | Pin execution to plan digest and change reason. | OPEN |
| PR37-107 | Plan impact preview | Show affected scope, expected effect, cost and blockers without mutation. | OPEN |
| PR37-108 | Plan approval binding | Exact digest, project, action and expiry; edits need fresh approval. | OPEN |
| PR37-109 | Priority policy | Safety and explicit owner objectives before discretionary work; stable tie-break. | OPEN |
| PR37-110 | Urgency versus importance | Urgency never bypasses authorization. | OPEN |
| PR37-111 | Resource-aware scoring | Estimate CPU, disk, time and effect limits; infeasible plan rejected. | OPEN |
| PR37-112 | Decision matrix modernization | Explicit versioned factors and sensitivity tests. | OPEN |
| PR37-113 | Evidence sufficiency gate | Low-confidence high-impact decisions held separately from preference. | OPEN |
| PR37-114 | Outcome taxonomy | Proposed, denied, authorized, deferred, executed, uncertain and verified distinct. | OPEN |
| PR37-115 | Decision evidence registry | Inputs, policy, alternative and outcome linked without secrets. | OPEN |
| PR37-116 | Goal conflict arbitration | Shared resource conflicts explicitly resolved rather than racing. | OPEN |
| PR37-117 | Owner preference precedence | Current explicit instruction overrides stale preference within scope. | OPEN |
| PR37-118 | Hard constraint optimization | Soft objectives optimized only after all hard constraints. | OPEN |
| PR37-119 | Risk tier model | Reversibility, scope and external impact classified; unknown held. | OPEN |
| PR37-120 | Rollback feasibility | Reversible action has tested compensation; irreversible explicitly marked. | OPEN |
| PR37-121 | Decision scope preview | Affected record counts and effects verified; unbounded target blocks. | OPEN |
| PR37-122 | Execution preconditions | Current revision, health and grant rechecked before dispatch. | OPEN |
| PR37-123 | Decision validity window | Stale time-sensitive proposal cannot execute. | OPEN |
| PR37-124 | Deferred decision queue | Resume on verified dependency and current grant only. | OPEN |
| PR37-125 | Decision rejection receipts | Exact denied proposal cannot silently reappear unchanged. | OPEN |
| PR37-126 | Decision correction chain | Supersede incorrect outcome while retaining audit. | OPEN |
| PR37-127 | Plan checkpoints | Resume only from durable verified step; uncertain effect reconciled. | OPEN |
| PR37-128 | Conditional branch rules | Unknown predicate holds rather than choosing guessed path. | OPEN |
| PR37-129 | Compensation registry | Compensating action bound to actual completed effect. | OPEN |
| PR37-130 | Optional branch failure isolation | Independent required branches proceed; mandatory failure propagates. | OPEN |
| PR37-131 | Parallel plan safety | Concurrent steps have no conflicting read/write dependencies. | OPEN |
| PR37-132 | Resource reservations | Bound reservations released on terminal outcome. | OPEN |
| PR37-133 | Deadline feasibility | Report missed deadline risk instead of promising completion. | OPEN |
| PR37-134 | Planning horizon budget | Bound recursive planning; checkpoint before scope expansion. | OPEN |
| PR37-135 | Replanning on state change | Only unfinished affected steps revised; completed effects retained. | OPEN |
| PR37-136 | Divergence detection | Unexpected observed effect pauses plan and records discrepancy. | OPEN |
| PR37-137 | Decision deduplication | Same operation key returns same receipt; altered payload conflicts. | OPEN |
| PR37-138 | Restart idempotency | Already committed plan effects not repeated. | OPEN |
| PR37-139 | Outcome postconditions | HTTP success alone insufficient for verified effect. | OPEN |
| PR37-140 | Completion aggregation | Mandatory children verified and exceptions documented. | OPEN |
| PR37-141 | Plan cancellation | Future work stopped; dispatched effects explicitly unresolved if needed. | OPEN |
| PR37-142 | Pause/resume verification | Preserve checkpoint and recheck permission before resume. | OPEN |
| PR37-143 | Manual handoff | Exact blocker and safe recovery alternatives shown. | OPEN |
| PR37-144 | Planning fairness | Bound starvation across permitted projects. | OPEN |
| PR37-145 | Decision feedback | Compare expected versus verified effect without automatic policy change. | OPEN |
| PR37-146 | Deterministic planning replay | Fixed goal and environment revision reproduce graph and policy result. | OPEN |
| PR37-147 | Adversarial plan tests | Cycles, stale approval, fabricated capabilities and conflicts denied. | OPEN |
| PR37-148 | Decision performance profile | Measure plan and validator cost under declared workload. | OPEN |
| PR37-149 | Decision timeline UI | Show revision, approval, dependency and actual verified outcomes. | OPEN |
| PR37-150 | Planning acceptance | Synthetic completion, pause, cancellation, replan and recovery all evidenced. | OPEN |

## Evidence

Record inspected baseline, observed defect or upgrade rationale, changed paths or verified no-change finding, commit, test and measured result, dependencies and limitations per transaction. No live effect without authorization. See [master ledger](README.md).
