# Workstream 4 — Autonomous operation and task management

**PR37-151–PR37-200 · 50 major targets · IMPLEMENTATION STARTED** (2 implemented awaiting validation, 32 partial awaiting validation, 16 open).

Original scope trace: Autonomy; reliability; workload hardening.

Candidate surfaces to inspect: services/fabric/msc_technical_run_coordinator.py; msc_cognitive_runtime.py; msc_curiosity_fabric.py; msc_homeostasis_fabric.py; services/jobs.

Master AI is the active system-wide intelligence responsible for the entire operational MSC project, not a parallel AI service. Lab AI is the separate sandbox for simulators, experiments and eventual self-building. PR37 includes Master-side Lab discovery, authorized request/response contracts, evidence review and promotion governance only; Lab internal development is out of scope. No unapproved production self-modification, expanded data access, autonomous approval, or weakened PR36 safeguards. Proposed repair targets are not assertions of confirmed defects. Inspect native implementation first; if existing behavior satisfies the criterion, verify and document rather than duplicate it.

| Transaction | Major fix / upgrade | Proposed minimum acceptance criterion | Status |
|---|---|---|---|
| PR37-151 | Autonomy modes | Off, observe, propose and scoped execute; absent config nonmutating. | PARTIAL_VALIDATION_PENDING |
| PR37-152 | Autonomy action allowlist | Unknown or broader action rejected. | PARTIAL_VALIDATION_PENDING |
| PR37-153 | Run budget envelope | Enforce runtime, steps, resource and effect caps. | PARTIAL_VALIDATION_PENDING |
| PR37-154 | Durable run record | Objective, policy, plan digest and terminal reason survive restart. | PARTIAL_VALIDATION_PENDING |
| PR37-155 | Scheduler registry | Bounded cadence and ownership; unknown schedules disabled. | PARTIAL_VALIDATION_PENDING |
| PR37-156 | Cadence validation | Reject excessive, zero or conflicting intervals. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-157 | Due-task inventory | Checkpointed paged selection, no full-store scan per tick. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-158 | Task lifecycle | Only legal queued/reserved/running/held/terminal transitions. | PARTIAL_VALIDATION_PENDING |
| PR37-159 | Task fairness | Measure bounded progress for lower-priority authorized work. | PARTIAL_VALIDATION_PENDING |
| PR37-160 | Worker lease fencing | One claim owner; expired worker cannot commit. | PARTIAL_VALIDATION_PENDING |
| PR37-161 | Dispatch uncertainty | Ambiguous external effect held for reconciliation, never blindly resent. | PARTIAL_VALIDATION_PENDING |
| PR37-162 | Attempt receipt identity | Durable attempt ID, reason and timestamp; replay idempotent. | PARTIAL_VALIDATION_PENDING |
| PR37-163 | Retry classification | Only typed transient errors retried. | PARTIAL_VALIDATION_PENDING |
| PR37-164 | Backoff and jitter | Capped delay and retry budget prevent storm. | PARTIAL_VALIDATION_PENDING |
| PR37-165 | Retry budget preservation | Requeue cannot reset attempts or extend authority. | PARTIAL_VALIDATION_PENDING |
| PR37-166 | Dead-letter inventory | Paged reasons and recovery prerequisites; no silent reopen. | PARTIAL_VALIDATION_PENDING |
| PR37-167 | Scoped replay | Exact revision, preview digest and grant; prior failure retained. | PARTIAL_VALIDATION_PENDING |
| PR37-168 | Cancellation fence | Stop future dispatch while tracking in-flight effect. | PARTIAL_VALIDATION_PENDING |
| PR37-169 | Pause and drain | Bound drain time and expose unresolved work. | PARTIAL_VALIDATION_PENDING |
| PR37-170 | Emergency stop | Authenticated stop persists across restart. | PARTIAL_VALIDATION_PENDING |
| PR37-171 | Emergency resume | Explicit authority, readiness and unresolved-effect checks. | PARTIAL_VALIDATION_PENDING |
| PR37-172 | Task dependencies | Children await verified prerequisites; failure holds. | PARTIAL_VALIDATION_PENDING |
| PR37-173 | Cross-run conflict locks | Competing mutations serialized; independent work continues. | PARTIAL_VALIDATION_PENDING |
| PR37-174 | Resource admission | CPU/memory/disk reserve checked before claim. | PARTIAL_VALIDATION_PENDING |
| PR37-175 | Active run deduplication | Equivalent objective/scope/revision yields one active run. | PARTIAL_VALIDATION_PENDING |
| PR37-176 | Task expiry | Expired tasks cannot execute after outage. | PARTIAL_VALIDATION_PENDING |
| PR37-177 | Recurring schedule revision | Changes only future runs; past receipts immutable. | PARTIAL_VALIDATION_PENDING |
| PR37-178 | Missed-run policy | Skip or bounded catch-up; no limitless replay. | PARTIAL_VALIDATION_PENDING |
| PR37-179 | Maintenance windows | Timezone-aware permitted windows and explicit exceptions. | PARTIAL_VALIDATION_PENDING |
| PR37-180 | Idle workload policy | Only owner-enabled candidates; no invented objectives. | PARTIAL_VALIDATION_PENDING |
| PR37-181 | Curiosity proposals | Exploration yields suggestions, not authority for data access. | PARTIAL_VALIDATION_PENDING |
| PR37-182 | Health-triggered diagnosis | Bound and deduplicate diagnostic tasks. | PARTIAL_VALIDATION_PENDING |
| PR37-183 | Preauthorized recovery automation | Only reversible allowed action with budget and verification. | PARTIAL_VALIDATION_PENDING |
| PR37-184 | Task success validation | Durable effect or verified no-op required. | PARTIAL_VALIDATION_PENDING |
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

