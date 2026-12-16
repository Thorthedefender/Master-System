# Workstream 6 — Whole-system integration and subsystem management

**PR37-251–PR37-300 · 50 major targets · OPEN**

Original scope trace: Master-wide orchestration; tools; reliability; Lab interface only.

Candidate surfaces to inspect: server_runtime.py; services/ingest; services/identity; services/relational; services/learning; services/fabric; services/connector; services/storage; services/migrations.

Master AI is the active system-wide intelligence responsible for the entire operational MSC project, not a parallel AI service. Lab AI is the separate sandbox for simulators, experiments and eventual self-building. PR37 includes Master-side Lab discovery, authorized request/response contracts, evidence review and promotion governance only; Lab internal development is out of scope. No unapproved production self-modification, expanded data access, autonomous approval, or weakened PR36 safeguards. Proposed repair targets are not assertions of confirmed defects. Inspect native implementation first; if existing behavior satisfies the criterion, verify and document rather than duplicate it.

| Transaction | Major fix / upgrade | Proposed minimum acceptance criterion | Status |
|---|---|---|---|
| PR37-251 | Subsystem interface architecture | Canonical read/propose/execute/verify while retaining native owner. | OPEN |
| PR37-252 | Dependency readiness map | Blocked dependency yields typed hold per action. | OPEN |
| PR37-253 | Ingest orchestration | Read actual queue and invoke bounded authorized native processing. | OPEN |
| PR37-254 | Ingest review prioritization | Age/evidence ranking without pressure-based autoapproval. | OPEN |
| PR37-255 | Blocked-source coordination | Exact block receipt and recovery prerequisite; scoped retry. | OPEN |
| PR37-256 | Handoff reconciliation | Verify destination and receipt; ambiguous send held. | OPEN |
| PR37-257 | Ingest integrity checks | Hash and source revision verified before downstream invocation. | OPEN |
| PR37-258 | Routing oversight | Unsupported, conflicting and protected destinations held. | OPEN |
| PR37-259 | Folder upload continuity | Resume/finalize idempotently with retained receipt. | OPEN |
| PR37-260 | Identity enrollment coordination | Explicit consent and scoped native enrollment required. | OPEN |
| PR37-261 | Identity ambiguity management | Unresolved raw names not canonical persons. | OPEN |
| PR37-262 | Identity correction propagation | Authorized changes update dependent references with revision and provenance. | OPEN |
| PR37-263 | Relationship extraction orchestration | Source-backed candidates and uncertainty retained. | OPEN |
| PR37-264 | Graph consistency | Declared endpoint, predicate and scope validated. | OPEN |
| PR37-265 | Relational memory intake | Authorized native review; no automatic acceptance from edge. | OPEN |
| PR37-266 | Relational memory withdrawal | Correct scoped memory and invalidate affected context. | OPEN |
| PR37-267 | Semantic intake | Native source-backed candidates and receipts. | OPEN |
| PR37-268 | Semantic acceptance separation | Recommendation cannot bypass owner review. | OPEN |
| PR37-269 | Semantic index freshness | Missing or stale index not called complete. | OPEN |
| PR37-270 | Learning review coordination | Prioritize evidence-backed observations without autoaccepting. | OPEN |
| PR37-271 | Learning effect application | Only approved versioned effect through native owner, receipt verified. | OPEN |
| PR37-272 | Learning rollback | Authorized reversal retains audit and invalidates derived context. | OPEN |
| PR37-273 | Cognitive runtime integration | Demonstrate actual cycle, decision and execution path. | OPEN |
| PR37-274 | Technical coordinator wiring | Manifest stages use concrete authorized adapters and typed outcomes. | OPEN |
| PR37-275 | Technical event journal wiring | Selected operational producers/consumers integrated with dedupe. | OPEN |
| PR37-276 | Subsystem health aggregation | Actual readiness, rates and faults with freshness. | OPEN |
| PR37-277 | Native command routing | Resolve exact authorized handler; ambiguous alias rejected. | OPEN |
| PR37-278 | Storage capacity coordination | Throttle before reserve breach; no protected deletion. | OPEN |
| PR37-279 | Backup coordination | Verified store set and approved destination; manifest receipt. | OPEN |
| PR37-280 | Restore preview | Isolated target and verified manifest before authorized restore. | OPEN |
| PR37-281 | Migration coordination | Report compatibility; incompatible writes held. | OPEN |
| PR37-282 | Deployment awareness | Actual image, desired target and unknown separated. | OPEN |
| PR37-283 | Connector integration | Authenticated proxy and scoped credentials only. | OPEN |
| PR37-284 | Connector outage isolation | Dependent external work holds; local permitted work continues. | OPEN |
| PR37-285 | Project namespace propagation | Cross-project adversarial isolation across selected services. | OPEN |
| PR37-286 | Calendar capability inventory | Distinguish implemented and placeholder; no invented events. | OPEN |
| PR37-287 | Notification routing | Authorized recipients, dedupe and redaction. | OPEN |
| PR37-288 | Financial/medical boundary audit | Actual implemented capability and consent limits; unavailable held. | OPEN |
| PR37-289 | Generation artifact coordination | Verify provenance, grant, budget and review before delivery. | OPEN |
| PR37-290 | Sync reconciliation | Detect version conflicts; no protected blind overwrite. | OPEN |
| PR37-291 | API contract harmonization | Consistent typed errors, revisions and pagination. | OPEN |
| PR37-292 | Control Center coordination | Consolidated actual state with source drilldown and approvals. | OPEN |
| PR37-293 | Lab request handoff | Only approved scoped experiment request; absent interface held. | OPEN |
| PR37-294 | Lab result review | Integrity-checked result evidence, not executable authority. | OPEN |
| PR37-295 | Lab promotion governance | Isolated testing plus explicit approval and normal release process. | OPEN |
| PR37-296 | Cross-system compensation | Partial failure preserves receipts and allows scoped correction. | OPEN |
| PR37-297 | Cross-system lineage | Trace authorized intake to verified result; missing links explicit. | OPEN |
| PR37-298 | Native integration gap repair | Implement verified missing path with bounded adapter; unavailable dependencies blocked. | OPEN |
| PR37-299 | Whole-system failure scenarios | Fault each connected subsystem; unaffected work continues. | OPEN |
| PR37-300 | Subsystem acceptance matrix | Native, permission, synthetic, live evidence recorded separately. | OPEN |

