# PR36 workstream 06 — Relational memory

50 planned transactions. Each remains open until implementation, executable evidence, and applicable owner/host acceptance are recorded. Historical baseline is not current. See master ledger for gates and dependency rules.

| Transaction | Repair / upgrade | Acceptance evidence |
|---|---|---|
| PR36-251 | Memory scope contract | only authorized explicit assertions may enter relational memory |
| PR36-252 | Separate memory from relationship evidence | stored memory never substitutes for original provenance |
| PR36-253 | Memory eligibility registry | each allowed technical or explicitly declared link type has a rule |
| PR36-254 | Consent and access check | unauthorized source or withdrawn permission blocks memory creation |
| PR36-255 | Sensitive inference exclusion | no inferred private interpersonal state or sensitive attribute stored |
| PR36-256 | Explicit association intake | declared endpoints and predicate required before candidate creation |
| PR36-257 | Memory candidate lifecycle | pending, accepted, declined and retired states distinguishable |
| PR36-258 | Memory provenance schema | source revision and assertion identity attached to every accepted item |
| PR36-259 | Memory identity fingerprint | same authorized assertion yields one logical memory |
| PR36-260 | Occurrence provenance preservation | duplicate occurrence retains receipt but not additional memory |
| PR36-261 | Memory scope isolation | project or person grant cannot be widened by memory conversion |
| PR36-262 | Memory owner selection | declared authorized destination used, not guessed owner |
| PR36-263 | Memory conflict classification | contradictory assertion held for explicit resolution |
| PR36-264 | Memory correction semantics | approved correction supersedes without overwriting source |
| PR36-265 | Memory withdrawal propagation | withdrawn source disables associated active memory per policy |
| PR36-266 | Retention deadline propagation | derived item cannot outlive applicable source policy |
| PR36-267 | Deletion and minimization workflow | authorized removal verified across active indexes |
| PR36-268 | Memory source revision tracking | stale revision marked and not presented as current |
| PR36-269 | Temporal validity contract | explicit effective intervals validated without imputation |
| PR36-270 | Bitemporal lookup | as-of query cannot include records first available later |
| PR36-271 | Technical association conversion | synthetic component dependency becomes an eligible memory with receipt |
| PR36-272 | Explicit declared-link conversion | authorized labeled fixture persists exactly declared relationship |
| PR36-273 | Unsupported predicate routing | unrecognized relation remains a review candidate |
| PR36-274 | Memory evidence sufficiency gate | missing source identity cannot be treated as evidence |
| PR36-275 | Memory review preview | authorized reviewer sees provenance and intended destination |
| PR36-276 | Memory approval authorization | scoped reviewer required; unauthorized decision causes no mutation |
| PR36-277 | Memory conversion idempotency | retry produces same accepted memory key |
| PR36-278 | Memory write transaction | memory and source reference commit atomically |
| PR36-279 | Concurrent conversion protection | competing workers create one active logical record |
| PR36-280 | Memory outbox dispatch | downstream notification follows durable committed memory |
| PR36-281 | Interrupted conversion recovery | pending attempt resumes without duplicate accepted record |
| PR36-282 | Memory projection reconciliation | read-only audit identifies missing or conflicting derived links |
| PR36-283 | Orphan memory handling | missing source quarantines result rather than inventing replacement |
| PR36-284 | Memory retrieval scope filter | unauthorized relationships never returned or counted in detail |
| PR36-285 | Memory query pagination | static result sets paginate without omissions or duplication |
| PR36-286 | Memory query explainability | authorized result includes declared source and active version |
| PR36-287 | Memory search index integrity | index resolves to canonical current records |
| PR36-288 | Memory cache invalidation | correction or withdrawal invalidates affected cached entries |
| PR36-289 | Memory UI empty-state repair | distinguish no eligible memories from failed projection |
| PR36-290 | Memory UI history | authorized viewer sees prior revisions and reason categories |
| PR36-291 | Memory backlog reason metrics | eligible, held, failed and completed counts reconcile |
| PR36-292 | Memory yield denominator | compare accepted eligible unique assertions rather than raw events |
| PR36-293 | Legacy memory migration | old records preserve identifiers and provenance or become explicit holds |
| PR36-294 | Legacy unverified memory review | untraceable material never automatically promoted |
| PR36-295 | Memory schema restart test | repeat initialization preserves data and active versions |
| PR36-296 | Memory fault injection suite | crashes, unavailable owner and conflict fixtures recover or hold |
| PR36-297 | Memory access regression suite | cross-scope leakage, revoked consent and forbidden inference fail closed |
| PR36-298 | Memory performance benchmark | bounded queries and conversion queues tested on synthetic technical graph |
| PR36-299 | Relational memory end-to-end fixture | declared link reaches authorized memory and retrieval with receipt |
| PR36-300 | Relational memory acceptance report | zero-memory diagnosis and eligible conversion rate recorded without arbitrary quota |