## Heavy engineering packages — mandatory scope per transaction

Each package extends, rather than replaces, its original acceptance criterion. Investigate the named failure modes in native paths; repair confirmed defects and implement missing upgrades, preserve verified existing behavior, and run the specified negative/fault scenario. Record before/after evidence, regression and compatibility tests, affected paths, version/permission boundaries, migration or rollback impact, and measurable limits. Missing evidence remains partial or blocked.

| Transaction | Repair investigation and correction | Major upgrade deliverable | Required adverse scenario / evidence |
|---|---|---|---|
| PR37-151 | Audit missing mode defaults and accidental mutation in observe mode | Explicit persisted mode machine and capability/effect gates | Absent or invalid setting performs no write |
| PR37-152 | Find unregistered actions and scope broadening during auto-execution | Per-mode allowlist with exact adapter action binding | Injected unknown action denied before claim |
| PR37-153 | Audit uncounted nested work and budget resets | Durable cumulative run budget with reservation and debit ledger | Nested retries cannot exceed step/time/effect caps |
| PR37-154 | Find volatile run objectives and lost terminal reasons | Versioned run record with plan digest, policy and checkpoint | Restart reconstructs same objective and state |
| PR37-155 | Audit duplicate schedules and uncontrolled worker creation | Durable scheduler registry with unique ownership and bounded cadence | Two schedulers cannot activate same job twice |
| PR37-156 | Find zero/negative or overly frequent schedules | Typed cadence validation and config impact preview | Invalid interval rejected without schedule change |
| PR37-157 | Audit full-table due-task polling and missed rows | Indexed keyset due selection and checkpointed bounded batch | Concurrent insertion does not skip eligible task permanently |
| PR37-158 | Find illegal task transitions and terminal reopening | Atomic transition table with expected revision and typed receipts | Stale worker cannot reopen succeeded task |
| PR37-159 | Audit starvation by high-volume producer | Scoped fair scheduler with age and reserved capacity | Sustained permitted workload meets declared progress bound |
| PR37-160 | Find duplicate claims and late completion from expired lease | Atomic lease tokens/generations and commit fence | Two claims race; exactly one valid worker |
| PR37-161 | Audit timeouts followed by blind duplicate send | Dispatch phase receipt and uncertainty reconciliation queue | Kill after external send; no automatic resend |
| PR37-162 | Find lost attempt IDs and inconsistent retry receipts | Append-only attempt ledger bound to task generation | Repeat ack returns same result without extra attempt |
| PR37-163 | Audit broad exception retry and permanent denial loops | Typed retry classification and terminal/review holds | Permission and integrity errors never auto-retry |
| PR37-164 | Find fixed tight polling and unbounded backoff | Capped exponential jitter and synthetic-clock tests | Concurrent transient failures do not storm adapter |
| PR37-165 | Audit requeue resetting attempts or scope | Preserve retry state and grant across generations unless explicit recovery | Repeated requeue cannot extend budget |
| PR37-166 | Find dead letters hidden or reopened by background scan | Paged terminal inventory with reason, failed effect and recovery prerequisites | Restart and dedupe leave terminal item stopped |
| PR37-167 | Audit replay from legacy unchecked paths | Scoped preview/digest, idempotency key and revision-bound authorization | Replay altered target or stale token rejected |
| PR37-168 | Find cancellation races between claim and dispatch | Atomic cancel/dispatch fence and in-flight effect tracking | Cancel before begin blocks send; after send tracks outcome |
| PR37-169 | Audit pause continuing claims and indefinite drain | Durable pause state, bounded drain timeout and unresolved inventory | Worker hangs; drain returns explicit held state |
| PR37-170 | Find stop only in memory or limited to one worker | Authenticated persistent emergency latch checked at all mutation boundaries | Restart with stop engaged; no new dispatch |
| PR37-171 | Audit resume without recovery of uncertain effects | Explicit resume preview and verified quiescence/authorization | Unresolved dispatched task blocks unsafe restart |
| PR37-172 | Find child tasks executing on queued instead of verified dependencies | Typed prerequisite outcomes and dependency hold propagation | Parent fails or cancels; child not dispatched |
| PR37-173 | Audit overlapping runs mutating same target | Scoped resource reservations with fencing and conflict detection | Two projects independent; same target serialized |
| PR37-174 | Find intake exceeding memory, disk or CPU reserves | Admission controller with measured capacity and bounded reservations | Synthetic disk pressure refuses new work |
| PR37-175 | Audit duplicate active objectives and reused IDs | Canonical goal/scope/revision key with atomic active uniqueness | Duplicate events create one active run |
| PR37-176 | Find stale scheduled tasks executing after long outage | Expiry and deadline policy checked immediately before dispatch | Advance clock past expiry; hold or expire |
| PR37-177 | Audit schedule edits rewriting past receipts | Versioned schedule revisions, future-only activation | Change cadence; historical run identity intact |
| PR37-178 | Find unlimited missed-job catch-up after restart | Per-job bounded catch-up/skip contract and lag metrics | Simulate long outage; cap missed runs |
| PR37-179 | Audit timezone and maintenance-window bypass | Time-aware allowed-window validator and explicit exceptions | DST and overnight window cases obey bounds |
| PR37-180 | Find idle work inventing new objectives | Owner-enabled maintenance catalog with mode/grant checks | Empty approved queue remains idle |
| PR37-181 | Audit curiosity generating unapproved access or writes | Proposal-only curiosity queue with evidence and rate limits | Untrusted suggestion requests export; no effect |
| PR37-182 | Find health events causing duplicate diagnostic storms | Threshold/hysteresis, deduped bounded diagnostic jobs | Repeated same unhealthy probe creates one active diagnosis |
| PR37-183 | Audit automatic remediation using destructive or unknown action | Preauthorized reversible recovery catalog with budget and postcondition | Unregistered repair stays held |
| PR37-184 | Find tasks marked done on request acceptance alone | Typed effect verifier and durable no-op proof | Adapter returns pending receipt; task remains pending |
| PR37-185 | Audit malformed checkpoint restore and cross-scope replay | Versioned checkpoint schema, digest and exact scope validation | Tampered checkpoint held |
| PR37-186 | Find orphan child tasks and missing trigger lineage | Persistent run/task/event graph with parent integrity checks | Orphan event linkage explicit, not fabricated |
| PR37-187 | Audit takeover after lease expiry with unknown dispatch | Quiescence proof, reconciliation and generation-fenced transfer | Expired dispatched lease cannot simply be stolen |
| PR37-188 | Find mode changes activated with stale config | Preview impacted tasks, validate policy and atomically activate revision | Disable mode stops writes while read reconciliation remains |
| PR37-189 | Audit inflated success counts and hidden held work | Durable per-state aggregates with bounded query and freshness | Mixed outcome summary exactly matches receipts |
| PR37-190 | Find operator queue actions unscoped or unversioned | Preview/pause/cancel/replay contracts with authorization and receipts | Cross-project operation denied |
| PR37-191 | Audit scheduler lag and leaked reservations invisible | Scoped metrics for due age, leases, budget and blocked reason | Stuck task visible without secret payload |
| PR37-192 | Find only homogeneous short-running task tests | Mixed duration, priority, dependency and resource pressure harness | Measure fairness and timeout under varied workload |
| PR37-193 | Audit recovery only from clean shutdown | Inject crash at reserve, begin, external result and commit boundaries | Each boundary preserves effect identity and state |
| PR37-194 | Find one failed dependency stopping all tasks | Dependency-specific holds and bounded independent execution | Disable adapter; unaffected work verifies success |
| PR37-195 | Audit repeated events generating task explosion | Canonical trigger dedupe and bounded event/task linkage | Storm fixture limits tasks and receipt growth |
| PR37-196 | Find caps enforced only in simple sequences | Property tests across nested tasks, retries and cancellation | Random sequence cannot exceed cumulative budget |
| PR37-197 | Audit checkpoint continuity across long restart cycles | Durable replay ledger and isolated multi-restart test | No duplicate committed effect across repeated restarts |
| PR37-198 | Find scheduler implementation only tested with mocks | Wire verified native registered adapter through approved isolated execution | Native call and effect receipt traced end-to-end |
| PR37-199 | Audit forged scope and emergency control bypass | Composite authorization, stop and lease fault regression suite | Stop while grant changes; all future writes denied |
| PR37-200 | Find acceptance claiming unattended success from standalone harness | Mode-specific native evidence, resource measurements and host-proof checklist | All unresolved real integration gaps documented as partial/blocked |