## Evidence

Record inspected baseline, observed defect or upgrade rationale, changed paths or verified no-change finding, commit, test and measured result, dependencies and limitations per transaction. No live effect without authorization. See [master ledger](README.md).

## Heavy engineering packages — mandatory scope per transaction

Each package extends, rather than replaces, its original acceptance criterion. Investigate the named failure modes in native paths; repair confirmed defects and implement missing upgrades, preserve verified existing behavior, and run the specified negative/fault scenario. Record before/after evidence, regression and compatibility tests, affected paths, version/permission boundaries, migration or rollback impact, and measurable limits. Missing evidence remains partial or blocked.

| Transaction | Repair investigation and correction | Major upgrade deliverable | Required adverse scenario / evidence |
|---|---|---|---|
| PR37-251 | Find competing generic wrappers and undocumented native effect ownership | Standard read/propose/execute/verify adapter protocol mapped to real service owners | Same resource cannot be mutated through alternate unguarded interface |
| PR37-252 | Audit readiness assessed globally rather than per-operation dependencies | Action-specific dependency graph, typed hold and freshness checks | Missing one dependency blocks affected action only |
| PR37-253 | Trace Master ingest status reads and actual approved processing entrypoints | Integrate bounded native ingest coordinator with queue revision, receipts and scheduling budget | Synthetic staged artifact proceeds via actual native path, no fabricated completion |
| PR37-254 | Find review pressure promoting candidates without evidence or consent | Evidence/age-based prioritizer and scoped review recommendation with preserved approval gate | Large backlog and high score never autoapprove protected item |
| PR37-255 | Audit blocked jobs requeued without resolving block cause | Map exact block receipt, recoverability class, preview and authorized retry path | Permanent integrity block stays held across scheduler restart |
| PR37-256 | Find missing downstream receipt causing blind delivery retry | Native handoff reconciliation with operation identity, destination contract and uncertainty state | Simulate lost ack after effect; no duplicate import |
| PR37-257 | Audit stale staged bytes and source revision drift across adapters | Verify source digest and revision immediately before authorized handoff | Modify bytes after preview; no downstream send |
| PR37-258 | Find routing fallback silently changing protected or unsupported destination | Canonical destination capability check, conflict hold and typed route evidence | Conflicting and unknown route never auto-staged |
| PR37-259 | Audit resume/finalize replay reassembling accepted bytes or deleting sole source | Use durable folder receipt, verified archive and idempotent native finalization | Interrupt and repeat finalization; same job, payload cleanup only after durable source |
| PR37-260 | Find identity creation via raw mention or bypass of enrollment API | Route Master proposals through scoped consent and explicit native enrollment | Unknown raw alias cannot create canonical person |
| PR37-261 | Audit ambiguous names and confidence-driven associations | Expose raw reference candidates, ambiguity reason and owner-confirmed resolution flow | Two same-name subjects remain unresolved |
| PR37-262 | Find authorized identity correction not invalidating downstream context | Revisioned correction event, exact affected-reference graph and cache invalidation | Old association inaccessible after authorized correction |
| PR37-263 | Audit extraction treating hypotheses as declared relationship edges | Native relationship candidate interface with provenance, uncertainty and review | Unsupported inferred relation cannot become accepted edge |
| PR37-264 | Find orphan graph endpoints, duplicate edges and cross-scope relations | Bounded integrity audit, endpoint/predicate validation and authorized correction preview | Inject invalid edge; unaffected graph remains readable |
| PR37-265 | Audit relational memory acceptance through generic Master write path | Route intake and review through native scoped memory owner | Extraction success alone does not authorize acceptance |
| PR37-266 | Find withdrawn relationship memory retained in derived contexts | Native correction/withdrawal receipt and dependent revision invalidation | Withdraw scoped memory; subsequent retrieval excludes it |
| PR37-267 | Audit semantic candidates missing source occurrence or grant | Integrate source-backed native intake and idempotent candidate receipt | Duplicate occurrence yields same candidate; revoked source denied |
| PR37-268 | Find generic tool or scheduler bypassing semantic review | Separate recommend and accept capabilities with exact preview binding | Master recommendation cannot execute acceptance without authorization |
| PR37-269 | Audit accepted record missing index or stale index advertised complete | Revisioned index health and bounded reconciliation preview | Drop index entry; freshness gap visible until verified rebuild |
| PR37-270 | Find learning backlog prioritization conflated with lesson approval | Native review candidate ranking and evidence-quality/age metadata | Backlog pressure does not alter accepted effect count |
| PR37-271 | Audit learning effects applied from model output or stale review | Use native versioned effect application, approval fence and postcondition receipt | Edited proposal after approval rejected |
| PR37-272 | Find rollback deleting historical lesson evidence or leaving stale context | Scoped native rollback, correction receipt and dependent cache invalidation | Authorized rollback preserves old audit and restores prior effect |
| PR37-273 | Audit cognitive runtime represented by standalone harness only | Wire actual cycle/decision/verification route through deployed runtime and isolate fixture | Trace native entrypoint to committed verified result |
| PR37-274 | Find technical coordinator stages using placeholder outcomes | Bind manifest stages to concrete scoped native adapters and typed effect receipts | Missing stage capability produces held run rather than simulated success |
| PR37-275 | Audit event journal disconnected from active state mutations | Integrate selected real producers/consumers with atomic outbox and revision fence | Crash/replay native transition yields one logical event |
| PR37-276 | Find stale aggregate counters and health optimistic on missing source | Build per-source freshness and bounded operational status aggregation | Unavailable source displayed unknown; other counts remain valid |
| PR37-277 | Audit command alias ambiguity and direct unguarded handler calls | Canonical command registry, typed request parsing and action grant checks | Forged alias or unknown command cannot invoke mutation |
| PR37-278 | Find intake ignoring actual disk reserve and cleanup of protected originals | Integrate measured capacity admission and owner-reviewed retention preview | Disk pressure holds intake; existing source hashes unchanged |
| PR37-279 | Audit incomplete backup store list or unapproved destination | Coordinate native backup manifest with required-store inventory, digests and grant | Missing required store makes backup incomplete |
| PR37-280 | Find restore operating directly on active paths or unchecked archive | Isolated restore preview with integrity, scope and overwrite denial | Invalid manifest or active target rejected before writes |
| PR37-281 | Audit runtime enabling incompatible writes before migration complete | Migration readiness contract and staged dependency barrier | Old schema missing required column holds affected capability |
| PR37-282 | Find desired deployment revision reported as running revision | Read actual image/commit and readiness separately from approved target | Failed rollout reports prior actual version and target mismatch |
| PR37-283 | Audit connector bypass via direct unscoped transport | Route external adapters through authenticated scoped connector, redact credentials | Unauthorized direct target denied; local synthetic proxy verifies |
| PR37-284 | Find connector outage blocking local work or causing send storms | Dependency-specific hold/circuit state and safe local continuation | Offline connector holds external effect; unrelated local task succeeds |
| PR37-285 | Audit missing project context in native subsystem APIs and caches | Propagate trusted project/principal fields and enforce query/receipt scope | Same ID in separate projects cannot leak across adapters |
| PR37-286 | Find calendar directory or placeholder advertised as active capability | Inventory actual implemented calendar operations and supported grants | Unavailable calendar write held; no fabricated event |
| PR37-287 | Audit notification duplicate delivery and unapproved recipient expansion | Scoped notification adapter with content minimization and idempotent delivery intent | Repeat same event; one authorized notice; wrong recipient denied |
| PR37-288 | Find sensitive financial/medical surfaces treated as generic available tools | Explicit capability and consent inventory with restricted-purpose policies | Placeholder or missing grant yields unavailable/denied without accessing data |
| PR37-289 | Audit generated artifacts missing provenance, budget or review state | Native generation request/receipt adapter and verification before delivery | Artifact with wrong scope or digest not delivered |
| PR37-290 | Find sync conflict resolved by blind last-write-wins | Revision comparison, typed conflict and scoped reconciliation preview | Concurrent protected updates retained pending resolution |
| PR37-291 | Audit inconsistent status/error conventions and unbounded lists | Versioned typed API adapters, pagination and legacy compatibility tests | Unsupported version or malformed page produces explicit error |
| PR37-292 | Find UI aggregating invented readiness or hiding pending approvals | Master operational overview with native source links, revisions and blocked reason | Unavailable subsystem clearly labeled, no false complete count |
| PR37-293 | Audit Master-to-Lab handoff exporting excessive or unapproved data | Authorized minimum-data request schema, budget and explicit unavailable state | Missing Lab interface or consent prevents dispatch |
| PR37-294 | Find Lab returned output treated as executable proposal authority | Integrity/provenance validation, review queue and untrusted result handling | Injected code/config request cannot alter running Master |
| PR37-295 | Audit experimental result automatically promoted to production | Master-side release governance with isolated verification and explicit approval | Successful experiment alone cannot deploy or change runtime |
| PR37-296 | Find cross-system failure leaving inconsistent partial effects | Scoped compensation plan bound to actual receipts and revision checks | Inject second-stage failure; first effect retained and corrective path explicit |
| PR37-297 | Audit lineage missing between ingest, accepted memory and learning effect | Join actual source/occurrence/candidate/effect IDs and flag gaps | Synthetic full trace identifies missing link without inventing it |
| PR37-298 | Find verified integration gaps hidden by generic shim or simulated result | Implement bounded native adapter only where real owner/contract exists; record blocked dependencies | Prove direct local native path or leave partial, never stub success |
| PR37-299 | Audit single-service happy-path integration tests | Composite isolated outage, stale state, denial and duplicate tests across real connected services | One failed subsystem cannot stop independent authorized work |
| PR37-300 | Find release matrix conflating fixture success, live status and acceptance | Per-subsystem native call, permission, fault, migration and owner-proof matrix | Missing evidence remains explicit partial/blocked |
