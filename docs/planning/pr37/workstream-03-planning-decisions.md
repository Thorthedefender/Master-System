# Workstream 3 — Planning, prioritization and decision-making

**PR37-101–PR37-150 · 50 major targets · IMPLEMENTATION STARTED**

Original scope trace: Autonomy and decision flow; core reasoning; approval boundaries.

Candidate surfaces to inspect: services/fabric/msc_decision_matrix.py; msc_attention_fabric.py; msc_homeostasis_fabric.py; msc_technical_run_coordinator.py.

Master AI is the active system-wide intelligence responsible for the entire operational MSC project, not a parallel AI service. Lab AI is the separate sandbox for simulators, experiments and eventual self-building. PR37 includes Master-side Lab discovery, authorized request/response contracts, evidence review and promotion governance only; Lab internal development is out of scope. No unapproved production self-modification, expanded data access, autonomous approval, or weakened PR36 safeguards. Proposed repair targets are not assertions of confirmed defects. Inspect native implementation first; if existing behavior satisfies the criterion, verify and document rather than duplicate it.

| Transaction | Major fix / upgrade | Proposed minimum acceptance criterion | Status |
|---|---|---|---|
| PR37-101 | Goal normalization | Explicit outcome, scope, constraints and completion checks required. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-102 | Goal decomposition | Parent cannot finish before required subgoals verify. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-103 | Plan graph validation | Reject cycles, missing prerequisites and unreachable mandatory steps. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-104 | Alternative plan generation | Compare feasible alternatives on constraints and risk. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-105 | Feasibility assessment | Verify capability, grant, inputs and resources for every step. | PARTIAL_VALIDATION_PENDING |
| PR37-106 | Immutable plan revisions | Pin execution to plan digest and change reason. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-107 | Plan impact preview | Show affected scope, expected effect, cost and blockers without mutation. | PARTIAL_VALIDATION_PENDING |
| PR37-108 | Plan approval binding | Exact digest, project, action and expiry; edits need fresh approval. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-109 | Priority policy | Safety and explicit owner objectives before discretionary work; stable tie-break. | PARTIAL_VALIDATION_PENDING |
| PR37-110 | Urgency versus importance | Urgency never bypasses authorization. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-111 | Resource-aware scoring | Estimate CPU, disk, time and effect limits; infeasible plan rejected. | PARTIAL_VALIDATION_PENDING |
| PR37-112 | Decision matrix modernization | Explicit versioned factors and sensitivity tests. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-113 | Evidence sufficiency gate | Low-confidence high-impact decisions held separately from preference. | PARTIAL_VALIDATION_PENDING |
| PR37-114 | Outcome taxonomy | Proposed, denied, authorized, deferred, executed, uncertain and verified distinct. | PARTIAL_VALIDATION_PENDING |
| PR37-115 | Decision evidence registry | Inputs, policy, alternative and outcome linked without secrets. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-116 | Goal conflict arbitration | Shared resource conflicts explicitly resolved rather than racing. | PARTIAL_VALIDATION_PENDING |
| PR37-117 | Owner preference precedence | Current explicit instruction overrides stale preference within scope. | PARTIAL_VALIDATION_PENDING |
| PR37-118 | Hard constraint optimization | Soft objectives optimized only after all hard constraints. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-119 | Risk tier model | Reversibility, scope and external impact classified; unknown held. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-120 | Rollback feasibility | Reversible action has tested compensation; irreversible explicitly marked. | PARTIAL_VALIDATION_PENDING |
| PR37-121 | Decision scope preview | Affected record counts and effects verified; unbounded target blocks. | PARTIAL_VALIDATION_PENDING |
| PR37-122 | Execution preconditions | Current revision, health and grant rechecked before dispatch. | PARTIAL_VALIDATION_PENDING |
| PR37-123 | Decision validity window | Stale time-sensitive proposal cannot execute. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-124 | Deferred decision queue | Resume on verified dependency and current grant only. | PARTIAL_VALIDATION_PENDING |
| PR37-125 | Decision rejection receipts | Exact denied proposal cannot silently reappear unchanged. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-126 | Decision correction chain | Supersede incorrect outcome while retaining audit. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-127 | Plan checkpoints | Resume only from durable verified step; uncertain effect reconciled. | PARTIAL_VALIDATION_PENDING |
| PR37-128 | Conditional branch rules | Unknown predicate holds rather than choosing guessed path. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-129 | Compensation registry | Compensating action bound to actual completed effect. | PARTIAL_VALIDATION_PENDING |
| PR37-130 | Optional branch failure isolation | Independent required branches proceed; mandatory failure propagates. | PARTIAL_VALIDATION_PENDING |
| PR37-131 | Parallel plan safety | Concurrent steps have no conflicting read/write dependencies. | PARTIAL_VALIDATION_PENDING |
| PR37-132 | Resource reservations | Bound reservations released on terminal outcome. | PARTIAL_VALIDATION_PENDING |
| PR37-133 | Deadline feasibility | Report missed deadline risk instead of promising completion. | PARTIAL_VALIDATION_PENDING |
| PR37-134 | Planning horizon budget | Bound recursive planning; checkpoint before scope expansion. | PARTIAL_VALIDATION_PENDING |
| PR37-135 | Replanning on state change | Only unfinished affected steps revised; completed effects retained. | PARTIAL_VALIDATION_PENDING |
| PR37-136 | Divergence detection | Unexpected observed effect pauses plan and records discrepancy. | PARTIAL_VALIDATION_PENDING |
| PR37-137 | Decision deduplication | Same operation key returns same receipt; altered payload conflicts. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-138 | Restart idempotency | Already committed plan effects not repeated. | PARTIAL_VALIDATION_PENDING |
| PR37-139 | Outcome postconditions | HTTP success alone insufficient for verified effect. | PARTIAL_VALIDATION_PENDING |
| PR37-140 | Completion aggregation | Mandatory children verified and exceptions documented. | PARTIAL_VALIDATION_PENDING |
| PR37-141 | Plan cancellation | Future work stopped; dispatched effects explicitly unresolved if needed. | PARTIAL_VALIDATION_PENDING |
| PR37-142 | Pause/resume verification | Preserve checkpoint and recheck permission before resume. | PARTIAL_VALIDATION_PENDING |
| PR37-143 | Manual handoff | Exact blocker and safe recovery alternatives shown. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-144 | Planning fairness | Bound starvation across permitted projects. | PARTIAL_VALIDATION_PENDING |
| PR37-145 | Decision feedback | Compare expected versus verified effect without automatic policy change. | PARTIAL_VALIDATION_PENDING |
| PR37-146 | Deterministic planning replay | Fixed goal and environment revision reproduce graph and policy result. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-147 | Adversarial plan tests | Cycles, stale approval, fabricated capabilities and conflicts denied. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-148 | Decision performance profile | Measure plan and validator cost under declared workload. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-149 | Decision timeline UI | Show revision, approval, dependency and actual verified outcomes. | PARTIAL_VALIDATION_PENDING |
| PR37-150 | Planning acceptance | Synthetic completion, pause, cancellation, replan and recovery all evidenced. | PARTIAL_VALIDATION_PENDING |

## Evidence

Record inspected baseline, observed defect or upgrade rationale, changed paths or verified no-change finding, commit, test and measured result, dependencies and limitations per transaction. No live effect without authorization. See [master ledger](README.md).

## Heavy engineering packages — mandatory scope per transaction

Each package extends, rather than replaces, its original acceptance criterion. Investigate the named failure modes in native paths; repair confirmed defects and implement missing upgrades, preserve verified existing behavior, and run the specified negative/fault scenario. Record before/after evidence, regression and compatibility tests, affected paths, version/permission boundaries, migration or rollback impact, and measurable limits. Missing evidence remains partial or blocked.