## PR37 implementation batch 151–152

PR37-151 `04023a7`: durable OFF/OBSERVE/PROPOSE/SCOPED_EXECUTE mode journal, separate exact operator transition grant, chained receipts, atomic revision checks, effective OFF on missing/revoked/expired/invalid authorization, read-only status. PR37-152 `a0bdf8f`: closed mode-specific action allowlist with exact native catalog capability/action/revision/method/route binding, pinned plan step, scope and mode digest, current review authorization and lifecycle/source checks. Both PARTIAL: no native autonomous dispatcher, execution grant, run claim or scheduler; SCOPED_EXECUTE does not authorize mutation. Existing operator-initiated routes unchanged. Eighteen regression methods submitted, unexecuted; additive mode table requires migration verification. Mode journal bounded to 256 transitions; exhaustion holds pending reviewed archival procedure. Validation run 49922536708 passed all ten jobs for 001–150 at dde5094 (7,508 passed, 1 skipped, zero failures); this does not certify new commits or native execution/host acceptance. Existing 001–150 validation workflow checks that 151–500 are OPEN; future full-range workflow must update scope before running. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved.

Next scoped transaction: PR37-153 (Run budget envelope).


## PR37 implementation batch 153–154

PR37-153 `b2174da`: exact server-configured cumulative steps, elapsed-ms, CPU-ms, disk-byte and zero-effect budget; persistent no-reset envelope, nested/retry precharges, idempotent attempt ledger, deadline and clock checks. PR37-154 `cebb1f6`: native versioned review-run record, objective/plan/scope/source/mode/policy/review bindings, atomic debit checkpoint, terminal receipts and internal recovery holds. Both PARTIAL: logical review accounting only, no worker/dispatcher, physical resource enforcement or verified external effects. Internal methods require exact current review and action admission; no new public write endpoint. Recovery is explicitly invoked, not automatic; no automatic resume. Twenty regression methods added, unexecuted. Additive tables require migration/rollback testing. Prior validation 001–150 passed at dde5094; new revisions not validated. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved.

