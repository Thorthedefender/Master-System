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

## Heavy engineering packages — mandatory scope per transaction

Each package extends, rather than replaces, its original acceptance criterion. Investigate the named failure modes in native paths; repair confirmed defects and implement missing upgrades, preserve verified existing behavior, and run the specified negative/fault scenario. Record before/after evidence, regression and compatibility tests, affected paths, version/permission boundaries, migration or rollback impact, and measurable limits. Missing evidence remains partial or blocked.

| Transaction | Repair investigation and correction | Major upgrade deliverable | Required adverse scenario / evidence |
|---|---|---|---|
| PR37-301 | Trace duplicate stores and undocumented read/write ownership | Build memory ownership catalog with actual native adapters and per-class lifecycle mapping | Every active memory path maps to authoritative store; unknown capabilities held |
| PR37-302 | Find retrieval missing purpose, source revision or bounded scope | Canonical retrieval context with fresh permission and query limits at every native boundary | Forged scope, stale revision and excessive result cap rejected |
| PR37-303 | Audit observations promoted directly to facts or accepted memory | Separate typed observation, candidate, accepted and authoritative write contracts with owner review | Unreviewed observation cannot appear in accepted memory |
| PR37-304 | Find accepted records lacking source identity, revision or integrity | Versioned provenance manifest and source validation before acceptance | Changed source digest prevents new acceptance |
| PR37-305 | Audit duplicate occurrence and copied evidence inflating memory counts | Canonical occurrence key, transactional dedupe and provenance-aware merge preview | Concurrent duplicate intake produces one candidate/accepted identity |
| PR37-306 | Find contradictory memory overwriting historical claims | Revisioned competing claim groups, confidence/authority metadata and explicit resolution | New contradictory source remains separately visible until authorized review |
| PR37-307 | Audit current retrieval using superseded or not-yet-effective records | Time-valid retrieval schema and as-of revision queries | Historical and current queries return correct distinct versions |
| PR37-308 | Find confidence scores conflated with completeness or authority | Multi-factor quality assessment with labeled calibration and independent acceptance checks | High relevance with invalid provenance still ineligible |
| PR37-309 | Trace access checks after ranking and cache keys missing scope | Permission-first native query predicates and retrieval reauthorization | Foreign record never enters ranking, cache or response |
| PR37-310 | Audit ranking metrics biased by duplicate and irrelevant records | Versioned labeled corpus and baseline-relative precision/recall/staleness report | Adversarial distractors evaluated with repeatable seeds |
| PR37-311 | Find age decay suppressing stable evidence or favoring recent unsupported claims | Type-aware temporal ranking and freshness policy | Stable authorized fact remains retrievable; stale time-sensitive fact flagged |
| PR37-312 | Audit top-k dominated by redundant copies and conflicting evidence discarded | Lineage-aware diversity ranking with contradiction preservation | Multiple derivative copies do not crowd out independent opposing claim |
| PR37-313 | Find summary losing qualifiers, source links or negation | Structured source-grounded compression and fidelity validator | Compare golden source/summary claims and uncertainty labels |
| PR37-314 | Audit index entries outliving withdrawal or missing accepted revisions | Bounded index/store reconciliation diff with revision checkpoint and repair preview | Injected orphan, missing and stale entries all detected |
| PR37-315 | Find in-place rebuild serving mixed revision or losing records | Isolated index generation, parity verification and atomic activation fence | Crash before switch leaves prior index intact |
| PR37-316 | Trace stale retrieval caches after corrections or permission changes | Dependency-index invalidation, bounded TTL and permission recheck | Revoked grant or changed source cannot reuse cached result |
| PR37-317 | Audit expired consent still allowing reasoning access | Consent-aware retrieval fence, separate permitted audit access and explicit hold | Advance clock past grant expiry; content excluded |
| PR37-318 | Find correction APIs changing wrong occurrence or overwriting newer record | Revision-bound correction preview with downstream impact and append-only receipt | Concurrent update invalidates old preview |
| PR37-319 | Audit withdrawn content resurfacing via embeddings, summaries or derived cache | Track derived references and invalidate active retrieval paths with evidence | Withdraw source then query all native retrieval routes; no withdrawn result |
| PR37-320 | Find indiscriminate cleanup ignoring retention policy and holds | Scoped retention eligibility engine, immutable preview and authorized archive/remove receipt | Unknown provenance or active hold blocks deletion |
| PR37-321 | Audit backup omitting indices, grants or provenance | Isolated restore manifest with accepted IDs, integrity and permission checks | Restore synthetic store; authorized retrieval parity verified |
| PR37-322 | Find capacity pressure silently evicting accepted data | Admission throttle, bounded candidate queue and reviewable storage remediation | Low disk denies new intake without altering accepted hashes |
| PR37-323 | Audit volatile context lost on restart or restored under changed scope | Versioned working-memory checkpoint with session binding and expiration | Restart same scoped run restores valid context; foreign session denied |
| PR37-324 | Find context eviction removing mandatory constraints or critical source | Protected context partition, deterministic optional eviction and truncation receipt | Oversized input preserves constraints or fails safely |
| PR37-325 | Audit fabricated episodic timeline from missing evidence | Bounded as-of operational history query with actual event references and gaps | Missing event interval reported unknown |
| PR37-326 | Find graph traversal unbounded or bypassing edge permissions | Budgeted depth/fanout and permission-aware traversal with cycle detection | Cross-project edge excluded; dense cycle terminates within cap |
| PR37-327 | Audit semantic query response omitting revision, relevance or provenance | Versioned typed query/result contract and supported legacy adapter | Malformed query rejected; results expose actual source/revision and status |
| PR37-328 | Find name matching expanding identity-sensitive retrieval scope | Explicit confirmed subject binding and purpose-limited native access | Ambiguous aliases cannot expose canonical private record |
| PR37-329 | Audit learning observations missing source occurrence or consent | Validated observation envelope, durable evidence and exact grant binding | Forged occurrence or unauthorized source rejected |
| PR37-330 | Find repeated observations creating inflated lesson candidates | Transactional dedupe on source/revision/occurrence with explicit supersession | Duplicate and changed-evidence paths yield correct identities |
| PR37-331 | Audit confidence used as correctness without outcome labels | Pinned held-out calibration fixture, outcome linkage and reliability metrics | Report per-class error/calibration and missing-label rates |
| PR37-332 | Find anonymous feedback changing lessons and conflicts hidden | Attributable scoped feedback, source validation and competing-feedback records | Forged feedback denied; opposing valid feedback both visible |
| PR37-333 | Audit proposal lifecycle allowing skipped review or terminal reopening | Atomic versioned candidate state machine and typed transition receipts | Rejected proposal cannot become accepted without authorized new revision |
| PR37-334 | Find queue ranking driven solely by volume or inferred confidence | Evidence/impact/age prioritizer with fairness, review gate and bounded paging | High backlog cannot produce autoaccepted effect |
| PR37-335 | Audit informational updates treated as permission or runtime changes | Typed effect classes with owner-specific review and risk constraints | Preference proposal cannot become executable policy edit |
| PR37-336 | Find effect preview incomplete or mutating before approval | Pure impact preview with exact revision, affected targets and compensation viability | Preview no writes; changed target invalidates approval |
| PR37-337 | Audit learned preferences overriding hard constraints or explicit instruction | Preference precedence resolver, effect scope and hard-policy fence | Learned preference cannot bypass explicit denial |
| PR37-338 | Find applied learning effect lacks version or prior state | Durable approved effect revision chain, rollback reference and verified native application | Concurrent newer effect blocks stale rollback |
| PR37-339 | Audit silent distribution drift and unmeasured outcome degradation | Versioned drift monitor with labeled outcomes and review-only recommendations | Synthetic distribution shift raises diagnostic, does not activate policy |
| PR37-340 | Find untested lesson effects regressing existing behavior | Frozen regression corpus, candidate-versus-baseline evaluation and approval evidence | Candidate regression blocks activation |
| PR37-341 | Audit rollback marking success without restored state or cache invalidation | Scoped compensating effect with postcondition verification and correction lineage | Restore prior effect, preserve history, invalidate dependent context |
| PR37-342 | Find rejected candidates recurring unchanged or negative feedback discarded | Rejection fingerprint, supersession criteria and bounded negative-feedback reconciliation | Repeated unchanged proposal remains rejected |
| PR37-343 | Audit learning sharing private data or effects between projects | Namespace-isolated observation, candidate, effect and cache access | Same source IDs in two projects cannot leak or mutate foreign records |
| PR37-344 | Find improvement proposals interpreted as permission to edit runtime | Evidence-backed skill enhancement request schema and owner-controlled change path | Proposal contains executable change request; no production mutation |
| PR37-345 | Audit adaptive scheduling based on unverified or biased outcome counts | Verified outcome metrics, constrained adjustment proposal and policy review | Failed/held tasks not counted as success; no autonomous policy activation |
| PR37-346 | Find evidence dashboard hiding unlabeled outcomes or exposing raw private data | Redacted bounded quality/review metrics with freshness and missing-label visibility | Counts match scoped receipts; unknown metric stays unknown |
| PR37-347 | Audit gaps between source, memory candidate, accepted record and learning effect | Native lineage join and bounded integrity reconciliation with correction preview | Orphan effect flagged; full valid trace reconstructible without raw payload leak |
| PR37-348 | Find retrieval benchmark counting unauthorized or duplicate results as hits | Pinned multi-scale corpus, permission-aware recall, latency and index/update resource profile | Compare candidate/baseline with identical workload and zero unauthorized results |
| PR37-349 | Audit susceptibility to poisoned evidence, duplicated feedback and expired consent | Adversarial regression matrix with provenance, independence and authority gates | Forged feedback and stale consent fail without changing accepted effect |
| PR37-350 | Find acceptance based on isolated stores or mocked learning success | Native end-to-end retrieval/correction/withdrawal/review/effect verification with retained audit | All mandatory boundaries and adverse paths tested; real-host gaps remain explicit |