| Transaction | Repair investigation and correction | Major upgrade deliverable | Required adverse scenario / evidence |
|---|---|---|---|
| PR37-101 | Find implicit objectives, missing constraints and mixed scopes | Typed canonical goal parser with explicit effect, completion and permission fields | Ambiguous goal with requested write stays held |
| PR37-102 | Audit orphan subgoals and premature parent completion | Hierarchical goal graph with required/optional edges and verified rollup | Failed mandatory child cannot complete parent |
| PR37-103 | Find cyclic plans and missing prerequisite references | Versioned DAG validator with bounded traversal and actionable errors | Cycle, orphan and unreachable mandatory step rejected |
| PR37-104 | Audit infeasible candidate plans and invented tools | Generate constraint-filtered alternatives with comparable risk/cost evidence | Unavailable capability excluded from all feasible plans |
| PR37-105 | Find plans admitting unlicensed or resource-impossible steps | Preflight each step against actual capability, grant and capacity | One denied mandatory step blocks plan activation |
| PR37-106 | Locate mutable plan payloads and revision ambiguity | Immutable plan revisions, canonical digest and supersession receipt | Altered approved plan cannot dispatch |
| PR37-107 | Audit inaccurate preview impact and hidden side effects | Read-only effect enumeration with resource/risk estimates and unresolved dependencies | Preview leaves stores unchanged and identifies unknown impact |
| PR37-108 | Find approval detached from exact plan or target | Digest-bound single-scope approval contract with expiry/revocation fence | Modify one target after approval; denied |
| PR37-109 | Audit priority inversion and arbitrary ties | Versioned policy comparator with safety priority and stable ordering | Reorder mixed queue; same priorities and bounded progress |
| PR37-110 | Find emergency labels bypassing gates | Separate urgency/deadline from authorization and hard constraints | Urgent prohibited operation held |
| PR37-111 | Audit resource estimates omitting cumulative costs | Plan-level resource model, conservative reservations and measured estimate error | Individually feasible steps exceed aggregate cap; rejected |
| PR37-112 | Find hidden scoring weights and unstable outcomes | Typed decision factors, versioned policy and sensitivity analysis | Small weight changes explained; hard constraints unchanged |
| PR37-113 | Audit confident decisions based on thin evidence | Independent evidence sufficiency and impact threshold matrix | High preference with insufficient evidence stays held |
| PR37-114 | Find executed-but-unverified success states | Typed decision transitions and explicit uncertainty/verification receipts | Transport success without postcondition remains uncertain |
| PR37-115 | Audit missing alternative evidence and sensitive trace content | Structured redacted decision journal and bounded lineage queries | Replay exact decision reconstructs policy and alternatives |
| PR37-116 | Find two goals competing for same resource without arbitration | Conflict index, explicit resource locks and owner resolution flow | Concurrent incompatible plans cannot both mutate |
| PR37-117 | Audit learned stale preferences overriding current owner | Versioned preference precedence and scoped override record | New instruction changes soft preference only |
| PR37-118 | Find optimization trading off mandatory constraints | Separate feasibility solver and preference scoring stages | Higher score cannot compensate for denied constraint |
| PR37-119 | Audit understated irreversible or cross-project effects | Risk classification matrix and conservative unknown-impact holds | Unclassified external effect requires review |
| PR37-120 | Find rollback promises with no viable compensation | Reversibility registry and isolated compensation verification | Nonreversible change cannot be described as reversible |
| PR37-121 | Audit incomplete target enumeration and unbounded bulk preview | Stable scoped inventory snapshot and affected-record cap | Concurrent insert invalidates affected-set preview |
| PR37-122 | Find time-of-check/time-of-use gaps | Atomic dispatch precondition fence on revision, health and current grant | Change dependency after preview; no effect |
| PR37-123 | Audit stale proposals with expired source or time window | Per-decision validity policy and expiry queue | Advance synthetic clock; expired decision not dispatched |
| PR37-124 | Find deferred decisions repeatedly polled or resumed without cause | Dependency-indexed holds with verified wakeup and budget | Duplicate wake event yields one eligible resume |
| PR37-125 | Audit unchanged rejected proposals resurfacing | Rejection fingerprint and supersession policy requiring changed evidence | Repeated same candidate remains rejected |
| PR37-126 | Find corrections erasing prior decisions | Append-only supersession chain with targeted dependent invalidation | Correction leaves original receipt intact |
| PR37-127 | Audit lost completed steps or repeated work after restart | Durable plan checkpoint and effect reconciliation fence | Crash after side effect before checkpoint; no blind repeat |
| PR37-128 | Find unknown predicate coerced true/false | Three-valued condition evaluation and explicit hold branch | Missing source leaves conditional plan waiting |
| PR37-129 | Audit compensations targeting unrelated or newer effects | Exact-effect compensation registry with revision and permission checks | Rollback for different operation denied |
| PR37-130 | Find optional failures cancelling independent work | Dependency-aware failure propagation and typed partial completion | Optional branch fails; mandatory independent branch succeeds |
| PR37-131 | Audit parallel steps sharing write keys | Conflict-aware DAG scheduler and reservation constraints | Race overlapping writers; serialize or hold |
| PR37-132 | Find resource reservation leaks after cancellation/error | Atomic reservation ledger and terminal cleanup reconciliation | Kill worker; reserved resources reconciled without double release |
| PR37-133 | Audit unrealistic completion forecasts | Estimate remaining critical path using bounded historical metrics | Deadline impossible under capacity; explicit miss risk |
| PR37-134 | Find recursive planning expanding without review | Depth/step/horizon caps and continuation checkpoint | Recursive subgoal explosion stops at limit |
| PR37-135 | Audit replan rerunning committed steps | Versioned partial graph replacement preserving effect receipts | Change unfinished dependency; completed step not repeated |
| PR37-136 | Find unexpected effect ignored in plan progression | Compare intended/observed effects and pause on divergence | Adapter writes unexpected scoped fixture; next step blocked |
| PR37-137 | Audit operation key reused for different decision | Canonical payload fingerprint and durable idempotency registry | Same key changed payload yields conflict |
| PR37-138 | Find restart losing decision replay fence | Persistent receipt index and atomic claim/commit reconciliation | Repeat committed decision after process restart; no new effect |
| PR37-139 | Audit HTTP success treated as outcome proof | Per-action postcondition verifier and typed no-op receipt | 200 response without expected durable record is not success |
| PR37-140 | Find mandatory step failures hidden in plan summary | Verified child aggregation and explicit exceptions | Partial mandatory success cannot mark parent done |
| PR37-141 | Audit cancellation claiming external effects undone | Cancellation fence plus outstanding effect inventory | Cancel after send; reconcile uncertainty separately |
| PR37-142 | Find paused runs resuming under revoked grant | Durable pause checkpoint, reauthorization and revision checks | Revoke while paused; resume denied |
| PR37-143 | Audit generic blockers that owner cannot resolve | Structured prerequisite and recovery-choice handoff with scoped preview | Missing grant identifies required action, not raw secret |
| PR37-144 | Find starvation from repeated high-priority work | Age-aware fair scheduling within hard safety priorities | Sustained mixed queue proves bounded eligible progress |
| PR37-145 | Audit feedback mutating decision policy without approval | Predicted/verified outcome ledger and reviewable adjustment proposal | Bad outcome creates proposal only |
| PR37-146 | Find nondeterministic plan evaluation from unordered inputs | Canonical graph ordering and pinned environment replay harness | Repeated runs compare stable graph/digest |
| PR37-147 | Audit only happy-path planning regression tests | Adversarial graph, permission, priority and capability fixtures | Malformed/forged plan cases all fail closed |
| PR37-148 | Find costly plan search and unbounded graph checks | Profile stages, add bounded pruning and scalable validation | Measure increasing graph sizes and cap worst-case work |
| PR37-149 | Audit UI hiding denied/deferred or stale decision state | Decision timeline with live revision, dependencies and effect receipts | UI shows hold until verified postcondition |
| PR37-150 | Find acceptance relying on plan generation alone | Native isolated execution/replan/cancel/recovery evidence matrix | End-to-end fixture demonstrates verified outcome and denied paths |


## PR37 implementation batch 101–102

PR37-101 `8fbbfbf`: explicit canonical goal contract with outcome, existing scope, allowed effect, review-only permission, original constraints and typed completion conditions. Legacy goals remain conditional; no caller approval or actual completion certification. Goal metadata excluded from inference seed and derived output. PR37-102 `85fcda3`: explicit bounded hierarchy with required/optional child edges, duplicate/orphan/cycle/depth rejection and recursively verified projected completion rollup; failed or unknown required descendants prevent parent match. No automatic prose decomposition, independent subgoal execution, persistent task scheduler or external completion proof. Fifteen regression methods added, unexecuted; local git ls-remote confirmed DNS failure exit 128. Legacy goal disposition compatibility requires UI and end-to-end tests. No schema migration, manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096 and 100 remain partial.

Next scoped transaction: PR37-103 (Plan graph validation).