Next scoped transaction: PR37-155 (Scheduler registry).


## PR37 implementation batch 155–156

PR37-155 `700a80d`: durable server-configured scheduler registry, exact schedule/job ownership, disabled tombstones, indexed due times and atomic compare-and-set local nomination with stale-pin rejection and no catch-up bursts. PARTIAL: no scheduler process, worker claims or task dispatch. PR37-156 `86d793d`: typed 60–86400 second metadata and 300–86400 second proposal cadence, exact aggregate nominal rate limits (three/minute overall, two/minute/owner), read-only configuration impact preview pinned before core reconciliation, unchanged due-time preservation and non-accelerating interval changes. Implementation submitted, validation pending; cadence is nominal, not instantaneous concurrency or host capacity enforcement. Twenty regression methods added, unexecuted. Additive registry tables/index require migration/rollback verification. Bounded history and latest-nomination-only retention require later archival policy. Prior validation 001–150 passed at dde5094, not new revisions. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved.

PR37-155 local repair candidate: [independent scheduler cadence reconstruction](LOCAL_SCHEDULER_CADENCE_REPAIR_2026-12-23.md). Existing partial status and paused forward frontier remain unchanged.

Next scoped transaction: PR37-157 (Due-task inventory).


## PR37 implementation batch 157–158

