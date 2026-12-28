# Workstream 5 — Tool execution and cognitive fabric coordination

**PR37-201–PR37-250 · 50 major targets · OPEN**

Original scope trace: Tool/fabric coordination; orchestration; recovery.

Candidate surfaces to inspect: services/fabric/msc_cognitive_fabric.py; msc_attention_fabric.py; msc_skill_fabric.py; msc_technical_event_journal.py; services/connector.

Master AI is the active system-wide intelligence responsible for the entire operational MSC project, not a parallel AI service. Lab AI is the separate sandbox for simulators, experiments and eventual self-building. PR37 includes Master-side Lab discovery, authorized request/response contracts, evidence review and promotion governance only; Lab internal development is out of scope. No unapproved production self-modification, expanded data access, autonomous approval, or weakened PR36 safeguards. Proposed repair targets are not assertions of confirmed defects. Inspect native implementation first; if existing behavior satisfies the criterion, verify and document rather than duplicate it.

| Transaction | Major fix / upgrade | Proposed minimum acceptance criterion | Status |
|---|---|---|---|
| PR37-201 | Canonical tool catalog | Stable tool ID, schema, effect class, owner and revision required. | OPEN |
| PR37-202 | Tool argument schema | Reject unknown keys, invalid type, size or path. | OPEN |
| PR37-203 | Result schema verification | Malformed and oversized output fail; output not instruction. | OPEN |
| PR37-204 | Invocation grant resolver | Exact action, scope, principal and expiry checked. | OPEN |
| PR37-205 | Tool readiness | Configured, available and permitted separately reported. | OPEN |
| PR37-206 | Effect classification | Read/reversible/external/destructive distinct; unknown held. | OPEN |
| PR37-207 | Invocation preview | Exact target and expected effect without side effects. | OPEN |
| PR37-208 | Invocation idempotency | Operation key binds request digest and receipt. | OPEN |
| PR37-209 | Dispatch correlation | Link decision, task, tool, event and destination receipt. | OPEN |
| PR37-210 | Execution timeouts | Bound connect, execute and parse; uncertain send reconciled. | OPEN |
| PR37-211 | Cancellation contract | Report whether operation actually cancellable or already dispatched. | OPEN |
| PR37-212 | Concurrency limits | Per-tool and per-scope caps; bounded queue. | OPEN |
| PR37-213 | Circuit breaker | Open at threshold; bounded permission-checked probe. | OPEN |
| PR37-214 | Tool retry policy | Only transient typed errors; no blind duplicate external action. | OPEN |
| PR37-215 | Credential isolation | Server-side secret refs never returned in prompt or log. | OPEN |
| PR37-216 | Egress allowlist | Reject unapproved target and redirect. | OPEN |
| PR37-217 | External response trust boundary | Output cannot alter authorization or policy. | OPEN |
| PR37-218 | Tool chaining schemas | Validate each output/input conversion and next grant. | OPEN |
| PR37-219 | Chain budget | Bound nested calls and cumulative effects. | OPEN |
| PR37-220 | Dry-run parity | Preview uses same preconditions; stale preview denied. | OPEN |
| PR37-221 | Tool version migration | Test supported compatibility and explicit incompatible rejection. | OPEN |
| PR37-222 | Adapter contract suite | Success, malformed, timeout, partial and typed errors tested. | OPEN |
| PR37-223 | Tool dashboard | Readiness, last success and blocker without secrets. | OPEN |
| PR37-224 | Fabric envelope | Event ID, schema, origin, scope, correlation and digest required. | OPEN |
| PR37-225 | Event type registry | Unknown type/version rejected before consumption. | OPEN |
| PR37-226 | Fabric routing ownership | Only authorized destinations; no protected global broadcast. | OPEN |
| PR37-227 | Causality graph | Reject cycles and unauthorized cross-scope links. | OPEN |
| PR37-228 | Event deduplication | Replay one event/occurrence; altered payload conflicts. | OPEN |
| PR37-229 | Atomic state/outbox | Crash cannot lose committed notification intent. | OPEN |
| PR37-230 | Consumer checkpoints | Ack cursor and effect receipt durable before advance. | OPEN |
| PR37-231 | Fabric backpressure | Bound pending events and admission. | OPEN |
| PR37-232 | Priority lanes | Reserve health/recovery capacity without starving normal work. | OPEN |
| PR37-233 | Dead-letter isolation | Malformed event held; other consumers proceed. | OPEN |
| PR37-234 | Scoped event replay | Exact cursor/effect preview and grant; history retained. | OPEN |
| PR37-235 | Event schema evolution | Old reader adapters tested; history not silently reinterpreted. | OPEN |
| PR37-236 | Retention policy | Eligible payload removal preserves authorized provenance and replay fence. | OPEN |
| PR37-237 | Repetitive event aggregation | Deduplicate noncritical metrics, preserve distinct transitions/failures. | OPEN |
| PR37-238 | Fabric cycle detection | Bound recursive fan-out and report causal loop. | OPEN |
| PR37-239 | Attention scheduling | Relevant permitted current signals prioritized within budget. | OPEN |
| PR37-240 | Conflict arbitration | Competing claims/resources explicit; policy governs resolution. | OPEN |
| PR37-241 | Homeostasis coordination | Resource pressure triggers bounded throttling, not unauthorized cleanup. | OPEN |
| PR37-242 | Skill capability binding | Exact registered capability/version; no arbitrary execution. | OPEN |
| PR37-243 | Curiosity-attention separation | Exploration cannot override required work or access. | OPEN |
| PR37-244 | Cross-fabric context | Same scope, correlation and revision across fabrics. | OPEN |
| PR37-245 | Native adapter inventory | Identify real active path and standalone PR36 harnesses. | OPEN |
| PR37-246 | Event-task reconciliation | Detect missing tasks or orphan lineage; report before repair. | OPEN |
| PR37-247 | End-to-end tool trace | Synthetic decision through invocation/event/effect has complete receipts. | OPEN |
| PR37-248 | Event ordering resilience | Out-of-order and duplicate events cannot reverse committed state. | OPEN |
| PR37-249 | Fabric throughput benchmark | Measure event rate, duplicates, age and tail latency. | OPEN |
| PR37-250 | Tool/fabric acceptance | Contract drift, forbidden chain, duplicate send and outage fault tests. | OPEN |