## PR37 implementation batch 103–104

PR37-103 `c9cd467`: explicit bounded plan DAG, stable topological order, duplicate/cycle/orphan/unreachable rejection, required goal coverage and transitive prerequisite closure; metadata excluded from admitted facts, receipt checked in core/executive. PR37-104 `ecd7fd8`: up to eight dependency-closed review alternatives, unchanged global hard-constraint checks, exclusion of unknown/retired/mismatched/write/unverified capability references, exact admitted reported step costs and ordinal risk comparison without selecting a winner. PARTIAL: autonomous plan synthesis, live capability/grant/capacity checks, plan-specific consequence/constraint verification and actual feasibility remain outstanding. All capability-dependent variants excluded conservatively until live preflight is supported. Sixteen regression methods added, unexecuted; fresh local git ls-remote returned DNS failure exit 128. No schema migration, manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100 and 104 remain partial.

Next scoped transaction: PR37-105 (Feasibility assessment).


## PR37 implementation batch 105–106

PR37-105 `a8d1587`: native per-step feasibility receipts with descriptor revision, admitted estimate references, missing grant/input/live capacity blockers and dependency propagation; mandatory holds feed core and executive conditional review. PARTIAL: authenticated grants, live capability/input and resource reservation integration absent; all declared steps remain held. PR37-106 `00c3a68`: persisted canonical candidate revision, exact digest pin guard, explicit material-change supersession and atomic append-only linkage of completed admitted cycles. PARTIAL: no actual dispatcher or approval binding exists; legacy shared scope is not authenticated ownership. Additive cognitive_plan_supersessions table requires historical-volume/rollback verification. Fourteen regression methods added, unexecuted; fresh local git ls-remote failed DNS exit 128. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100, 104, 105 and 106 remain partial.

Next scoped transaction: PR37-107 (Plan impact preview).


## PR37 implementation batch 107–108

PR37-107 `e441bfd`: bounded pure impact preview of mandatory/full graph variants, declared read/potential mutation/unknown effects, catalog prerequisites, exact admitted reported costs and risk, and explicit unresolved target/resource/effect blockers; core and executive verification, v2 plan revision binds preview. PARTIAL: actual affected-record enumeration, authenticated affected scope, resource demand and native effect verification unavailable. Normal cycle persistence is unchanged; preview itself does not mutate stores. PR37-108 `93f1b55`: separate default-deny exact operator review grants, revision/scope/project/action/expiry binding, stored completed-cycle verification, transaction-scoped supersession and idempotency fences, current-policy recheck for revocation. PARTIAL: only review attestation, no operational execution approval or dispatcher, no authenticated multi-project ownership or live grant provisioning. Fourteen regression methods added, unexecuted; fresh local git ls-remote failed DNS exit 128. Additive cognitive_plan_review_approvals table requires historical-volume/rollback verification. Existing v1 revisions remain readable but cannot use new review contract. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100, 104–108 remain partial.

Next scoped transaction: PR37-109 (Priority policy).


## PR37 implementation batch 109–110

PR37-109 `ab41696`: versioned safety-first native decision review comparator, blocked candidate demotion, explicit admitted objective precedence, stable tie-break and consistent persisted-history ordering; evidence scores unchanged. Repaired missing GOAL_METADATA import in constraint projection. PARTIAL: authenticated owner objective classification and cross-project scheduler/fairness/progress guarantees remain absent. PR37-110 `31ab93e`: typed offset-aware deadline metadata, server UTC snapshot, mandatory dependency-closure importance, inherited prerequisite review deadlines, deterministic topological review order and unchanged feasibility/constraint gates; core/executive recomputation and plan digest binding. Timing is review-only, not actual execution scheduling or deadline feasibility certification. Fifteen synthetic regression methods added, unexecuted; fresh local git ls-remote failed DNS exit 128. No schema migration, manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100, 104–109 remain partial.

Next scoped transaction: PR37-111 (Resource-aware scoring).


## PR37 implementation batch 111–112

PR37-111 `e51a5aa`: typed cumulative CPU, disk, elapsed time and effect-count demand/limit envelopes for mandatory closure and full graph, exact integer aggregation, unknown-demand and over-limit holds, native core/executive verification and revision binding. PARTIAL: declared estimates only; authenticated live capacity, conservative reservation and measured estimate-error feedback remain outstanding. PR37-112 `0a08735`: versioned four-candidate score policy, named factors, weights and contributions, bounded one-factor sensitivity, native score ceilings, unchanged hard gates and priority tiers, persisted scoring receipt validation and historical compatibility. Sixteen synthetic regression methods added, unexecuted; full local checkout and runtime verification not performed. No schema migration, manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100, 104–109 and 111 remain partial.

Next scoped transaction: PR37-113 (Evidence sufficiency gate).


## PR37 implementation batch 113–114

PR37-113 `09fb628`: independent impact-sensitive evidence gate using native pre-inference bound, zero authenticated independent sources, declared risk/effect tier, conflict and constraint blockers; core/executive verification, missing-information checklist, decision matrix hold and revision binding. PARTIAL: actual authenticated independent source intake and empirically calibrated impact thresholds remain absent; all current native substantive candidates held, including unspecified goals. PR37-114 `e08c8b5`: seven-state typed outcome taxonomy, candidate-only proposed/deferred receipts, persistent matrix verification, HTTP diagnostic integration and transition evidence requirements; transport acknowledgment remains uncertain, not success or retry permission. PARTIAL: transition requirements are descriptive, not a live state machine; actual authenticated operation grants, dispatch/postcondition evidence and durable transition journal remain outstanding. Sixteen synthetic regression methods added, unexecuted; full local checkout/runtime verification not performed. No schema migration, manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100, 104–109, 111, 113–114 remain partial.

Next scoped transaction: PR37-115 (Decision evidence registry).


## PR37 implementation batch 115–116

PR37-115 `70e7f7d`: native minimized decision evidence journal atomically persisted with matrix candidates; exact cycle/revision/outcome links, policy and candidate alternatives, bounded cycle pagination, receipt reconstruction and persisted row verification. No raw observation, goal, trace, plan-step or blocker text copied. Existing raw stores unchanged; digests are not encryption, and live cross-store revalidation is not automatic. Additive registry table/index requires historical-volume and rollback testing. PR37-116 `6fcaddb`: bounded per-request goal target and resource contention index, capacity overrun and exclusive claim detection, explicit missing coverage and no automatic winner; digest-pinned review proposal, native core/executive verification, revision binding and existing process-local writer fence extended to review/supersession. PARTIAL: actual authenticated owner arbitration, native resource identity and cross-cycle/distributed locking remain absent. Fifteen synthetic regression methods added, unexecuted; full checkout/runtime verification not performed. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100, 104–109, 111, 113–114 and 116 remain partial.

Next scoped transaction: PR37-117 (Owner preference precedence).


## PR37 implementation batch 117–118

PR37-117 `56c0e9c`: structured current/historical soft step preference precedence, exact override digests and revision references, scoped review-only weights, mandatory dependency exclusion guard, native verification and plan revision binding. PARTIAL: actual owner identity, authenticated learned-preference store and cross-session persistence remain outstanding; historical-only reports held. PR37-118 `94f0098`: separate projected hard constraint and dependency filter before preference comparison, exact cost/risk ceilings and cumulative resource envelope checks, rejected alternatives never scored, stable bounded review ranking with no automatic winner, native verification and revision binding. Actual plan feasibility, live capacity, and authenticated evidence remain independently held; not an arbitrary constraint solver or execution scheduler. Sixteen synthetic regression methods added, unexecuted; full local checkout/runtime verification not performed. No schema migration, manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100, 104–109, 111, 113–114, 116–117 remain partial.

Next scoped transaction: PR37-119 (Risk tier model).


## PR37 implementation batch 119–120

PR37-119 `361476c`: versioned risk classification with mutation and irreversible/cross-project/external risk floors, unknown-effect holds, mandatory/full-graph rollups, core/executive verification, evidence sufficiency escalation and revision binding. Actual effect and project isolation remain unverified. PR37-120 `7c25eec`: exact compensation catalog binding, bounded isolated compare-and-swap restoration and stale-state checks, explicit irreversible and missing-compensation dispositions, reverse dependency review order and native receipt verification. PARTIAL: isolated integer model is not a native rollback test; actual target snapshots, compensation grants, native adapter execution and independent postcondition verification remain outstanding. Seventeen synthetic regression methods added, unexecuted; full local checkout/runtime verification not performed. No schema migration, manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100, 104–109, 111, 113–114, 116–117 and 120 remain partial.