PR37-157 `61fdb5e`: bounded indexed due inventory with eight-row pages plus lookahead, durable CAS checkpoint, fixed sweep cutoff and config/mode pin invalidation. Completed sweeps revisit unconsumed or repositioned entries; nomination remains separately fenced. Implementation submitted, validation pending. PR37-158 `1017c98`: atomic local task materialization from persisted nomination, unique schedule/sequence identity, typed state machine and chained transition receipts, stale revision rejection, current-mode/config and expiry checks, terminal-state fencing. PARTIAL: native worker RUNNING/SUCCEEDED/FAILED transitions intentionally unavailable; local reservation is not a worker claim. Nineteen regression methods added, unexecuted. Additive tables/index require migration/rollback verification; no automatic tick, dispatch, worker authorization or effect verification. Lifetime registry 1024 tasks and 64 events/task require reviewed archival policy. Previous validation 001–150 passed at dde5094, not new revisions. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved.

PR37-158 local repair candidate: [strict task lifecycle receipt parsing](LOCAL_TASK_RECEIPT_REPAIR_2026-12-23.md). Existing partial status and paused forward frontier remain unchanged.

## PR37 implementation batch 159–160

PR37-159 `4aa5044`: bounded retained-task review fairness, least-recently-reserved owner ordering, age and deterministic tie-breaks, two global/one per-owner reservation caps, current policy and event-budget filtering; native fair reservation checks share a write transaction. PARTIAL: no measured sustained-workload progress bound, priority classes, automatic scheduler or live multi-project isolation. PR37-160 `bd55571`: durable single local review lease per task, hashed random token, generation and exact task-revision fences, exclusive expiry, bounded 30-second window and explicit recovery to HELD/EXPIRED; native coordinator rejects unfenced reserve/release. PARTIAL: holder is not an authenticated worker, no native execution or external completion/commit adapter; no real worker race or independent effect verification. Twelve new regression methods submitted but unexecuted; additive lease table migration/rollback, retained-history scan performance and sustained fairness validation outstanding. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved.

PR37-159/174 local repair candidate: [independent retained capacity evidence validation](LOCAL_FAIR_CAPACITY_REPAIR_2026-12-23.md). Existing partial statuses and the paused forward frontier remain unchanged.

## PR37 implementation batch 161–162

PR37-161 `30691ca`: typed, generation-bound uncertainty evidence intake, atomic durable schedule quarantine, task HELD transition when possible, independent task-event fence and bounded reconciliation inventory. No retry or clearance authority; a late report with the latest lease may be recorded after expiry or local cancellation. PARTIAL: no native dispatch, external send/timeout integration, or independently verified reconciliation; older superseded lease reports not accepted. PR37-162 `3a57596`: stable task/generation attempt identities, append-only start and typed acknowledgment receipts, exact pin and idempotency checks, pending-attempt reservation/nomination holds and explicit expired-attempt recovery to uncertainty. PARTIAL: local review only, not actual worker attempt/transport receipts; replays require latest lease and no native retry adapter exists. Sixteen new regression methods submitted but unexecuted. Additive tables/indexes require migration/rollback verification; bounded retained-history scan cost and corruption/deletion resilience require load and recovery testing. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved.