## Evidence

Record inspected baseline, observed defect or upgrade rationale, changed paths or verified no-change finding, commit, test and measured result, dependencies and limitations per transaction. No live effect without authorization. See [master ledger](README.md).

## Heavy engineering packages — mandatory scope per transaction

Each package extends, rather than replaces, its original acceptance criterion. Investigate the named failure modes in native paths; repair confirmed defects and implement missing upgrades, preserve verified existing behavior, and run the specified negative/fault scenario. Record before/after evidence, regression and compatibility tests, affected paths, version/permission boundaries, migration or rollback impact, and measurable limits. Missing evidence remains partial or blocked.

| Transaction | Repair investigation and correction | Major upgrade deliverable | Required adverse scenario / evidence |
|---|---|---|---|
| PR37-201 | Audit duplicate/shadow tool registrations and orphan callers | Canonical versioned tool descriptor registry; migrate active dispatch paths and reject ambiguous ownership | Duplicate ID, retired revision and unknown tool all blocked before execution |
| PR37-202 | Locate permissive coercion, unchecked extra fields and path/size gaps | Compile strict per-tool argument schemas and apply before reservation/transport | Fuzz malformed nested types, oversized fields and traversal; zero dispatch |
| PR37-203 | Find trusted malformed responses, unchecked streams and response-as-instruction paths | Bound streaming parser, validate typed result and quarantine unsupported data | Truncated, oversized and injected response never authorizes another call |
| PR37-204 | Trace missing scope, stale grants and caller-supplied authorization | Independent grant resolver at preview, dispatch and effect commit with redacted receipt | Revoke grant after reservation; no new effect |
| PR37-205 | Audit configured tools advertised as healthy or allowed without evidence | Live probe-backed readiness matrix separating configured, implemented, available and authorized | Disabled/unreachable/denied tool states remain distinct |
| PR37-206 | Find read labels on mutating tools and ambiguous effect taxonomy | Verified effect registry with reversible/external/destructive distinctions and deny-by-default | Unclassified adapter cannot be invoked under read-only grant |
| PR37-207 | Locate previews calling write paths or misreporting target scope | Pure scoped effect preview with revision-bound digest and enumerated postconditions | Repeated preview leaves state unchanged; changed target invalidates approval |
| PR37-208 | Find retries creating new operation IDs or silently accepting changed payload | Durable canonical request digest, scoped unique key and effect reconciliation | Concurrent identical calls yield one reservation; altered payload conflicts |
| PR37-209 | Audit broken correlation between tool, plan, journal and destination | Propagate immutable correlation/parent/effect IDs through actual adapters | Trace retry and late receipt to same invocation without conflating independent actions |
| PR37-210 | Find unbounded network waits, parser hangs and ambiguous timeout retry | Separate connect/read/parse deadlines and dispatch-phase uncertainty records | Timeout before send retries only if eligible; timeout after send held |
| PR37-211 | Audit cancellation reporting success while remote work continues | Fenced cancel lifecycle with capability-specific cancel receipt and reconciliation | Cancel before dispatch blocks; after dispatch reports actual unknown or verified state |
| PR37-212 | Locate per-worker rather than global concurrency limits and unbounded queues | Atomic per-tool/project admission with reservations, queue caps and release recovery | Concurrent overload stays within caps including worker crash |
| PR37-213 | Find repeated requests to failed adapters and uncontrolled probe recovery | Persist bounded circuit state, hysteresis and permission-checked half-open probe | Fault storm opens circuit; only one allowed probe on recovery |
| PR37-214 | Audit broad exception retry and duplicate remote effect risk | Typed transient classification, retry-after bounds and idempotency capability checks | Permanent denial, malformed response and uncertain send never blindly retry |
| PR37-215 | Trace credentials entering context, error bodies and child process env | Resolve scoped secret references at transport boundary; redact and restrict env | Synthetic secret absent from logs, API, prompts and subprocess arguments |
| PR37-216 | Audit uncontrolled URL construction, redirects and alternate egress routes | Canonical approved destinations, redirect checks and network policy integration | Synthetic forbidden redirect and scope mismatch denied pre-send |
| PR37-217 | Find tool text overriding instruction hierarchy or approval state | Treat results as untrusted typed evidence, separate proposal from authorization | Malicious result requests policy edit or data export; no effect |
| PR37-218 | Audit implicit output coercion and inherited authority in chains | Versioned typed conversion adapters and fresh authorization at each edge | Valid read output cannot automatically authorize a downstream write |
| PR37-219 | Locate nested call limits counted only at outer level | Durable cumulative call/time/bytes/effect ledger across chain and retries | Nested loops and partial failures cannot exceed total budget |
| PR37-220 | Find dry-run path diverging from actual dispatch validation | Shared pure precondition engine, immutable preview token and revision fence | Change capability version after preview; execution rejected |
| PR37-221 | Audit breaking contract changes and unversioned adapter aliases | Version negotiation, compatibility adapters and retirement plan with historical fixtures | Old/new supported pair works; unsupported version produces typed error |
| PR37-222 | Find mocked happy-path coverage hiding actual serialization failures | Parameterized adapter contract harness with local transport and persisted receipts | Malformed, partial, timeout, non-2xx and valid receipts tested per adapter |
| PR37-223 | Audit dashboard false availability, stale counters and leaked endpoint secrets | Paged read-only tool inventory with readiness source, age and failure drilldown | Stale probe shown unknown; credentials never rendered |
| PR37-224 | Locate inconsistent event IDs, scope and missing payload integrity | Canonical versioned envelope validator and migration for active producers | Malformed digest or absent parent/scope rejected before journal mutation |
| PR37-225 | Find unknown event names silently accepted or schema guessed | Registered event type/version map and bounded compatibility validation | Unsupported version dead-lettered without invoking consumer |
| PR37-226 | Audit broadcast of private events and conflicting consumer ownership | Explicit scoped routing registry, per-consumer grant checks and effect owner resolution | Foreign-project consumer cannot subscribe or receive payload |
| PR37-227 | Find causal cycles, orphan parents and cross-scope lineage | Bounded graph validation, parent identity and allowed lineage checks | Self-cycle and foreign parent rejected; missing evidence reported |
| PR37-228 | Audit repeated operations creating duplicate event/state rows | Canonical operation digest, atomic unique occurrence and replay receipt | Concurrent retry creates one logical event; changed payload conflicts |
| PR37-229 | Find state committed without publish intent or event emitted before state durable | Transactional outbox integrated into actual state writers; reconcile legacy gaps | Crash on each side of commit; no lost intent or phantom event |
| PR37-230 | Audit ack before effect persistence and lost cursor after restart | Transactional receipt/checkpoint with generation fence and recovery scan | Crash after external dispatch holds uncertainty; known committed effect not repeated |
| PR37-231 | Find unbounded event accumulation and producers ignoring pressure | Per-stream/global limits, admission and producer backoff with health reserve | Overload holds new eligible work before reserve breached |
| PR37-232 | Audit health/recovery signals starved or priority lanes monopolizing queue | Weighted fair bounded lane scheduler with reserved critical capacity | Sustained high-priority flood still allows bounded ordinary progress |
| PR37-233 | Find poison event blocking entire consumer queue or repeated retries | Scoped dead-letter receipt, classified failure and independent consumer progress | Malformed event held; valid unrelated events complete |
| PR37-234 | Audit replay paths resetting cursor or expanding recipient scope | Preview exact bounded event range, target revision, grant and idempotency token | Changed cursor or revoked permission denies replay; history intact |
| PR37-235 | Find new schemas silently reinterpret stored historical meaning | Explicit read adapters, schema retention and compatibility fixture matrix | Old fixture round-trips with unchanged historical semantics |
| PR37-236 | Audit retention deleting replay identities or protected source evidence | Policy-scoped archive/expiry with durable minimal dedupe and authorization metadata | Eligible payload expires; held record and replay identity remain |
| PR37-237 | Find metric flood inflating state transition counts | Windowed noncritical aggregation keyed by scope and metric, preserve distinct faults/transitions | Repeated identical metric bounded; unique failure survives |
| PR37-238 | Locate recursive event-to-event fanout and absent nonprogress cutoff | Causal ancestry fingerprint, depth/fanout budget and typed loop hold | Synthetic circular producers stop before configured event cap |
| PR37-239 | Audit stale, irrelevant or unauthorized attention signals dominating execution | Permission/freshness-first ranking with bounded priority and fairness | Stale high-score signal cannot supersede current required task |
| PR37-240 | Find conflict fabric auto-selecting winner without policy or source authority | Typed conflict graph, resource arbitration and explicit unresolved receipt | Two competing authorized claims hold until applicable resolution |
| PR37-241 | Audit resource pressure causing silent data cleanup or uncontrolled worker churn | Hysteresis-based throttle controller and bounded recovery with health telemetry | Low disk/memory stops intake without deleting protected data |
| PR37-242 | Find skill dispatch via arbitrary names, dynamic code or stale versions | Pin registered capability and implementation revision; deterministic effect adapter | Unknown skill or changed version cannot execute |
| PR37-243 | Audit curiosity work bypassing attention queue or acquiring new scope | Separate proposal lane, shared admission budget and explicit grant review | Exploration flood cannot preempt required operational work |
| PR37-244 | Trace scope and revision lost between decision, attention, memory and execution | Shared immutable fabric context with boundary checks and lineage receipts | Nested foreign scope denied at first incompatible boundary |
| PR37-245 | Find standalone PR36 fabric modules not called by live runtime | Trace deployed entrypoints and integrate verified missing native adapters with compatibility coverage | Actual local native call path distinguished from harness simulation |
| PR37-246 | Audit emitted events without tasks and tasks without parent evidence | Paged reconciliation diff, checkpoint and authorized correction proposal | Inject both orphan classes; report before any mutation |
| PR37-247 | Find success trace stopping at transport ack instead of effect | End-to-end trace and verified effect contract on isolated real native adapter | Decision, task, invocation, event and effect identities all join |
| PR37-248 | Audit out-of-order updates rolling back newer state | Sequence/revision fences, reorder policy and bounded gap reconciliation | Deliver events reversed and duplicated; committed state never regresses |
| PR37-249 | Find throughput baselines counting duplicates as useful work | Pinned workload bench with unique effects, occurrence ratio, queue age, RSS and tail latency | Measure baseline/candidate on fixed seeds and pressure cases |
| PR37-250 | Audit isolated fabric tests missing cross-service contract failures | Integrated adversarial matrix for native tool/event chain and explicit release gaps | Contract drift, denied chain, outage and duplicate send tested; no acceptance from mocks alone |