Next scoped transaction: PR37-121 (Decision scope preview).


## PR37 implementation batch 121–122

PR37-121 `0c3e73f`: bounded exact target declarations, retained fresh World Model record matching, distinct target cap, native snapshot revision and projection invalidation, scope receipt and immutable revision binding. PARTIAL: actual affected-set inventory and effect adapters are not implemented; matched retained records are not a verified affected count or project isolation. PR37-122 `225089a`: internal non-dispatching execution preflight, exact stored revision and review grant reauthentication, supersession checks, live native source revalidation, read-only store probes, catalog checks, and runtime context repair for review/supersession fences. PARTIAL: actual execution grant, cross-store atomic dispatch fence, target effects and live capacity remain absent. Fourteen regression methods added, unexecuted; full local checkout/runtime verification not performed. No schema migration, manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100, 104–109, 111, 113–114, 116–117 and 120–122 remain partial.

Next scoped transaction: PR37-123 (Decision validity window).


## PR37 implementation batch 123–124

PR37-123 `eb9e0e4`: server-anchored immutable validity window, default 900 seconds and shorter explicit or mandatory-deadline cap, exclusive expiry, backward-clock hold, source-dependency binding and native review/preflight rechecks. Historical replay never renews validity; older receipts cannot be used for current review. Wall-clock monotonicity across restarts is not established. PR37-124 `fedae7f`: durable dependency-indexed deferred review queue, exact revision/scope/objective binding, bounded waiting capacity and expiry sweeps, idempotent enqueue, one-shot changed-dependency wake with current review grant and live native source revalidation. PARTIAL: wake requests a fresh review, not execution; no verified resolution of all prerequisites, autonomous scheduler, execution-grant adapter or cross-store atomicity. Additive queue tables/indexes require historical-volume and rollback tests. Fifteen regression methods added, unexecuted; full local checkout/runtime verification not performed. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100, 104–109, 111, 113–114, 116–117, 120–122 and 124 remain partial.

Next scoped transaction: PR37-125 (Decision rejection receipts).


## PR37 implementation batch 125–126

PR37-125 `e27f3ca`: durable rejection fingerprints bind stable scope/objective/graph and retained native evidence, ignoring per-run and caller-only changes; exact review denial receipts, unchanged rejection gate and deferred-entry invalidation. PARTIAL: candidate generation/history may still expose deferred proposals; semantic equivalence, external evidence authentication and actual operation-denial adapters remain absent. PR37-126 `944354e`: append-only authenticated review correction chain with changed material, native causal ordering, fork and competing supersession guards, live source revalidation, old-review denial and targeted deferred/wake invalidation. Original outcome/rejection history retained. PARTIAL: no verified external operation correction, transitive cross-store invalidation or decision-matrix current-status overlay. Fifteen synthetic regression methods added, unexecuted; full checkout/runtime verification not performed. Additive tables/indexes require migration and rollback tests. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100, 104–109, 111, 113–114, 116–117, 120–122 and 124–126 remain partial.

Next scoped transaction: PR37-127 (Plan checkpoints).


## PR37 implementation batch 127–128

PR37-127 `a4e6e58`: durable revision-bound step checkpoint baselines, append-only operator uncertainty reports, dependency-propagated reconciliation holds, idempotent initialization and non-authorizing crash model. PARTIAL: no native pre-effect intent adapter, independent actual effect verification, verified step completion or executable resume path. PR37-128 `d65c101`: bounded three-valued conditional predicates over admitted projections, missing/type-mismatch/scope-unknown holds, mutually exclusive optional branches, mandatory closure protection, dependency propagation and filtering before native alternative scoring; core/executive verification and revision binding. External predicate truth and actual dispatch remain unverified. Fifteen regression methods added, unexecuted; full checkout/runtime verification not performed. Additive checkpoint tables require migration and rollback tests. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100, 104–109, 111, 113–114, 116–117, 120–122 and 124–127 remain partial.

Next scoped transaction: PR37-129 (Compensation registry).


## PR37 implementation batch 129–130

PR37-129 `bb0b991`: durable compensation review registry bound to exact scope, cycle, plan revision, checkpoint, rollback model and operator review attestation; active catalog revision checks, idempotent registration, isolated exact-effect/target-version matching. PARTIAL: native completed-effect receipts, actual compensation grants, target version verification and dispatch adapters remain absent; all compensation reviews held. PR37-130 `d683cfd`: bounded dependency-aware branch failure isolation integrated with checkpoint recovery, mandatory/optional holds, conditional exclusions and typed synthetic partial-completion model. PARTIAL: actual native step outcomes and independent execution scheduling remain absent; no native completion is certified. Fifteen regression methods added, unexecuted; full checkout/runtime verification not performed. Additive compensation table requires migration and rollback tests. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100, 104–109, 111, 113–114, 116–117, 120–122, 124–127 and 129–130 remain partial.

Next scoped transaction: PR37-131 (Parallel plan safety).


## PR37 implementation batch 131–132

PR37-131 `71103fd`: bounded conflict-aware DAG review waves with exact declared read/write keys, serialization of reader/writer and writer/writer conflicts, dependency ordering, conditional branch holds, reported resource-envelope checks and revision-bound native verification. PARTIAL: declared keys are not verified native access sets; no cross-cycle locks or executable scheduler. PR37-132 `6abc6ff`: atomic logical reservation accounting with explicitly configured operator capacity, full-plan demand binding, bounded active pool, proposal/grant expiration, idempotent release and rejection/correction/supersession cleanup. PARTIAL: accounting units only; actual CPU/disk allocation, worker death detection and terminal execution adapters remain absent. Fifteen regression methods added, unexecuted; full checkout/runtime verification not performed. Additive reservation table/index requires historical-volume migration and rollback tests. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100, 104–109, 111, 113–114, 116–117, 120–122, 124–127 and 129–132 remain partial.

Next scoped transaction: PR37-133 (Deadline feasibility).


## PR37 implementation batch 133–134

PR37-133 `3d4253d`: deterministic mandatory critical path and projected review-wave deadline calculation, explicit elapsed/overrun/unknown/miss-risk statuses, server timestamp and immutable revision binding. PARTIAL: no measured historical execution durations, live capacity, or verified remaining work. PR37-134 `ba13c3a`: bounded goal depth/node count, dependency depth/step/edge count and declared elapsed horizon; tighter caps gate review without truncating required steps, pre-inference assessment, persisted horizon receipt and supersession continuation comparison. PARTIAL: actual recursive expansion and executable continuation adapters are absent; elapsed estimate is reported rather than measured. Sixteen regression methods added, unexecuted; full checkout/runtime verification not performed. No schema migration, manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100, 104–109, 111, 113–114, 116–117, 120–122, 124–127 and 129–134 remain partial.

Next scoped transaction: PR37-135 (Replanning on state change).


## PR37 implementation batch 135–136

PR37-135 `bd4777e`: exact graph delta, added/removed/modified and downstream affected steps, independent retained step identities, conservative whole-plan invalidation on native source or non-graph input change, prior checkpoint digest, current native source/validity checks and uncertainty gate for supersession/correction. PARTIAL: no authenticated completed native effects or executable selective replanning; uncertainty cannot be silently carried as completed. PR37-136 `8f24f31`: exact intended target projection declaration, bounded comparison with retained and currently admitted native World Model records, missing/changed state receipts, atomic checkpoint uncertainty and dependent review holds, idempotent observation journal. PARTIAL: no independent native effect adapter, verified postcondition, automatic runtime dispatch pause or cross-store atomicity. Fourteen regression methods added, unexecuted; full checkout/runtime verification not performed. Additive divergence table requires migration and rollback tests. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100, 104–109, 111, 113–114, 116–117, 120–122, 124–127 and 129–136 remain partial.

Next scoped transaction: PR37-137 (Decision deduplication).


## PR37 implementation batch 137–138