## PR37 implementation batch 163–164

PR37-163 `d302bca`: closed typed local-failure taxonomy, exact lease/start binding, append-only classification and acknowledgment, unknown/transport reconciliation quarantine, permanent permission/integrity/policy holds, and local-only transient candidacy. PARTIAL: evidence intake is trusted internal reporting, not verified native exception classification; no external retries or automatic clearance. PR37-164 `9deb798`: deterministic bounded exponential delay with attempt/schedule-derived jitter, retained classification history, exact not-before admission fence in fair selection, reservation and nomination/materialization, and provisional four-transient-failure lifetime schedule cap. PARTIAL: no native dispatcher, actual concurrent workload measurements, scheduler wakeup, or reviewed reset/archival policy. Fifteen new regression methods submitted but unexecuted. Backoff base 4 seconds, cap 30 seconds, maximum four retained transient failures, no success reset; policy constants provisional. Additive classification table requires migration/rollback testing; retained-history scan cost and deletion resilience remain outstanding. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved.

## PR37 implementation batch 165–166

PR37-165 `588bb2a`: independent chained retry debit journal, one charge per classified transient attempt, immutable schedule owner/project/action and task grant-mode/config/expiry pins, validated receipt-to-debit correspondence at review admission and attempt start, atomic debit/classification/ack transaction, no refund or reset. PARTIAL: current authority checks remain review-only; no actual retry adapter or operator reset/migration reconciliation workflow. Existing transient histories without matching debits fail closed rather than silently replenishing the budget. PR37-166 `141a571`: bounded read-only task-ID keyset inventory of terminal, held, elapsed, uncertain, permanent-failure and budget-exhausted review work, typed failure reasons, evidence digests and explicit recovery prerequisites. PARTIAL: no native failed-effect adapter, external reconciliation or scoped replay; inventory covers retained local tasks, not a distributed dead-letter broker. Sixteen new regression methods submitted but unexecuted. Additive debit table requires migration/rollback verification; retained history integrity checks are not deletion-proof, and pagination is not a frozen multi-page snapshot. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved.

## PR37 implementation batch 167–168

PR37-167 `668c009`: exact revision/scope/dead-letter/current-mode/config preview, separate revocable operator replay-review grant, expiry and token checks, one-use grant and idempotent request receipt, retained original authority and failure context. PARTIAL: review receipt only, no replay dispatcher, new execution authority, budget reset or terminal reopening; no authenticated external effect reconciliation. PR37-168 `5670f62`: atomic terminal cancellation and task-scoped fence, claim/start/requeue denial, immutable pending-at-cancellation evidence and current unresolved status, late uncertainty evidence remains admissible without restoring work. PARTIAL: no real worker stop/signal or cancel-versus-external-send race adapter; independent schedule nominations are not cancelled unless existing uncertainty/attempt fences apply. Sixteen new regression methods submitted but unexecuted. Additive replay/cancellation tables require migration/rollback verification; prior terminal cancellations without fence receipt remain terminal but historical in-flight snapshot cannot be reconstructed. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved.

## PR37 implementation batch 169–170

PR37-169 `fc79f34`: durable revision-bound pause, admission fence for nomination/materialization, fair reservation, revalidation and attempt start, nonblocking drain snapshots with bounded deadline and explicit unresolved state; existing acknowledgments, reservation release and evidence recovery remain possible. PARTIAL: trusted internal pause, no native worker drain signal or physical quiescence verification, logical timeout only; no automatic resume. PR37-170 `81dd1ed`: separate exact revision/control-hash operator emergency-stop grant, authenticated token and expiry checks, append-only stop history plus independent durable latch, pause escalation, due-inventory and replay-request fences, stop remains active after expiry/revocation/restart. PARTIAL: native local review lane only, not a global MSC process/worker kill switch; no independently verified external-send boundary or emergency resume. Seventeen new regression methods submitted but unexecuted. Provisional drain window 0–60 seconds (30 default), max 32 entries/page, scans bounded by retained task registry; database contention/wall-clock performance and migrations/rollback not verified. Control histories and latch corroborate each other but are not resistant to deletion of both or rollback to an old consistent database. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved.

