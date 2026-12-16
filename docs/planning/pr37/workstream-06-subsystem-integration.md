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