PR37-137 `6230876`: persistent canonical operation-key binding for authenticated native review registration, exact receipt replay and changed action/payload/scope/grant conflicts, atomic approval and operation journal insertion. IMPLEMENTED_VALIDATION_PENDING for the review operation; no external effect adapter. PR37-138 `d0e5a3d`: extended keyed receipt replay to deferred enqueue and checkpoint review, same-database atomic savepoint, backing dependency and checkpoint integrity reconciliation, historical receipt replay without repeating local writes, connection restart and rollback regression cases. PARTIAL: no external committed-effect evidence, native dispatch claim/reconciliation, or cross-store atomicity. Fourteen regression methods added, unexecuted; full checkout/runtime verification not performed. Additive operation registry table/index requires migration and rollback tests. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100, 104–109, 111, 113–114, 116–117, 120–122, 124–127, 129–136 and 138 remain partial.

Next scoped transaction: PR37-139 (Outcome postconditions).


## PR37 implementation batch 139–140

PR37-139 `b3548ff`: per-action local postcondition verification for keyed review registration, deferred enqueue and checkpoint review; actual backing records and dependency/checkpoint history reconciled under same SQLite transaction; immutable postcondition receipts, typed transport and no-op classifications. PARTIAL: independent native execution-effect adapters remain absent; HTTP success or matching projections cannot certify execution. PR37-140 `558e332`: bounded mandatory step and child-goal completion aggregation, explicit uncertain/held/excluded exceptions without waivers, checkpoint recovery rollup, independent core/executive recomputation and revision binding; synthetic partial/full completion model only. Also hardened 139's call sites to require verified local postconditions. PARTIAL: no actual native child execution evidence or independent completion adapter. Sixteen regression methods added, unexecuted; full checkout/runtime verification not performed. Additive local postcondition table requires migration and rollback tests. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100, 104–109, 111, 113–114, 116–117, 120–122, 124–127, 129–136 and 138–140 remain partial.

Next scoped transaction: PR37-141 (Plan cancellation).


## PR37 implementation batch 141–142

PR37-141 `efd8b93`: durable revision-bound cancellation fence, retained uncertainty inventory, targeted deferred-review invalidation and logical reservation release under the same SQLite transaction. PARTIAL: no native external worker stop, complete effect inventory or reversal verification; cancellation requires a current existing review grant. PR37-142 `3ffd17f`: bounded durable pause generation journal, exact checkpoint pin, current authorization and source/validity checks for review-only resume, pause fences in local write paths, stale checkpoint/uncertainty denial. Also corrects correction-loop indentation introduced in 141. PARTIAL: no external worker pause/resume adapter or independent effect reconciliation. Fifteen regression methods added, unexecuted; full checkout/runtime verification not performed. Additive cancellation/pause tables require migration and rollback tests. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100, 104–109, 111, 113–114, 116–117, 120–122, 124–127, 129–136 and 138–142 remain partial.

Next scoped transaction: PR37-143 (Manual handoff).


## PR37 implementation batch 143–144

PR37-143 `7afe23c`: fixed structured prerequisite checklist, exact native step-blocker recovery codes, non-executing recovery choices, scoped target-count preview and immutable core/executive verification. No raw credentials requested or arbitrary blocker text echoed; no new owner authentication or intervention endpoint. PR37-144 `71c0870`: bounded explicit current-grant review nominations, strict safety-remediation priority, 60-second ordinary-work aging, least-recently-nominated project ordering, native sequence tie break, durable single nomination per cycle. PARTIAL: live runtime admits legacy-shared only; multi-project fairness is a synthetic policy model, not verified isolation or guaranteed service. Continuous safety work may delay ordinary work. No autonomous worker/queue discovery. Fourteen regression methods added, unexecuted; full checkout/runtime verification not performed. Additive nomination table/index requires migration and rollback tests. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100, 104–109, 111, 113–114, 116–117, 120–122, 124–127, 129–136, 138–142 and 144 remain partial.

Next scoped transaction: PR37-145 (Decision feedback).


## PR37 implementation batch 145–146

PR37-145 `5072c23`: durable declared-plan feedback receipts, unverified caller reports quarantined from learning, memory and reinforcement, native projection comparison counts and review-only adjustment proposals. PR37-146 `070b3b8`: pinned source dependency, historical timestamp, runtime revision, Python version, capability catalog and selected policy source hashes; repeated exact and permuted graph replay for five native planning stages; immutable revision and executive/stored review verification. Also closes declared-plan executive attention/curiosity feedback bypass. PARTIAL 145: independently verified native effects and approved policy-adjustment adapters unavailable; actual prediction error remains null. 146 implementation submitted, validation pending: bounded historical planning-stage replay, not full inference/runtime replay or complete environment capture. Legacy non-plan feedback behavior unchanged. Fourteen regression methods added, unexecuted; full checkout/runtime verification not performed. Additive feedback table/index requires migration and rollback tests. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100, 104–109, 111, 113–114, 116–117, 120–122, 124–127, 129–136, 138–142 and 144–145 remain partial.

Next scoped transaction: PR37-147 (Adversarial plan tests).


## PR37 implementation batch 147–148

PR37-147 `8c3ac37`: adversarial graph, capability, condition, priority, grant, clock and deferred replay regressions; repaired malformed reasoning outcome allowlist syntax, exact indexed approval binding and receipt integrity, ambiguous bearer headers and deferred wake replay integrity. PR37-148 `2812989`: bounded synthetic planning profiler across 15 graph workloads, measured stage latency reporting harness, deterministic output checks, early closure-search pruning at existing candidate cap, one capability reason calculation per step and cooperative replay deadlines. IMPLEMENTED_VALIDATION_PENDING for both scoped transactions; actual test execution, measured profiler output and production performance verification remain pending. Twenty-five new test methods submitted (18 adversarial, 7 profiling). No new database schema, manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100, 104–109, 111, 113–114, 116–117, 120–122, 124–127, 129–136, 138–142 and 144–145 remain partial.

Next scoped transaction: PR37-149 (Decision timeline UI).


## PR37 implementation batch 149–150

PR37-149 `a6ffb70`: redacted decision timeline in existing Brain Center history and UI, current local revision/validity/denial/correction/supersession/pause/cancellation/deferred status, numbered dependencies, recorded versus configured-unexpired review grant counts, checkpoint holds and explicit unverified outcome. Corrected declared-plan feedback learning message. PARTIAL: live source revalidation, independent effect evidence and browser execution remain unverified; no new authorization route. PR37-150 `5eb319b`: ten-case isolated native policy and temporary SQLite lifecycle acceptance matrix, exact review grant, local postcondition, pause/resume, replan, defer/wake, restart uncertainty, cancellation, synthetic completion and rollback. PARTIAL: no full engine/HTTP/browser integration, actual native execution or independent effect evidence; gate not executed. Eight regression test methods and ten harness cases added, unexecuted. No new database schema, manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096, 100, 104–109, 111, 113–114, 116–117, 120–122, 124–127, 129–136, 138–142, 144–145 and 149–150 remain partial.

Next scoped transaction: PR37-151 (Autonomy modes).


## Partial-item repair batch: 104–108

Five-transaction repair batch 104–108:
- PR37-104 `c521558` bounded deterministic dependency-closed variant enumeration (up to ten optional steps, 1024 subsets, eight retained choices), branch exclusions, typed reported estimate comparisons, Pareto review frontier and stable no-winner receipts. Completed for **native review-only alternatives**; still no verified executable feasibility, semantic generative planning, or external dispatch.
- PR37-105 `def1aa1` hard constraint verification, exact caller-retained cost/risk type checks, per-step reported resource envelope and mandatory aggregate budget check. PARTIAL: authenticated capability operation grant, input contract, real resource capacity and admission remain unavailable; reported quantities do not constitute executable feasibility.
- PR37-106 `3fb0e41` fix undefined `stored_cycles` in record_plan_supersession, require exact original core projection, persist digest-pinned plan revision ledger in cycle write transaction, reject missing/tampered original receipts, verify original revision and source dependency pins; supersession remains CAS-like, same objective/scope, new approval required. Completed for native durable review revisions; historical cycles lacking new ledger must undergo migration or fresh review, actual execution pin enforcement still outside native review-only scope.
- PR37-107 `2edf129` per-step catalog effect/risk floor and prerequisites, typed declared resource bounds, mandatory/full variant delta and newly introduced potential mutations and store footprint. PARTIAL: no authoritative affected record counts, precise target scope, verified actual impact or side-effect adapter; unknowns remain explicit and dispatch denied.
- PR37-108 `9fb8f8d` exact current source validation and original plan ledger verification before recording/rechecking review, durable operator review revocation journal, monotonic idempotent revocation, revocation-aware grant enforcement. Completed for native **operator review attestation only**; never approval to execute or dispatch, and operator grant policies still require independent deployment configuration.
- Follow-up `pending`: cap conflict-branch alternative enumeration to eight, ledger/PR updates. Added new regression methods (12 across five fixtures plus bounds test), **not executed**. Local git ls-remote HTTPS failed DNS; no GitHub Actions manually triggered. Deployment, migration, load, concurrency, performance and live-systems acceptance remain pending. Direct HTTPS/LTE connectivity without VPN is unchanged.