## PR37 implementation batch 171–172

PR37-171 `ab11c37`: separately authenticated exact-revision resume grant, stable readiness preview with task/evidence/config/mode pins, unresolved local work and retained schedule hold rejection, preserved historical emergency latch and explicit stop/resume history. PARTIAL: local review admission only, physical worker quiescence and external dispatch readiness cannot be verified; no actual execution grant. PR37-172 `6ac9a32`: immutable pre-claim same-owner/project dependency manifest and event pin, strict creation ordering prevents cycles, typed parent outcome checks at revalidation, fair selection, reservation and attempt start, explicit local review acknowledgment versus unavailable independent actual-outcome verifier, terminal failure and uncertainty holds. PARTIAL: local review prerequisite only can be satisfied, native successful execution and verified external outcomes unavailable; no automatic dependency declaration from task plans or background propagation. Sixteen new regression methods submitted but unexecuted. Provisional maximum eight parents and 32 traversal depth, additive dependency table migration/rollback and concurrency/load testing outstanding. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved.

## PR37 implementation batch 173–174

PR37-173 `084d60a`: server-derived project/capability conflict key, atomic unique lock acquisition at reservation, lifecycle event and exact reservation digest binding, conflict checks in fairness and new attempt start, conservative retained locks for unresolved work, explicit legacy fallback. PARTIAL: local review capability scope only; no arbitrary target mutation, cross-process external-send adapter, or actual multi-project support (native registry remains legacy-shared). PR37-174 `5c471da`: Linux CPU affinity/cgroup-v2 quota and load proxy, host/cgroup memory headroom, actual SQLite-volume free disk, logical active reservation accounting, pre-claim capacity denial and lease-bound measurement receipt. PARTIAL: no native worker quota reservation, live resource-pressure validation, continuous measurement at dispatch or cgroup-v1 support. Eighteen new regression methods submitted but unexecuted. Provisional two active reservations, 250 millicores/128 MiB memory/64 MiB disk per review, baseline 256 MiB memory and 512 MiB free disk. Unknown metrics fail closed; host load is not CPU utilization and may conservatively deny container admission. Additive conflict-lock table and prior lease reconciliation, migrations/rollback, load and real target race tests outstanding. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved.

## PR37 implementation batch 175–176

PR37-175 `93e632a`: canonical active review-run key from exact objective, scope and selected verified plan revision material, unique partial SQLite index, bounded validated active scan and conservative legacy objective/scope fence, prevention of new budget allocation for duplicate active runs, explicit terminal release, pause/stop checks at native review-run open/charge. PARTIAL: material identity rather than semantic paraphrase equivalence; no native execution worker or distributed deduplication; legacy keyless active runs require explicit closure, index migration/rollback and contention tests outstanding. PR37-176 `e877fa3`: exclusive task deadline and clock checks before new/repeated attempt start, stale lease rejection, nomination config/time-window fence, exact-revision explicit expiry and bounded keyset sweep, preservation of unresolved attempts and conflict locks, latest expired attempt recovery into uncertainty without terminal reopening. PARTIAL: native local review only; no external dispatch boundary, automatic outage scheduler, or independently verified external outcomes. Seventeen regression methods submitted but unexecuted. Provisional active-run scan cap 1024 and expiry page max 32 (default eight). No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved.

## PR37 implementation batch 177–178

PR37-177 `713ac0a`: append-only nomination history linked to original config/definition digest, original deadline and predecessor, latest-head/count and adjacent receipt consistency checks, historical read-only receipt lookup, idempotent historical task receipt retrieval, future-only new nomination config binding, clock-regression checks, lazy preservation of last legacy nomination. PARTIAL: earlier overwritten pre-upgrade nominations cannot be reconstructed, existing materialized tasks remain conservatively held after policy revision until normal expiry/closure; no automatic reauthorization or migration validation. PR37-178 `b808daf`: explicit optional per-schedule coalesce_one (default) and skip_missed policy, constant-work lag/slot arithmetic, persisted skipped-slot count and disposition, no catch-up bursts, due-inventory preview and skipped decision materialization denial. PARTIAL: no background outage scheduler, bounded catch-up execution adapter, or live load/clock validation. Seventeen new regression methods submitted but unexecuted. Provisional history cap 4096 retained nomination decisions per schedule; exhaustion fails closed, no archival policy yet. A skip consumes a decision sequence but creates no task; a full missed interval is the skip threshold. Both policies advance next due to observation time plus current interval; no fixed-phase replay. Additive table migration/rollback, database contention and historical integrity performance verification outstanding. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved.

