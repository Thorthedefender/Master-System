# Workstream 4 — Autonomous operation and task management

**PR37-151–PR37-200 · 50 major targets · OPEN**

Original scope trace: Autonomy; reliability; workload hardening.

Candidate surfaces to inspect: services/fabric/msc_technical_run_coordinator.py; msc_cognitive_runtime.py; msc_curiosity_fabric.py; msc_homeostasis_fabric.py; services/jobs.

Master AI is the active system-wide intelligence responsible for the entire operational MSC project, not a parallel AI service. Lab AI is the separate sandbox for simulators, experiments and eventual self-building. PR37 includes Master-side Lab discovery, authorized request/response contracts, evidence review and promotion governance only; Lab internal development is out of scope. No unapproved production self-modification, expanded data access, autonomous approval, or weakened PR36 safeguards. Proposed repair targets are not assertions of confirmed defects. Inspect native implementation first; if existing behavior satisfies the criterion, verify and document rather than duplicate it.

| Transaction | Major fix / upgrade | Proposed minimum acceptance criterion | Status |
|---|---|---|---|
| PR37-151 | Autonomy modes | Off, observe, propose and scoped execute; absent config nonmutating. | OPEN |
| PR37-152 | Autonomy action allowlist | Unknown or broader action rejected. | OPEN |
| PR37-153 | Run budget envelope | Enforce runtime, steps, resource and effect caps. | OPEN |
| PR37-154 | Durable run record | Objective, policy, plan digest and terminal reason survive restart. | OPEN |
| PR37-155 | Scheduler registry | Bounded cadence and ownership; unknown schedules disabled. | OPEN |
| PR37-156 | Cadence validation | Reject excessive, zero or conflicting intervals. | OPEN |
| PR37-157 | Due-task inventory | Checkpointed paged selection, no full-store scan per tick. | OPEN |
| PR37-158 | Task lifecycle | Only legal queued/reserved/running/held/terminal transitions. | OPEN |
| PR37-159 | Task fairness | Measure bounded progress for lower-priority authorized work. | OPEN |
| PR37-160 | Worker lease fencing | One claim owner; expired worker cannot commit. | OPEN |
| PR37-161 | Dispatch uncertainty | Ambiguous external effect held for reconciliation, never blindly resent. | OPEN |
| PR37-162 | Attempt receipt identity | Durable attempt ID, reason and timestamp; replay idempotent. | OPEN |
| PR37-163 | Retry classification | Only typed transient errors retried. | OPEN |
| PR37-164 | Backoff and jitter | Capped delay and retry budget prevent storm. | OPEN |
| PR37-165 | Retry budget preservation | Requeue cannot reset attempts or extend authority. | OPEN |
| PR37-166 | Dead-letter inventory | Paged reasons and recovery prerequisites; no silent reopen. | OPEN |
| PR37-167 | Scoped replay | Exact revision, preview digest and grant; prior failure retained. | OPEN |
| PR37-168 | Cancellation fence | Stop future dispatch while tracking in-flight effect. | OPEN |
| PR37-169 | Pause and drain | Bound drain time and expose unresolved work. | OPEN |
| PR37-170 | Emergency stop | Authenticated stop persists across restart. | OPEN |
| PR37-171 | Emergency resume | Explicit authority, readiness and unresolved-effect checks. | OPEN |
| PR37-172 | Task dependencies | Children await verified prerequisites; failure holds. | OPEN |
| PR37-173 | Cross-run conflict locks | Competing mutations serialized; independent work continues. | OPEN |
| PR37-174 | Resource admission | CPU/memory/disk reserve checked before claim. | OPEN |
| PR37-175 | Active run deduplication | Equivalent objective/scope/revision yields one active run. | OPEN |
| PR37-176 | Task expiry | Expired tasks cannot execute after outage. | OPEN |
| PR37-177 | Recurring schedule revision | Changes only future runs; past receipts immutable. | OPEN |
| PR37-178 | Missed-run policy | Skip or bounded catch-up; no limitless replay. | OPEN |
| PR37-179 | Maintenance windows | Timezone-aware permitted windows and explicit exceptions. | OPEN |
| PR37-180 | Idle workload policy | Only owner-enabled candidates; no invented objectives. | OPEN |
| PR37-181 | Curiosity proposals | Exploration yields suggestions, not authority for data access. | OPEN |
| PR37-182 | Health-triggered diagnosis | Bound and deduplicate diagnostic tasks. | OPEN |
| PR37-183 | Preauthorized recovery automation | Only reversible allowed action with budget and verification. | OPEN |
| PR37-184 | Task success validation | Durable effect or verified no-op required. | OPEN |
| PR37-185 | Checkpoint integrity | Verify schema, scope and digest before resume. | OPEN |
| PR37-186 | Run lineage | Parent, child, event and plan linked. | OPEN |
| PR37-187 | Ownership transfer | Quiescence and revision fence required; no blind lease stealing. | OPEN |
| PR37-188 | Autonomy rollout preview | Mode and budget changes validated; reconciliation reads retained. | OPEN |
| PR37-189 | Run summary | Separate succeeded, held, failed, skipped and pending. | OPEN |
| PR37-190 | Operator queue controls | Scoped preview, pause, cancel and replay with receipts. | OPEN |
| PR37-191 | Scheduler observability | Lag, leases, oldest task and budget use visible. | OPEN |
| PR37-192 | Mixed task simulation | Fairness, timeout and cancellation verified with synthetic tasks. | OPEN |
| PR37-193 | Worker crash injection | Reservation, dispatch and commit interruptions safely handled. | OPEN |
| PR37-194 | Dependency outage test | Only dependent work holds; unrelated permitted tasks proceed. | OPEN |
| PR37-195 | Duplicate event storm | Bound task and receipt counts under repeated trigger. | OPEN |
| PR37-196 | Budget property testing | Random task sequences never exceed configured caps. | OPEN |
| PR37-197 | Restart continuity | Long-running synthetic work resumes without duplicate committed effects. | OPEN |
| PR37-198 | Native scheduler wiring | Actual registered adapter invoked in isolated environment, not mock alone. | OPEN |
| PR37-199 | Autonomy safety regression | Forged scope, changed grant, stalled task and emergency stop tested. | OPEN |
| PR37-200 | Autonomy acceptance | Record enabled modes, measured limits and remaining host proof. | OPEN |

## Evidence

Record inspected baseline, observed defect or upgrade rationale, changed paths or verified no-change finding, commit, test and measured result, dependencies and limitations per transaction. No live effect without authorization. See [master ledger](README.md).