## Repair pass — PR37-109, 111, 113, 114, 116

Five-repair pass 109/111/113/114/116, December 20, 2026:
- PR37-109 `88fbf3d`: tier-preserving, bounded read-only review queue across up to 32 recent native decision matrices and 128 candidates, round-robin within safety tier, stable matrix cursor and no dispatch; state API exposes an optional review queue. PARTIAL: no independently authenticated owner objective, cross-project scheduler, durable claim/ack cursor, or liveness guarantee.
- PR37-111 `74db92a`: exact fractional four-dimension resource pressure and bottleneck identification in native plan resource receipts, tie-breakers only after preference and hard gates, typed caller-reported estimate error audit and observed underestimation flags. PARTIAL: no live host capacity attestation, authenticated usage telemetry, empirical calibration or physical reservation; existing PR37-132 provides logical same-store capacity accounting only.
- PR37-113 `909d0ae`: native source-diversity and repeated-provenance audit using bounded manifest origins/references, explicit unattributed provenance holds and no unverified source independence or preference score promotion. PARTIAL: authenticated independent source grant intake, factual verification and calibrated impact thresholds remain absent; current native substantive candidate remains held.
- PR37-114 `91c14a6`: append-only local SQLite outcome journal for initial proposed/deferred and authenticated native review denial, hash-linked native denial source, complete historical audit and no authorization/executed/verified promotion. `70b8bb1`/`c040c66` adapt the existing rejection unit fixtures to the new immutable journal. PARTIAL: no authenticated operation-grant state, actual dispatch receipts, independent postconditions, durable full seven-state transitions.
- PR37-116 `2ed3ffa`: owner-specific, separately authenticated, exact conflict and goal-bound native arbitration choice and SQLite IMMEDIATE advisory lock on declared resource identity. `169b94c` adds nonpreemptive expiry rollover with recorded tombstone so a stale lock does not permanently deny new review. PARTIAL: reported resource IDs and capacities are not independently authenticated or measured; no cross-process/distributed fencing, no grant to mutate external systems and no actual multi-goal execution.
All five remain PARTIAL_VALIDATION_PENDING. Eighteen new/extended regression test methods submitted; no tests executed (local GitHub checkout DNS resolution failure). DDL for outcome journal and goal arbitration decisions/locks/expiry history is additive, migration and rollback unverified. No manual GitHub Actions, merge or deployment; no change to direct LTE/off-network HTTPS, and no VPN/Tailscale.

Backlog remains 118 IMPLEMENTED_VALIDATION_PENDING, 66 PARTIAL_VALIDATION_PENDING, 316 OPEN; these five now contain materially larger but still incomplete implementations. Next partial review targets PR37-117, 120, 121, 122, 124. New transaction sequence remains paused after 184.


## Five-item repair batch — 117, 120, 121, 122, 124

PR37 partial repair batch 117/120/121/122/124 (December 20, 2026):
- 117 `48a14be`: separately authenticated, exact operator/plan revision and preference digest-bound owner attestation with immutable current-versus-historical preference provenance in the core SQLite ledger, plus native live-source gating. Soft current reports still do not grant execution; historical entries are never silently promoted. PARTIAL: no independently verifiable real owner identity, authenticated learned-preference model, or automatic safe cross-session consumption.
- 120 `61e987b`: bounded every-prefix failure rehearsal of isolated per-step compensation models in reverse dependency order, with missing/irreversible steps explicitly unrehearsable and no certification of native compensation. PARTIAL: no live compensation adapter, real target snapshot, authorization or independent forward/rollback effect verification.
- 121 `04a37b3`: pin the bounded full retained target view and world snapshot digest, invalidate on same-revision freshness/timing or content changes, identify native target-window incompleteness, and recheck a fresh World Model sampled target selection before plan review. PARTIAL: not an exhaustive scoped native target enumeration, no independently authenticated affected record count or actual effect footprint.
- 122 `75c2ec4`: same-core-SQLite BEGIN IMMEDIATE preflight verifies original durable revision ledger, current authenticated operator review, plan validity, source withdrawals, fresh native target sample, core store probes and explicit fail-closed execution blockers. `e74bdf4` rechecks cancellation, pause, rejection and correction within the same transaction. Preflight is held unconditionally; no external executor or operation grant exists. PARTIAL: no atomic cross-store/remote dispatch or host-health attestation, verified actual target set, execution authority or postcondition integration.
- 124 `34f6b4c`: native-indexed deferred decision discovery from a fully rechecked *new* cycle, bounded explicit one-page wake notification into human review, independent current grant, native idempotent event receipt, no automatic retry or execution. `0d22eb7` verifies the bounded waiting reverse dependency pool before querying so missing index rows cannot conceal a waiter. `e74bdf4` adds cancellation/pause/correction and live target sample checks, and `0ea517e` updates test fixtures and canceled-old wake regression. PARTIAL: producer is an explicit native call rather than a trusted external provider subscription; no authenticated remote dependency event intake, auto-running worker or external effect.
- Sixteen-plus new regression cases across five repair fixture suites, unexecuted; local `git ls-remote` still fails DNS for github.com. Changes include additive owner preference attestations and deferred native wake event tables; migration, concurrency, crash recovery and rollback not validated. No GitHub Actions manually triggered, no merge, no deployment. Off-network direct HTTPS/LTE remains unchanged, no VPN/Tailscale.
All five remain PARTIAL_VALIDATION_PENDING. 118 implemented validation pending / 66 partial / 316 open. Forward transaction sequence remains paused at 184.


## Continued feasibility repair — 105

PR37-105 full-scope continuation: `5fd2b8b`, `03a8ad2`, `12cbf1d`, `bffbe00` add separate fresh native step preflight; `673cc35` integrates into CognitiveCycleEngine.inspect_execution_preconditions after same-store revision/lifecycle/source/review fence and reauthenticates the operator and current validity/sources before returning. No changes to historical deterministic plan_feasibility receipts. Exact configured step grant binds review grant ID/fingerprint, cycle, revision, scope, step, capability revision, typed inputs and expiry; duplicate grants, unsupported capability, stale grant, invalid input and policy changes deny. Supported adapter is world.state revision 1 only: bounded read-only SQLite schema/row probe on actual WorldModelStore, no entity data returned, no full route invocation, no database creation. Current logical reservation and aggregate cost/risk, zero-effect budget, resource demand, configured pool capacity, measured Linux host/cgroup headroom and active autonomy reviews are checked. Mandatory and dependent steps hold on failure. Five-second overall probe window, per-probe 0.5 s cooperative deadline, limit 1–200, 128 grant cap; these are provisional review-only bounds, not worker resource enforcement. Capacity measurement is a snapshot on the cognitive DB volume, not a physical reservation or guaranteed execution capacity. `4acde5f`: nine regression methods covering real isolated WorldModelStore probe, missing store, exact/expired/revoked grants, malformed inputs, policy changes and actual logical reservation rows with mocked host sample. Tests submitted, not executed; actual local git ls-remote failed DNS exit 128. No new schema, no manual Actions, merge or deployment; direct HTTPS/LTE no VPN unchanged. PARTIAL_VALIDATION_PENDING remains: actual operation grants, full native operation/input adapters for all catalog capabilities, physical resource reservation, cross-store atomic activation and deployment verification still absent. No plan activation or execution authority introduced. Next actionable repair 107 Plan impact preview; retain 105 outstanding integration on ledger.

### Operator configuration for live feasibility review