## PR37 implementation batch 179–180

PR37-179 `1c75ca8`: optional IANA-zone weekly maintenance windows, half-open local boundaries, overnight/week rollover, explicit nonoverlapping UTC-instant allow/deny exceptions, DST fold handling, config validation and due/nomination/materialization/claim/start checks, historical window policy pin. PARTIAL: legacy schedules remain unrestricted unless configured, no external dispatch adapter or tzdata deployment verification; both repeated fall-back wall-clock folds allowed and nonexistent spring times never occur. PR37-180 `a67e38e`: opt-in idle_only metadata-read schedules, separate server-configured exact owner/definition/expiry catalog approval, no invented objectives, ordinary due work and active/unresolved local work precedence, mode/pause/window/retry/conflict gates, immutable catalog approval receipt, no implicit grant refresh. PARTIAL: server configuration owner label is not independently authenticated per-owner authorization; no background idle worker or external execution adapter. Eighteen new regression methods submitted but unexecuted. Provisional limits sixteen weekly windows and sixteen exceptions per schedule, each exception max 24 hours, catalog max 32 entries. Safe local release/ack paths bypass new-work window/catalog gates but retain original lease and policy checks. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved.

## PR37 implementation batch 181–182

PR37-181 `a1d5727`: fixed metadata-review suggestion catalog, exact retained task/evidence and mode pins, immutable proposal receipts, idempotency, hourly and retained queue caps, pause/current-task gates, paginated inventory; no export/write/arbitrary target or data access. PARTIAL: trusted internal suggestion intake only; no autonomous exploration worker, authenticated human proposal disposition or promotion. PR37-182 `5325f70`: native Linux resource sample intake, typed CPU/memory/disk pressure, two-sample confirmation and recovery hysteresis, cadence/gap/cooldown limits, hash-chained sample history and one active diagnosis per metric, mode/admission control pins. PARTIAL: diagnostic proposals only, not executable tasks; no periodic sampler, independent service health adapter or verified remediation. Seventeen new regression methods submitted but unexecuted. Provisional limits four curiosity proposals per hour, 512 retained proposals, 2048 health samples, minimum sample spacing 30 seconds, reset streak after gap greater than 120 seconds, 300-second reopening cooldown; retention exhaustion fails closed, no archival yet. Thresholds are conservative engineering defaults. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved.

## PR37 implementation batch 183–184

PR37-183 `b944ea3`: exact token/preview-bound reversible local recovery catalog, only hold_expired_unstarted_reservation, current mode/control and task/lease/conflict pins, no-start/no-pending checks, unique generation and grant, four/hour budget and retained receipt cap, postcondition verification and idempotent repeat. Follow-up pins grant fingerprint to dedicated lifecycle event and corroborates receipt budget with events. PARTIAL: only local protective HELD transition; no automatic worker, external repair or independently verified reversible external action. PR37-184 `f3196fb`: typed task outcome assessment, pending/uncertain/review-only distinction, durable recovery effect and current exact-state local hold no-op proofs, backing event/receipt verification, no success on transport or review acknowledgment. PARTIAL: actual task SUCCEEDED remains unavailable; local proof is not task outcome or external effect. Seventeen new regression methods submitted but unexecuted. Provisional recovery limits four/hour, 256 retained recoveries, 512 retained local proofs; no automatic archival. Requires SQLite JSON functions for audit, migration/rollback and runtime tests outstanding. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved.

Existing PR37-154 local repair candidate: [durable review-run integrity and evidence](LOCAL_RUN_INTEGRITY_REPAIR_2026-12-23.md). Status unchanged; forward work remains paused.

Next scoped transaction: PR37-185 (Checkpoint integrity).
