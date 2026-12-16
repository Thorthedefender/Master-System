# Workstream 7 — Memory, learning and adaptive intelligence

**PR37-301–PR37-350 · 50 major targets · OPEN**

Original scope trace: Reasoning; autonomy; oversight.

Candidate surfaces to inspect: services/fabric/msc_memory_fabric.py; msc_technical_semantic_memory.py; msc_technical_learning_review.py; services/learning/msc_learning_store.py; services/relational.

Master AI is the active system-wide intelligence responsible for the entire operational MSC project, not a parallel AI service. Lab AI is the separate sandbox for simulators, experiments and eventual self-building. PR37 includes Master-side Lab discovery, authorized request/response contracts, evidence review and promotion governance only; Lab internal development is out of scope. No unapproved production self-modification, expanded data access, autonomous approval, or weakened PR36 safeguards. Proposed repair targets are not assertions of confirmed defects. Inspect native implementation first; if existing behavior satisfies the criterion, verify and document rather than duplicate it.

| Transaction | Major fix / upgrade | Proposed minimum acceptance criterion | Status |
|---|---|---|---|
| PR37-301 | Memory ownership inventory | Map working, semantic, relational and learning stores to native owners. | OPEN |
| PR37-302 | Memory retrieval context | Scope, purpose, grant, revision, freshness and result cap. | OPEN |
| PR37-303 | Memory write authority | Observations, candidates, accepted memories and authoritative facts distinct. | OPEN |
| PR37-304 | Memory provenance schema | Source ID, revision, digest and evidence mandatory. | OPEN |
| PR37-305 | Memory deduplication | Repeated authorized occurrence cannot inflate accepted count. | OPEN |
| PR37-306 | Memory conflicts | Competing claims remain visible; no silent overwrite. | OPEN |
| PR37-307 | Temporal validity | Observed, effective and superseded times distinct. | OPEN |
| PR37-308 | Memory quality scoring | Relevance, completeness and provenance separated from acceptance. | OPEN |
| PR37-309 | Retrieval authorization | Filter project/principal/purpose before ranking. | OPEN |
| PR37-310 | Ranking calibration | Labeled precision, recall and stale-result rate measured. | OPEN |
| PR37-311 | Recency weighting | Stable facts not discarded merely due to age. | OPEN |
| PR37-312 | Context diversity | Reduce redundant results without suppressing contradictions. | OPEN |
| PR37-313 | Memory compression fidelity | Source links and uncertainty survive summary. | OPEN |
| PR37-314 | Index reconciliation | Detect orphan, missing and stale entries before repair. | OPEN |
| PR37-315 | Index rebuild | Isolated rebuild verifies authorized parity before switch. | OPEN |
| PR37-316 | Cache invalidation | Withdrawal/revision/expiry removes stale context. | OPEN |
| PR37-317 | Consent expiration | Expired record excluded from future retrieval; audit separately governed. | OPEN |
| PR37-318 | Memory correction | Exact affected record and derived references previewed and fenced. | OPEN |
| PR37-319 | Withdrawal propagation | Withdrawn data cannot resurface through active cache or index. | OPEN |
| PR37-320 | Retention controls | Eligible policy and holds checked; unknown provenance not deleted. | OPEN |
| PR37-321 | Memory restore validation | Synthetic restore preserves IDs, permission and provenance. | OPEN |
| PR37-322 | Capacity pressure | Throttle candidate growth or propose review; never silently drop accepted record. | OPEN |
| PR37-323 | Working-memory checkpoint | Bounded lifetime, exact revision and session scope. | OPEN |
| PR37-324 | Working-memory eviction | Mandatory context retained; truncation explicit. | OPEN |
| PR37-325 | Episodic navigation | Time-bounded source-grounded history, not invented timeline. | OPEN |
| PR37-326 | Graph traversal budget | Depth, fan-out and per-edge permission enforced. | OPEN |
| PR37-327 | Semantic query contract | Typed relevance, provenance, revision and state. | OPEN |
| PR37-328 | Identity-sensitive retrieval | Raw names cannot grant canonical record access. | OPEN |
| PR37-329 | Learning observation integrity | Source occurrence, evidence and grant bound. | OPEN |
| PR37-330 | Learning candidate dedupe | One candidate per evidence occurrence or explicit revision. | OPEN |
| PR37-331 | Learning calibration | Held-out prediction/outcome metrics, confidence not proof. | OPEN |
| PR37-332 | Feedback validation | Attributable scoped feedback; conflict visible. | OPEN |
| PR37-333 | Proposal lifecycle | Observed, proposed, reviewed, accepted, rejected, superseded explicit. | OPEN |
| PR37-334 | Learning review ranking | Evidence, impact and age without autoapproval. | OPEN |
| PR37-335 | Learning effect class | Information, preference, policy proposal and runtime change separate. | OPEN |
| PR37-336 | Effect preview | Scope, evidence and rollback feasibility without applying. | OPEN |
| PR37-337 | Learned preference boundary | Cannot override hard policy or explicit owner decision. | OPEN |
| PR37-338 | Learning versioning | Approved effect and prior revision retained. | OPEN |
| PR37-339 | Drift detection | Measure distribution/outcome drift; no autonomous policy change. | OPEN |
| PR37-340 | Learning regression gate | Proposed effect evaluated on frozen corpus before approval. | OPEN |
| PR37-341 | Learning rollback verification | Prior effect restored, caches invalidated and audit preserved. | OPEN |
| PR37-342 | Negative feedback lifecycle | Reject invalid proposal; prevent unchanged repeat loops. | OPEN |
| PR37-343 | Learning namespace isolation | One project cannot expose or alter another without grant. | OPEN |
| PR37-344 | Skill improvement proposal | Evidence-backed bounded recommendation, not self-modification. | OPEN |
| PR37-345 | Adaptive scheduling recommendation | Verified outcomes inform proposal; activation gated. | OPEN |
| PR37-346 | Evidence quality dashboard | Candidates, effects, error bands and missing labels visible. | OPEN |
| PR37-347 | Memory-to-learning lineage | Trace authorized evidence, candidate, acceptance and effect. | OPEN |
| PR37-348 | Memory scale benchmark | Measure retrieval accuracy, latency, index size and update cost. | OPEN |
| PR37-349 | Learning poisoning evaluation | Forged feedback, duplicate evidence, stale consent tested. | OPEN |
| PR37-350 | Memory adaptation acceptance | Native retrieval, correction, withdrawal, review and approved effect verified. | OPEN |

## Evidence

Record inspected baseline, observed defect or upgrade rationale, changed paths or verified no-change finding, commit, test and measured result, dependencies and limitations per transaction. No live effect without authorization. See [master ledger](README.md).