`MSC_MASTER_STEP_PREFLIGHT_GRANTS` is an optional server-side JSON array (default empty, deny). Each record must contain exactly: `review_grant_id`, `review_grant_fingerprint`, `cycle_id`, `revision_sha256`, `scope_sha256`, `step_id`, `capability_id`, `capability_revision`, `inputs`, `expires_at`. The fingerprint is the current authenticated review receipt's grant_fingerprint, not a bearer token. Only `world.state` revision 1 with `{"limit":1}` (or another integer 1–200) is supported; expiry must be offset-aware and no later than the review grant expiry. Use the existing authenticated review registration and logical resource reservation operation before the internal execution-precondition inspection. `MSC_MASTER_REVIEW_RESOURCE_CAPACITY` remains the existing operator-configured logical envelope. No production grants are created by this repair. Missing/invalid policy, missing reservation, unavailable measurements or unsupported steps hold. The grant authorizes a preflight probe only, not full route invocation or plan execution. No public endpoint is added.


## Continued impact preview repair — 107

PR37-107 continued full-scope repair: `e8f2b76`, `5e61231`, `0a9f2f1`, `f21cd45`, `89d6864` implement native read-only World Model impact enumeration, independent of the immutable candidate receipt. `5f4f7f3`, `4e1f0d0` integrate it into the existing authenticated CognitiveCycleEngine.inspect_execution_preconditions, after the native lifecycle/source/revision/review fence, with final policy/expiry recheck. world.state revision 1 enumerates actual bounded selected-record counts, total counts and selected identity digests for entities, relations, predictions and events; tied boundary is explicitly ambiguous. No entity data returned. world.observe revision 1 previews exact explicit target insert/update, native state merge, current revision, scope and objective overlap, temporal legacy gate, event insertion, subscription feed/allocator, two revision increments and potential freshness/fabric effects. Rejects unknown trigger definitions, target identity fallback, stale revision, private scope markers, missing target budget and oversized inputs. Native read-only SQLite snapshot, revision/schema/data-version/path identity checks, three-second cooperative enumeration window, no actual observe invocation, no production grants, no new schema or public endpoint. Candidate cost/resource estimates and blockers preserved; mandatory/full variants do not falsely sum dependent mutation effects. `baf6a11`, `b9dc3bd`: ten regression methods, including real isolated observe parity with predicted state/revision/feed, no-write dump comparisons, read boundary tie, scope/identity/trigger rejection, exact grants, revocation and final expiry. Tests committed but not executed; fresh local git ls-remote failed DNS exit 128. PARTIAL_VALIDATION_PENDING: other catalog capabilities, sequential multi-step effect composition, authenticated project isolation, independently measured resource costs and cross-store/fabric effect enumeration still absent; no actual effect verification or dispatch authority. No manual Actions, merge or deployment; direct HTTPS/LTE without VPN unchanged. Next actionable repair PR37-109 Priority policy; 108 already IMPLEMENTED_VALIDATION_PENDING.

### Operator configuration — native impact preview

`MSC_MASTER_STEP_IMPACT_GRANTS` is a separate optional server-side JSON array, default empty/deny. Records use exactly the same binding fields as the PR37-105 step preflight grant: `review_grant_id`, `review_grant_fingerprint`, `cycle_id`, `revision_sha256`, `scope_sha256`, `step_id`, `capability_id`, `capability_revision`, `inputs`, `expires_at`. The fingerprint is the authenticated review receipt's grant_fingerprint. The grant must expire no later than the current review grant. Supported revision-1 inputs: world.state `{"limit":1}` (integer 1–200); world.observe `{"entity_id":"sensor-a","kind":"sensor","name":"Sensor alpha","state":{"reading":1},"expected_revision":12}` (illustrative values only). Observe requires a matching explicit `plan_targets` entity ID and record budget, exact normalized kind/name, bounded state, current retained world revision and legacy scope/objective checks. No temporal metadata, custom confidence/salience or source fields are supported; these are the native default legacy-observe semantics. Preview does not invoke the operation. A held candidate may be inspected, but all original blockers remain and no execution is authorized. Existing review and source checks still apply. No grant is provisioned by this change.


## Continued priority policy repair — 109

PR37-109 continued full-scope repair: `96701f0`, `e496305` add server-designated owner-objective classification, exact cycle/revision/scope/objective/current review grant fingerprint and bounded expiry; default empty/deny designation, no new token or execution authority. Urgent safety remediation is distinguished from universal unverified-effect/rollback/evidence review holds, which remain unchanged; high/critical or non-read catalog effects, write intent, hard constraint/temporal/numerical holds and concrete scope violations retain highest review priority. `fa25665`, `5d5ed86`, `b60584e` integrate into existing durable native fair-review nomination, preserve legacy receipt comparator compatibility, reject mixed policy snapshots, revalidate native sources, current review grant, validity and owner policy across the full batch, and use savepoint/readback for nomination persistence. Native order: safety, server-designated authenticated owner objective, ordinary admitted objective, discretionary review; age can promote discretionary only to ordinary, never over owner or safety. Existing causal sequence and least-recent-project tie-break retained. `dfb480d`, `390fa80` harden diagnostic matrix receipt types, duplicate IDs and stable read snapshot; matrix queue remains diagnostic, not a durable progress cursor. `841acc1`, `b01f291`, `ca59f58` add 12 regression methods including real review bearer authorization in isolated fixtures, mixed priority finite queue drain, same-tier age progress, policy mismatch/expiry and rollback. Tests committed, not executed; local git ls-remote DNS failed exit 128. PARTIAL_VALIDATION_PENDING: existing native nomination is legacy-shared only, caller-supplied bounded batches, not a complete authenticated cross-project queue or independent worker scheduler. Owner designation is server configuration plus exact authenticated review credential, not independent proof of human owner identity. Native graph requires explicit goal contract, so discretionary tier is principally a comparator/diagnostic case; no claim of production discretionary scheduling. Sustained safety or owner arrivals may starve lower tiers; bounded progress is conditional on repeated finite-batch nomination calls and no higher-tier arrivals, not verified service. No new schema, manual Actions, merge or deployment; direct HTTPS/LTE without VPN unchanged. Next actionable repair PR37-111 (resource envelopes); 110 already implemented pending validation.

### Operator configuration — owner objective priority

Optional `MSC_MASTER_OWNER_OBJECTIVE_PRIORITIES` is a server-side JSON array, default `[]`, maximum 64 entries. Each record has exactly `cycle_id`, `revision_sha256`, `scope_sha256`, `objective_sha256`, `review_grant_fingerprint`, `expires_at`. All four digest fields are lowercase SHA-256 hex. The fingerprint must match the current authenticated plan review receipt, and designation expiry must be no later than the review grant expiry. A valid designation elevates only review priority for an explicit admitted objective; safety remediation always takes precedence. No credentials or designations are provisioned. The existing internal `nominate_fair_review` entrypoint requires current review authorization for each supplied item; no new public route or background worker is added. Historical nomination receipts remain historical and are not rewritten when policy changes. Generic unverified impact/effect holds are not automatically urgent incidents; none are waived.


## Continued repair batch — PR37-111, 113, 114, 116, 117, 120, 121, 122, 124, 125

- **111** `82b936e`, `32b2b65`: native reservation admission/replay and live read feasibility now compare simultaneous logical reservations against measured cgroup/host CPU and disk headroom, using exact fractional CPU rates and summed disk demand, including other retained reservations. Unknown/insufficient headroom denies native admission. PARTIAL: declared workload estimates are not authenticated usage telemetry; no physical allocation, worker quotas or measured estimate-error calibration. Load average is a proxy and disk sample is the core DB volume, not every target volume.
- **113** `f2eaacc`, `7a8ff28`: actual HMAC-SHA256 verification of bounded, expiring source corroboration attestations pinned to exact cycle, revision, scope, lane, reference digest and retained projection. Maximum bipartite matching prevents counting the same source reference or configured trust group twice. Current review and native sources revalidated before return. PARTIAL: configured groups are administrative trust assertions, not factual independence or source truth; no provider provisioning, persistent external feed or empirically calibrated threshold; immutable candidate holds unchanged.
- **114** `5fec0d2`: strict native outcome event schema, digest and rejection provenance; missing denial transition cannot appear as proposed/deferred while rejection retained. Denial and original event are atomic with rejection via 125 savepoint. PARTIAL: native authorized/executed/uncertain/verified transitions and independent operation postconditions remain absent; simultaneous deletion of all supporting history is not detected.
- **116** `121bea9`, `2e4bd80`: exact retained lock origin matched by choice digest even with multiple same-resource conflicts; current lock required on replay; expiry retirement, lock insertion and choice journal protected by savepoint and readback. PARTIAL: same SQLite advisory lock on reported resource identity, not physical resource ownership or cross-store execution fencing.
- **117** `523e774`, `952d04a`: current owner attestation readback and bounded durable historical retrieval for same configured owner, scope, objective, graph and hard constraints; current explicit preferences override historical suggestions. New internal authenticated history inspection, no optimizer mutation. PARTIAL: historical grant credentials not reauthenticated; bounded 64-row history may omit older records; no independently authenticated learned-preference pipeline.
- **120** `4ea1b39`, `49ec4b8`: authorized world.observe footprint now includes isolated actual WorldModelStore.observe exercise using its native schema and triggers in memory, stale revision rejection, projected state and revision increment verification, rollback of entity/event/feed/revision/allocator rows. No live writes or pulses. PARTIAL: uncommitted SQLite rollback only, not compensation of a committed effect or reversal of external freshness/fabric effects; supported observe path only.
- **121** `4e3532f`: exact sealed native impact report, policy, revision and per-step grant rechecked; fresh pinned read-only world snapshot re-enumerates available world.state/world.observe footprints before return. PARTIAL: supported native adapters only, no complete cross-store inventory, sequential mutation composition or future affected-set guarantee.
- **122** `3d31270`: native same-store preflight repeats immutable revision, grant, cancellation/pause/correction/rejection and source/scope checks after health probes. Legacy execution_preflight entrypoint uses same-store fence; outer current grant/validity rechecks. PARTIAL: no execution grant or atomic external dispatch adapter; cross-store checks are observations, not a lock on future writes.
- **124** `704d489`, `f7ca7ad`: direct wake and native event page replay validate actual changed dependency digests, current status and retained lifecycle, reject resealed false delta and superseded wake; savepoint protects page and wake status updates. PARTIAL: caller-triggered authenticated fresh review only; no provider event subscription or automatic execution resumption.
- **125** `d79bd47`: bounded unchanged-evidence lookup plus exact labeled DAG equivalence under unique step-ID renaming, verifies original immutable revision before denial; savepoint couples rejection, outcome journal and deferred invalidation. Adds idempotent index on existing native_evidence_sha256/cycle_id columns (no new tables/columns). PARTIAL: not general semantic equivalence; ambiguous duplicate labels are not matched by rename heuristic; bounded lookup over 64 fails closed; external operation denial adapter absent.

Shared native integration `1f360d0` wires host admission, signed evidence inspection, owner preference history, arbitration lifecycle, impact return re-enumeration, preflight, deferred wake and rejection fences into existing core methods. No public endpoint, production credential or external worker provisioned. Existing direct HTTPS/LTE without VPN unchanged.

14 new regression methods in `f4eeedf`, `2b8a9d3`, `84c7cfd`, `32fe68b`, `418dc83`, `298dee3`, `1eb8eb7`, `30b4d22`. Tests committed but NOT executed. Local git ls-remote failed DNS (exit 128). No manual GitHub Actions, merge or deployment. Existing immutable candidate receipts are not rewritten. All ten remain PARTIAL_VALIDATION_PENDING; no promotion based on unexecuted tests. Forward implementation remains paused after 184; next scoped repair PR37-126 (decision correction chain).

### Evidence authority configuration

Optional server-side `MSC_MASTER_EVIDENCE_AUTHORITY_KEYS` is a JSON array of at most 32 records with exactly `authority`, `trust_group`, `key_hex` (unique 64 lowercase hex characters, provision a cryptographically random 32-byte key), and `lanes` (nonempty subset of memory/world/association). Default empty. An attestation has schema MSC-EVIDENCE-ATTESTATION-1.0, authority, cycle_id, revision_sha256, scope_sha256, lane, reference_sha256 (digest of retained native reference), projection_sha256, expires_at, and signature (HMAC-SHA256 over canonical ASCII JSON of all other fields). Expiry must be within the current review grant. Submit only via the existing internal authenticated inspect_execution_preconditions(..., evidence_attestations=[...]) call. Never return keys or raw source contents; only opaque attestation digests and configured corroboration counts. No execution approval or factual independence is inferred. Key provisioning, rotation, provider integration and empirical threshold validation remain operational work.


## Functional completion pass — PR37-125

- Native candidate disposition now checks retained rejection before inserting the completed cycle in its existing BEGIN IMMEDIATE transaction. Rejected unchanged scoped proposals produce a typed context hold; prior internal reasoning pulses/stage records can remain, but no new completed candidate is published. Cached completed candidate validation checks the same rejection fence in a consistent core read snapshot.
- Both exact fingerprint and renamed-graph lookup revalidate the original immutable registered core revision, native evidence, original outcome and durable denial journal. Exact labeled DAG equivalence now covers repeated labels with a shared 4,096-search-attempt bound across up to 64 retained rejection rows; exhaustion holds, never silently permits. The original unique-label fast path remains. This is exact structural equivalence, not general natural-language semantic equivalence.
- Production executive matrix state reads a bounded current core rejection overlay, excludes denied/unavailable matrices from its diagnostic review queue, and retains original immutable candidate scores/receipts for audit. This is a cross-store observation, not a distributed atomic lock; actual review admission still rechecks the core fence.
- Nine new regression methods and one additional isolated planning acceptance case (17 total) committed, unexecuted in the full repository. Seven isolated checks passed on the exact rejection module with mocked revision/outcome/journal dependencies and in-memory SQLite, including 100 random graph pairs checked against brute-force permutations and 100 renamed graphs. Blob `a7cb1fd99bfb99d8066328901a783410be03326e`. Full checkout unavailable (GitHub DNS).
- IMPLEMENTED_VALIDATION_PENDING for the original exact native scoped rejection criterion. This classification is not a claim of external execution denial, general semantic equivalence, cross-project isolation or live validation. Ordinary undeclared/unscoped legacy diagnostics remain non-authorizing and outside the exact scoped rejection contract. External operation-grant/dispatch enforcement remains a dependency of the execution transactions; no worker or operation grant was added. No production schema changes, manual Actions, merge or deployment.


## Functional completion pass — PR37-126 Decision correction chain

- `1c16276`, `8a68b21`, `a85a535`: native correction invalidates the bounded transitive reverse wake closure (including already-superseded bridges) inside the existing savepoint. Wake receipts remain unchanged; malformed matching wake receipts, cycles, more than 128 dependent identities or more than 32 correction links hold. Historical direct-only receipts are preserved; a surviving transitive stale dependency makes the chain unavailable rather than silently certifying it. No automatic historical cleanup was added.
- `6cca5c7`, `b098d02`: native correction validates root ancestry and each original registered core revision, causal sequence, native evidence, immutable outcome and retained historical review receipt before/after recording. Current replacement grant, validity, source and scope are rechecked. Prior logical reservation release remains in the caller transaction. Terminal ancestry is rechecked at native review admission; old corrected revisions are denied. Historical grants are not reactivated.
- `291c4c3`, `1e86518`, `dd1d509`, `5cd2ae4`: corrected candidates excluded from completed-result reuse and executive review queue, immutable matrix history preserved, timeline reports verified correction link count without certifying terminal currency. Cross-store matrix overlay is observational, not distributed atomicity.
- `bcfe832`, `1c1edd1`, `222f387`, `acf8064`: ten new regression methods (eight correction module, one timeline, one matrix). `2a0e636`, `d812919`: isolated planning acceptance expanded to 18 scenarios with real revision/outcome registration, authenticated synthetic review receipts, transitive wake invalidation, two-link correction and missing historical review denial.
- Local targeted correction module suite passed 20/20 (0.027s), exact module blob `839bea1d481b4f2395c3f65ff97d907d3caa896d` and exact test blob `1c1785ca02bc248f37ea7cab97f9f43c26390201` verified with git hash-object. In-memory SQLite and mocked native revision/outcome/journal dependencies, canonical digest reproduced. Timeline, matrix, full planning acceptance and production integration not executed; GitHub DNS blocked full checkout.
- IMPLEMENTED_VALIDATION_PENDING for original native scoped criterion: supersede incorrect candidate disposition while retaining audit. This does not certify external executed-effect correction, arbitrary cross-store invalidation or automatic remediation of legacy direct-only stale queues. Bounds chosen conservatively; large chains/closures require maintenance rather than silently truncating. No production schema changes, manual Actions, merge or deployment. Direct HTTPS/LTE without VPN and Master/Lab boundary unchanged. Forward transaction 185 remains paused; next scoped repair PR37-127 Plan checkpoints.
