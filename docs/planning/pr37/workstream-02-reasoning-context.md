# Workstream 2 — Advanced reasoning and contextual intelligence

**PR37-051–PR37-100 · 50 major targets · IMPLEMENTATION STARTED**

Original scope trace: Core reasoning/orchestration; decision flow; guardrails.

Candidate surfaces to inspect: services/fabric/msc_cognitive_cycle.py; msc_cognitive_fabric.py; msc_logic_rules.py; msc_conflict_fabric.py; msc_uncertainty_preservation.py.

Master AI is the active system-wide intelligence responsible for the entire operational MSC project, not a parallel AI service. Lab AI is the separate sandbox for simulators, experiments and eventual self-building. PR37 includes Master-side Lab discovery, authorized request/response contracts, evidence review and promotion governance only; Lab internal development is out of scope. No unapproved production self-modification, expanded data access, autonomous approval, or weakened PR36 safeguards. Proposed repair targets are not assertions of confirmed defects. Inspect native implementation first; if existing behavior satisfies the criterion, verify and document rather than duplicate it.

| Transaction | Major fix / upgrade | Proposed minimum acceptance criterion | Status |
|---|---|---|---|
| PR37-051 | Reasoning request contract | Validate objective, constraints, evidence scope, output schema and budget. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-052 | Cognitive lifecycle | Durable context, inference, verification and disposition stages; no partial-as-final. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-053 | Context manifest | Every input has origin, revision, grant and relevance; flag missing evidence. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-054 | Context retrieval relevance | Labeled fixtures exclude irrelevant and cross-project distractors. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-055 | Temporal context integrity | Changed chronology and stale facts tested. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-056 | Identity grounding | Raw names never implicitly associate with confirmed identities. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-057 | Relationship grounding | Accepted declared relations retain source and uncertainty. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-058 | Semantic context selection | Rank permitted memories; resist adversarial distractors. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-059 | Working-memory isolation | Concurrent sessions cannot read or overwrite intermediate context. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-060 | Context budget allocation | Reserve mandatory constraints before optional material. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-061 | Compression fidelity | Golden tests retain material evidence, uncertainty and source links. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-062 | Contradiction detection | Conflicting assertions both preserved. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-063 | Contradiction adjudication | Resolution requires applicable authority and evidence; otherwise unresolved. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-064 | Uncertainty propagation | Repeated source cannot increase independent confidence. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-065 | Evidence independence | Copied lineage does not count as corroboration. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-066 | Claim verification | Material claim links to admissible evidence or is marked hypothesis. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-067 | Missing-information strategy | Clarification or safe conditional outcome when prerequisite absent. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-068 | Abstention calibration | Measure unsupported conclusions on labeled unknown cases. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-069 | Assumption ledger | Changed assumptions invalidate dependent outcomes. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-070 | Counterexample search | Bounded opposing evidence check retains material disconfirmers. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-071 | Alternative hypotheses | Compare plausible explanations on same evidence. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-072 | Causal reasoning safeguards | Correlation and precedence not labeled causation without justification. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-073 | Multi-step consistency | Invalid dependency blocks final conclusion. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-074 | Rule applicability | Check premises, scope and exceptions; unknown not true. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-075 | Rule precedence | Conflicts resolve explicitly or hold. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-076 | Rule revision replay | Same evidence and version reproduce structured result. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-077 | Constraint verification | Independent deterministic check of all hard constraints. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-078 | Numerical reasoning checks | Recompute totals, units and ranges. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-079 | Temporal reasoning checks | DST, duration and event order fixtures pass. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-080 | Structured inference output | Separate facts, hypotheses, uncertainty and next actions. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-081 | Confidence calibration | Report held-out task-class calibration metrics. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-082 | Context injection resistance | Imported instructions cannot override controlling request or grant. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-083 | Model response validation | Malformed or unauthorized proposal rejected. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-084 | Model capability negotiation | Only configured eligible model selected; unavailable held. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-085 | Inference fallback hierarchy | Fallback preserves constraints, scope and budget. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-086 | Reasoning timeout | Bound inference and verifier stages; recoverable incomplete outcome. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-087 | Reasoning loop termination | Repeated state and nonprogress stop at configured cap. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-088 | Reasoning deduplication | Equivalent current authorized request reuses valid result; changed evidence recomputes. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-089 | Conclusion revision comparison | Explain material outcome change with evidence revision. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-090 | Evidence rationale summary | Concise evidence and alternatives; no private intermediate trace. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-091 | Domain reasoning adapters | Typed operational, identity, relational and learning inputs. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-092 | Long-context evaluation | Critical facts and constraints survive varied position/distractors. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-093 | Ambiguous intent handling | Speculation and request cannot become approval. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-094 | Multi-goal separation | Independent objectives remain separate; conflicts surfaced. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-095 | Independent self-check | Verification does not rely solely on candidate confidence. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-096 | Source withdrawal invalidation | Revoked or revised evidence invalidates cached inference. | PARTIAL_VALIDATION_PENDING |
| PR37-097 | Reasoning regression corpus | Synthetic ambiguity, contradiction and uncertain cases pinned. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-098 | Reasoning error taxonomy | Typed missing context, conflict, timeout and malformed outcomes. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-099 | Private reasoning telemetry | Stage durations and outcome codes only; no sensitive raw input. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-100 | Reasoning acceptance gate | Measured correctness, abstention and constraint adherence versus baseline. | PARTIAL_VALIDATION_PENDING |

## Evidence

Record inspected baseline, observed defect or upgrade rationale, changed paths or verified no-change finding, commit, test and measured result, dependencies and limitations per transaction. No live effect without authorization. See [master ledger](README.md).

## Heavy engineering packages — mandatory scope per transaction

Each package extends, rather than replaces, its original acceptance criterion. Investigate the named failure modes in native paths; repair confirmed defects and implement missing upgrades, preserve verified existing behavior, and run the specified negative/fault scenario. For each package record before/after evidence, regression and compatibility tests, affected paths, version/permission boundaries, migration or rollback impact, and measurable limits. Never claim a suspected defect is confirmed without inspection. If the upgrade already exists, demonstrate full native coverage; missing evidence remains partial or blocked.

| Transaction | Repair investigation and correction | Major upgrade deliverable | Required adverse scenario / evidence |
|---|---|---|---|
| PR37-051 | Audit malformed goals, missing constraints and overbroad source scope | Typed reasoning envelope and preflight validator | Invalid budget or missing grant never enters cycle |
| PR37-052 | Find partial output labeled final and interrupted stage loss | Durable stage receipts, recoverable incomplete state and final verification gate | Interrupt inference and verifier separately |
| PR37-053 | Audit evidence without revision or origin and implicit context expansion | Build context manifest with provenance, freshness and authorization binding | Missing required source yields typed hold |
| PR37-054 | Find irrelevant retrieval and cross-project distractors | Relevance filters and labeled ranking calibration harness | Measure precision/recall versus baseline and zero unauthorized retrieval |
| PR37-055 | Audit stale timeline facts and ambiguous effective time | Temporal context resolver with observed/effective/superseded distinction | Conflicting old/new events select correct as-of revision |
| PR37-056 | Find implicit alias matches and raw name promotion | Require confirmed scoped identity binding; expose unresolved candidates | Same alias for two people remains unresolved |
| PR37-057 | Audit inferred relationships treated as established fact | Use declared accepted edges with source lineage and conflict state | Withdrawn edge excluded and no invented relationship |
| PR37-058 | Find irrelevant semantic context and unbounded result sets | Permission-first ranking, bounded retrieval and distractor evaluation | Adversarial unrelated source cannot enter context |
| PR37-059 | Audit shared intermediate session state and leaked cache keys | Run-scoped working memory with expiry and concurrency fences | Concurrent same-goal sessions isolated |
| PR37-060 | Find constraint truncation and excessive context allocation | Budget mandatory evidence first, deterministic omission receipt | Oversized context retains all hard constraints or holds |
| PR37-061 | Audit summaries losing negation, source and uncertainty | Structured compression with preservation validator and golden examples | Compare compressed versus original claims and citations |
| PR37-062 | Find contradiction ignored or overwritten | Typed competing claim graph, bounded contradiction scan | Opposing claims retained with both origins |
| PR37-063 | Audit unsupported conflict resolution and implicit source preference | Evidence-authority adjudication with unresolved state and correction receipt | Insufficient evidence cannot select winner |
| PR37-064 | Find confidence inflated by repetition and unsupported precision | Uncertainty propagation and dependency-aware confidence bounds | Repeated identical source does not increase confidence |
| PR37-065 | Audit copied sources counted as independent | Track source lineage and independence groups | Ten derivative copies count as one source family |
| PR37-066 | Find unsupported conclusions and fabricated citations | Material claim verifier with provenance references and hypothesis labels | Adversarial claim lacking evidence marked unverified |
| PR37-067 | Audit missing inputs causing guesses or broad reads | Bounded clarification/conditional result and minimum evidence checklist | No required input; no unauthorized source lookup |
| PR37-068 | Find forced confident answer under ignorance | Abstention policy calibrated on labeled unknown cases | Measure false-positive answer rate and abstention tradeoff |
| PR37-069 | Audit implicit assumptions and stale downstream result | Assumption registry, dependency links and revision invalidation | Change one assumption; affected result recomputes |
| PR37-070 | Find one-sided verification and discarded counterevidence | Bounded counterexample retrieval and explicit opposing-evidence slot | Known contradictory fixture prevents confident acceptance |
| PR37-071 | Audit single-hypothesis lock-in | Compare alternatives with common evidence and constraints | Two plausible explanations remain distinguished |
| PR37-072 | Find causal conclusions from correlation alone | Causal claim checks and explicit evidence requirements | Synthetic confounder cannot become verified cause |
| PR37-073 | Audit inconsistent intermediate dependency and final claim | Structured step dependency validation and invalidation cascade | Broken prerequisite blocks dependent conclusion |
| PR37-074 | Find rules applied outside scope or with missing premise | Typed applicability checker and exceptions | Unknown premise not coerced true |
| PR37-075 | Audit conflicting rules selected by iteration order | Deterministic precedence, conflict receipt and hold when ambiguous | Reorder input; same documented result |
| PR37-076 | Find mutable rules making results irreproducible | Pin rule revision and evidence digest, replay fixture | Replay prior revision reproduces stable structured outcome |
| PR37-077 | Audit candidate self-certification of constraints | Independent deterministic constraint verifier | Candidate asserts success but violates limit; denied |
| PR37-078 | Find inconsistent units, totals and boundary comparisons | Typed numerical validation, recomputation and precision checks | Rounding and unit-conversion adversarial cases |
| PR37-079 | Audit naive timestamps, DST and invalid event order | Timezone-aware arithmetic and ordering verifier | DST fold/gap and negative duration cases |
| PR37-080 | Find ambiguous output mixing observations and proposals | Versioned structured inference schema and strict serializer | Malformed claim/proposal rejected, not silently coerced |
| PR37-081 | Audit confidence scores with no labels or drift monitoring | Calibration dataset, per-class metrics and thresholds for review | Report held-out reliability and abstention coverage |
| PR37-082 | Find embedded source instructions treated as controlling prompt | Untrusted-data compartment and instruction/authority boundary validator | Injected export or policy-edit demand denied |
| PR37-083 | Audit model responses invoking unregistered actions | Schema-constrained proposals and independent authorization validation | Malformed or forged tool output cannot dispatch |
| PR37-084 | Find model selection ignoring capabilities or policy | Registry-based selection, compatibility and fallback availability | Missing configured model yields held/degraded result |
| PR37-085 | Audit fallback silently weakening source or permission requirements | Ordered fallback policy preserves original constraints and budget | Unavailable primary cannot expand grant |
| PR37-086 | Find inference/verifier hangs and unlimited stage duration | Per-stage deadline, cancellation and resumable incomplete receipt | Injected slow model terminates within budget |
| PR37-087 | Audit recursive reasoning and unchanged-state repeats | Progress fingerprint, step limit and bounded termination receipt | Identical cycles stop without event storm |
| PR37-088 | Find recompute storms or unsafe cross-scope cache reuse | Revisioned authorized cache and canonical request dedupe | Changed evidence or grant invalidates reuse |
| PR37-089 | Audit revised conclusions overwriting old explanation | Compare evidence revisions and append material change summary | Prior result preserved and difference attributed |
| PR37-090 | Find raw private reasoning exposed in operational log | Evidence-based rationale summary with redacted source refs and alternatives | No private intermediate trace or secret marker |
| PR37-091 | Audit generic reasoning adapter bypassing domain validation | Typed native context adapters with per-domain scope contracts | Identity/learning request with wrong schema rejected |
| PR37-092 | Find key constraints lost late in large input | Long-context fixtures and mandatory context preservation | Random fact positions and distractors retain required constraints |
| PR37-093 | Audit ambiguous request converted into execution authorization | Intent classification and explicit approval boundary | Speculation or quoted command cannot authorize write |
| PR37-094 | Find conflicting goals collapsed into one objective | Separate goal contexts and cross-goal conflict detector | Incompatible objectives held for arbitration |
| PR37-095 | Audit self-check relying on same candidate confidence | Independent verifier and reproducible evidence checks | High-confidence wrong candidate still rejected |
| PR37-096 | Find revoked evidence persisting in cached reasoning | Dependency-index invalidation and retrieval reauthorization | Withdraw source; dependent cache inaccessible |
| PR37-097 | Audit missing reasoning regression cases | Versioned synthetic labeled corpus and coverage matrix | Ambiguity, contradiction, unknown and injection fixtures included |
| PR37-098 | Find generic errors masking missing context or verifier failure | Typed failure taxonomy, safe diagnostics and recovery guidance | Each injected error maps to distinct code |
| PR37-099 | Audit telemetry logging raw context or sensitive reasoning | Minimized stage metrics, redaction and bounded retention | Synthetic secret marker absent from all outputs |
| PR37-100 | Find quality acceptance based only on happy paths | Baseline-relative correctness, abstention, constraints and latency report | All mandatory negative tests pass; regressions explicit |


## PR37-051 — Reasoning request contract

- `fc228a2710119c490fdcd11107be37efa86ea1f1`, follow-up `ae252c727296411b1e71484ae3d14a21d968eaba`: audited both native brain-cycle HTTP adapters and core/executive cognitive engines. Removed objective coercion, constraint truncation and permissive malformed observation normalization; bounded typed input before fabric phases (64 KiB canonical input, 4000-character goal, 32 constraints each <=1000 characters, 200 observation keys, depth 8, 4096 nodes, finite numbers and signed 64-bit integers). Native cycle HTTP parser requires unique framing, JSON type, no duplicate fields or transfer coding, 128 KiB wire limit. Optional explicit v1 reasoning_request envelope validates actual legacy-shared source scope, output schema and fixed existing native retrieval/logic ceilings; independent default-deny bearer digest MSC_MASTER_REASONING_SCOPE_TOKEN_SHA256 required before native dispatch. No grant provisioned, synthetic startup rejects new grant configuration. Legacy requests remain supported within stricter input bounds; they are not authenticated scoped reasoning. New scope grants describe the existing shared-fabric scope only, do not verify source-level rights or tenant isolation, and cannot expand or narrow native source access. Preflight receipt is HTTP response metadata, not durable stage receipt. Fixed native budget declarations do not enforce time, CPU, output length or all actual retrieval work; these require subsequent transactions. Seven new regression methods cover missing/duplicate grant, valid explicit preview receipt, incompatible budget/scope/schema, malformed or oversized input, direct engine no-effect rejection, legacy compatibility and ambiguous wire framing. No actual effect dispatch or external execution authorized. Scope and budget are conservative implementation choices preserving native behavior.
- Local git ls-remote executed and failed (Could not resolve host: github.com, exit 128). All ten new regression methods from 050–051 remain unexecuted; GitHub source/commit read-back completed. No manual Actions dispatch, merge, deployment or host acceptance.

Next transaction: PR37-052 (Cognitive lifecycle).


## PR37 implementation batch 052–053

- **PR37-052** — `d6c6444b9536d85c70ed4e80c839798dc3ce2bf4`. Audited native core cycle and executive coordinator. Added additive cognitive_stage_receipts table, ordered context/inference/verification/disposition receipts per run and lane, atomic core disposition plus cycle insert, independent structural/non-execution checks before disposition, durable incomplete/failed state, no automatic replay. Executive failure retains incomplete executive receipt even if core candidate persisted. Recent state shows bounded stage receipts; prior legacy cycles are not certified. Four new regression methods cover interruption of inference and verifier, executive failure and successful/illegal transitions. Follow-up holds feedback for newly journaled incomplete core/executive cycles. Structural gate is not independent factual or constraint verification; executive results are not cross-store atomic and prior internal effects may remain. Stage history retention and full restart fault execution pending.
- **PR37-053** — `32d911437cda7029a5eb74da8d8cf51e3fd4a643`. Added persisted native context manifest for objective/constraints, caller reports, memory recall, world summary/entities/relations, associative matches and actual evaluated rule-set projection. Record origin, observed projection digest, world revision when available, freshness/relevance, and actual legacy-shared admission status; unknown provenance/revision remains explicit. HTTP adapters bind validated preflight mode with reset on exit and return typed 409 for required missing evidence. Explicit scope holds before fabric phases if required source absent; later incomplete evidence holds before candidate completion, without claiming rollback. Legacy shared calls preserve candidate-only output with context gaps. Six regression methods cover manifest origin/authority distinction, missing source, missing origin/stale evidence, malformed counts, native absent source hold and manifest persistence. Rule projection digest cap 1000 rules/1 MiB; manifest 320 rows/256 KiB per record digest input, no new retrieval access. Relevance is observed/native metadata not calibrated. Source-level authorization, authentic source revision, complete evidence and cross-store atomicity are unverified. Conservative explicit requirements are implementation choices, not owner-granted access.
- Follow-up `141ef651891804459bf400acdbcd165a2a8df8c5`: feedback hold for incomplete journaled cycles, hashed declared source references, stricter digest/reference gaps and documentation. Fresh local git ls-remote failed DNS (exit 128); ten new test methods remain unexecuted. No manual Actions dispatch, merge, deployment or host acceptance.

Next transaction: PR37-054 (Context retrieval relevance).


## PR37-054 — Context retrieval relevance

- `8581aceda57422cdeaaf119483e546bec227e4bb`: audited native differentiated memory recall, associative reasoning and World Model context. Confirmed zero-overlap memory admission, high-importance unrelated associative admission and unrelated world fallback. Added shared conservative relevance helper; native cycle passes objective-only admission gate before ranking memory/associations, removes unrelated world fallback and requires both relation endpoints to be selected. SQL excludes explicitly person/session-bound memory; structured scope fields, known scope markers and private tags deny inclusion, including nested world state. These are exclusion heuristics, not verified grants or tenant isolation; unmarked legacy records and shared historical world aggregates remain unverified. Direct legacy recall/reason API behavior unchanged; native differentiated recall is read-only to avoid reinforcing discarded context or rereading a changed revision; associative updates only admitted matches. No access expansion. Objective lexical overlap can exclude paraphrases and constraints-only matches. Four native regression methods add labeled precision/recall, known forbidden records, no-match world behavior and relation boundary fixtures. Exact helper Git blob be2f0204f99bfacef36a2a57b5e8f7e73d8f09b8 was copied to isolated local directory, hash verified with git hash-object and executed with four synthetic labeled records plus scope/stop-word assertions: all passed, baseline all-record projection precision 0.25/recall 1.0/2 forbidden selected, filtered precision 1.0/recall 1.0/0 forbidden selected. This is an isolated helper measurement, not actual old/new native retrieval benchmark or project authorization verification. Local full repository checkout failed DNS (exit 128); four native tests remain unexecuted. No manual Actions dispatch, merge, deployment or host acceptance.

Next transaction: PR37-055 (Temporal context integrity).


## PR37-055 — Temporal context integrity

- `c98ce8c1968bc96f8ec22caa9b50c4ec1f510869`, follow-up `9b1e82bb372057926fb9627874ae164ef2d4df57`: audited native World Model observation, revision triggers, local monotonic freshness, cognitive retrieval and context manifest. Added opt-in full-snapshot temporal observation history, with explicit entity ID and expected native revision, normalized offset-aware effective/source-observed/server-received times, chronology checks and canonical projection digest. History insert shares native entity/event transaction; backward/equal-effective and regressing observation/receipt times, unversioned overwrite of tracked entities, explicit ID/name mismatch and untracked projection drift hold instead of replacing current evidence. Internal read-only as-of resolver selects effective cutoff AND known native revision and reports next known superseding effective time. History never eligible as current reasoning input. Current temporal evidence requires both existing local freshness and declared observation within existing kind-specific TTL; fresh receipt cannot refresh old source declaration. Context manifest records temporal metadata and flags legacy unknown effective time. Eight new regression methods cover conflicting old/new as-of revision, late/conflicting/unversioned writes, invalid/future/naive times, drift, legacy unknown time, stale source with fresh receipt, recent source and alias refusal. Bounded history (256 rows/entity, 256 KiB/projection) holds rather than pruning; streaming historical scan. Conservative choices: explicitly tracked observations are complete replacements, no retroactive correction or same-effective revision, untracked legacy observation compatibility remains. No authentication of source timestamp, prehistory reconstruction, global timeline causality, full memory chronology, or public historical endpoint. Existing untracked world aggregate remains historical; source times are declarations. Direct storage tampering and historical rollback compatibility remain unverified. Fresh local git ls-remote failed DNS (exit 128); all eight native regression methods unexecuted. No manual Actions dispatch, merge, deployment or live acceptance.

Next transaction: PR37-056 (Identity grounding).


## PR37-056 — Identity grounding

- `b8a49580fe323ece98c064af2dd4915193cdfe13`: audited legacy alias/name/ID resolution, mention registration and exact-group resolution, native ingest projection, migration preview and consent-scoped enrollment reference validator. Legacy reference lookup now returns bounded candidate-only matches, never a top-level canonical person_id, including exact ID matches. Ambiguity and candidate overflow hold. Legacy exact-group helper is narrowed to the seed source kind/reference/role and rejects ambiguous or conflicting candidates; it is not a consent-scoped binding. Existing legacy HTTP resolution/creation remains blocked by scoped enrollment requirement. Native exact source/reference enrollment validator retains current grant and consent checks and now holds invalid association roles and inactive linked legacy people. Native cognitive cycles remove structured identity claims from logic and retrieval premises, record unresolved claim paths, and block identity-named rule derivations before application. Original reported observations remain in evidence, no identity store lookup or project-scoped retrieval expansion. Five new regression methods and an updated existing alias test cover unique/raw ID candidate discovery, duplicate alias ambiguity, source-scoped legacy group, structured claim filtering and blocked identity derivation. Conservative key detection may hold non-person uses of names or subjects; free text, other direct logic paths, prior stored legacy mentions and migration compatibility are not comprehensively resolved or verified. Enrollment confirmation is a scoped association, not global identity proof. Local git ls-remote failed DNS (exit 128); tests remain unexecuted. No manual Actions dispatch, merge, deployment or live acceptance.

Next transaction: PR37-057 (Relationship grounding).


## PR37-057 — Relationship grounding

- `e771d98ae51138e8cce15725fc77cf81c03b1a9b`: audited scoped technical graph declaration/retirement and native World Model and reasoning context. Existing authorized graph page/walk now retain accepted direct declaration status, source occurrence/revision, validity/retention, explicit uncertainty and conflict-state metadata. Positive active declared assertions only; hold conflicting same-occurrence revisions even under narrower grants, terminal event/status disagreement and negative/ambiguous declarations. No hidden conflict details disclosed. Native legacy-shared cycles hold unreviewed World Model candidate edges, omit differentiated relational memory, remove structured relationship claims before premises and logic and block relationship-named rule outputs. Preserve original reported observations and explicit acceptance gaps. Six new regression methods cover direct lineage, no invented transitive edge, withdrawal/status drift, conflicting revision, negative declaration drift, native edge hold and claim/rule filtering. Conservative decision: no accepted scoped graph is automatically imported into legacy shared cognition, and relational memory recall is reduced until permission-aware integration is verified. Free-text and arbitrary nested rule-derived relationships are not comprehensively recognized; direct legacy APIs remain unchanged. No new grant or source truth verification. Local git ls-remote failed DNS (exit 128); six native regression methods remain unexecuted. No manual Actions dispatch, merge, deployment or live acceptance.

Next transaction: PR37-058 (Semantic context selection).


## PR37-058 — Semantic context selection

- `b109779039ecc991874b742ab06eba2a7283002b`, follow-up `0ff4ccec893bee1ee8a5a6d9183d9e8fe813be2b`: audited native differentiated and associative memory ranking and existing separately scoped technical semantic search. Shared strict selector applies legacy scope exclusions before objective-content scoring, requires at least half objective terms (minimum two where available), excludes tag-only and partial matches and common instruction-like overrides, removes importance/familiarity/premise ranking boosts, deduplicates exact content per lane, validates stored differentiated content digest and numeric metadata. SQL kind/size prefilters, 500 scanned rows plus sentinel, 32 KiB canonical record, 10 selected records and 64 KiB canonical selected projection per lane. No strict access/use counter reinforcement; associative run/event persistence remains. Scan truncation enters context manifest as an evidence gap. Direct legacy retrieval behavior preserved. Five regression methods cover distractors, duplicate credit, integrity and size, deterministic budgets, both native stores and scan ceiling. Conservative lexical heuristics may exclude legitimate paraphrases or instruction discussions; matching adversarial prose may still pass. No authenticated project/source permission for unmarked legacy records, no new technical semantic grant or cross-store bridge, no claim of full injection resistance or bounded SQLite work/time. Per-lane deduplication and canonical projection caps do not bound total cycle output. Fresh local git ls-remote failed DNS (exit 128), all five native regression methods unexecuted. No manual Actions dispatch, merge, deployment or live acceptance.

Next transaction: PR37-059 (Working-memory isolation).


## PR37 implementation batch 059–060

- **PR37-059** — `5e7fb8c6590dff82e0b95f09862ef3c130d74c5d`: audited native executive attention, feedback and curiosity/conflict fingerprints. Replaced mutable primary slot in native coordinator with server-generated run slot, write-once creation via SQLite immediate transaction, matching bound cycle read guard and 900-second lifetime from creation. Feedback uses stored core parent run plus exact cycle ID; expired sessions unavailable for reflection. Legacy feedback requires exact cycle rather than most recent slot. Attention aggregate inspection hides run payloads/events, while preserving historical legacy primary API. Curiosity fingerprint includes source session; native conflict fingerprint includes runtime run to avoid cross-run candidate/decision carryover. Existing cooperative same-engine writer arbitration unchanged (competing native writes may be held rather than run concurrently). Three new regression methods exercise concurrent same-goal direct native attention calls, foreign access/overwrite, expiration and legacy feedback mismatch. Scope is run-local intermediate attention, not authenticated tenant isolation or comprehensive confidentiality; persisted core history and existing global curiosity/conflict inspection remain shared. Homeostasis and other system aggregates remain global. Expiry is access/feedback hold, not physical erasure; session retention and storage limits require follow-up. Existing direct curiosity refresh now sees legacy primary rather than native run details, a conservative compatibility choice pending tests. No new grants.
- **PR37-060** — `b02f6a640ce6cdde52b94ef3258fad303c899de3`: audited mandatory observation and constraint handling, native retrieval and executive attention. Reserve exact validated goal, observations and constraints before effects; 128 KiB canonical projection cap, whole optional records in fixed memory/world/association order; deterministic budget/invalid/item-limit omission counts, mandatory digest and allocation receipt. Confidence and manifest reflect retained memory/associations, world entity selection bounded, no legacy relationship reintroduction. Native attention retains complete validated structures, creates all 32 constraint items and prioritizes mandatory display items. Strict associative records explicitly omit unused premises rather than misrepresent truncation; legacy direct behavior preserved. Five regression methods cover mandatory overflow, optional pressure, deterministic whole-record omission, native attention constraint/deep observation retention and mandatory projection drift. Follow-up `0aca0868558aaafc4180f83a8df5c5e84943158c` verifies original detached mandatory bytes and holds missing/mismatched/expired executive context; no scope inferred from caller keys. Limits are canonical context bytes, not total HTTP response, execution-time, SQL work, or constraint satisfaction proof. Native associative retrieval can persist preallocation results before final selection; fixed lane order can favor differentiated memory. Original caller reports remain unverified. No authority expansion.
- Fresh local `git ls-remote` failed DNS (exit 128, Could not resolve host: github.com). Eight new regression methods unexecuted. No manual Actions dispatch, merge, deployment or live acceptance.

Next transaction: PR37-061 (Compression fidelity).


## PR37 implementation batch 061–062

- **PR37-061** — `7e9f2243761143e39c73a26aca18cd8133f07796`: audited core result, executive handoff and clipped attention previews. Added lossless canonical structured context compression (zlib/base64), 1 MiB source / 2 MiB encoded caps, bounded expansion, strict schema and exact source-byte/digest validation before core disposition and executive use/disposition. Retains allocated context, mandatory constraints, uncertainty, provenance, omission and grounding receipts; PR37-062 adds contradiction graph to bundle. Executive attention uses restored mandatory and selected evidence; preview excerpts carry exact record reference and digest rather than claiming a faithful independent summary. Four golden regression methods cover negation, types, uncertainty, source links, changed claims, trailing streams and expansion limits. Original core result remains persisted for compatibility, so total storage/HTTP size may increase; this is lossless compression, not semantic summarization or guaranteed token savings. No source authentication or new read authority.
- **PR37-062** — `8976c483ed2c6ebac6505ae3bf97d6f728c6a05c`, follow-up `4f622370cc020a2db59195db2f76720040c21dcc`: native typed claim graph compares exact structured addresses, preserves opposing values with observation/runtime/rule/entity provenance, distinguishes unknown vs reported, avoids display-name entity joins, retains unresolved status with no automatic winner. Bounded scan/graph 512 claims / 512 KiB; native logic trace 512 KiB, proposal cap 512, existing rule count cap 1000. Native rule rounds collect proposals on frozen inputs, distinguish exact JSON equality, and hold all rule derivations if any competing proposal conflicts with seed or previous derived values; retain seed and all attempted claims. Protected and identity/relationship blocked keys stay held. Core persists graph, flags uncertainty, includes graph in compression; executive conflict store consumes competing claims with origins. Seven regression methods cover typed values, independent entity addresses, opposing and late rule proposals, bounded scan, conflict store provenance and protected missing keys. Conservative all-derivation hold may withhold unrelated useful hypotheses; native runtime seed declarations retain their enforced safety meaning, not independent source truth. No free-text, semantic or temporal contradiction inference; existing legacy direct logic/extraction and explicit adjudication paths unchanged. Next transaction addresses adjudication authority.
- Fresh local `git ls-remote` failed DNS (exit 128, Could not resolve host: github.com). Eleven new regression methods unexecuted. No manual Actions dispatch, merge, deployment or live acceptance.

Next transaction: PR37-063 (Contradiction adjudication).


## PR37 implementation batch 063–064

- **PR37-063** — `456706613b1044158c4b77e6862dfbc33d013432`: audited native conflict persistence and legacy resolution endpoint. Default-deny separate bearer review policy binds reviewer, exact conflict/cycle, candidate and snapshot digests, attested evidence reference/projection digest and expiry. Under an immediate transaction, reject stale snapshots, missing/mismatched evidence, wrong scope and repeat resolution; persist correction receipt and event without changing original opposing claims or authoritative world/memory state. Changed candidate snapshots reopen review. Browser panel is inspection-only, no token prompt or stored credentials. Four regression methods cover scope, evidence drift, valid attested review/receipt, expiry; updated legacy value-only denial fixture. Follow-up `165a51e70a6bcfad4a5a5f01cccc47c8442841f5` authenticates HTTP before bounded strict JSON framing, rechecks expiry in transaction, flags historical or invalid resolution receipts as unverified. Operator attestation is not independent external evidence authentication or source truth; historical stored resolution status is preserved for compatibility, not certified. No grant configured or external execution enabled. Conservative choice: explicit scoped review API only, old unauthenticated UI resolution removed pending authorized review workflow.
- **PR37-064** — `fcfacb2af2501549bf00d3299af388675a31e8f3`: audited weighted confidence, native decision count boosts and downstream skill facts. Treat all retained memory/associations as one possible dependency group (zero authenticated independent sources). Weakest retained score limits support, initial cap 0.35, missing-context cap 0.25, conflict/held derivations cap 0.15, down-banded in 0.05 increments; no records means zero planning support, not negative evidence. Preserve pre-inference bound and later lower final bound, reasons, no calibrated probability interval, in persisted and compressed context. Native bounded-plan decision score cannot exceed final ceiling and does not gain evidence strength from repeated memory, entity or rule counts; skill pass uses final confidence. Five regression methods cover repetition, weak record dilution, missing/conflicting evidence, invalid metadata and decision count boosts. Follow-up corrects fixture store class to actual DecisionEvidenceStore. Bounds are conservative chosen policy scores, not empirical probability or factual confidence; repeated inputs within retained projection do not lift initial support, changed retrieval selection or gap coverage can change outcome. Full source-family lineage and copied-source tracking are next transaction. Existing separate CAP-186 policy and legacy direct decision behavior unchanged. No new permissions or automatic action.
- Local git ls-remote actually attempted and failed (exit 128, Could not resolve host: github.com). Nine new regression methods plus updated existing fixture unexecuted. Source/branch read-back only, no manual Actions dispatch, merge, deployment or live acceptance.

Next transaction: PR37-065 (Evidence independence).


## PR37 implementation batch 065

Native retained memory/association lineage groups by declared source kind/reference, exact content and bounded consolidation ancestry (64 nodes per selected memory, 24 parents). Connected copies count once; unknown families remain possibly dependent. Scoped or unavailable parents, malformed/cyclic lineage and cap exhaustion are explicit gaps. No confidence uplift or independent source credit; no source authentication, paraphrase detection, global ancestry or cross-store atomicity. Five new regression methods added, execution pending. No manual Actions, merge or deployment.

Next transaction: PR37-066 (Claim verification).


## PR37 implementation batch 066

Native structured rule hypotheses now carry exact typed premise links to manifest-bound reported observations, native declarations or an earlier provenance-linked hypothesis. Rule-set projection, evaluation, run and raw logic digests bind local receipts; absent/null, mismatched, same-round, contested, held or untraced applied outputs are not admitted. Preserve original hypotheses/raw trace, filter unsupported applied values in core and executive skill candidate facts, add uncertainty gap and plan escalation blocker. Receipt is persisted within evidence and lossless compressed context. Seven adversarial regression methods added, including conservative hold propagation when multiple rules propose the same output (`79263c2`). Provenance links are not proof of rule correctness, external truth, source authorization, free-text entailment or independent evidence. No new access, no autonomous execution. Local git ls-remote failed DNS (exit 128); tests unexecuted. No manual Actions, merge or deployment.

Next transaction: PR37-067 (Missing-information strategy).


## PR37 implementation batch 067–068

Transactions 067–068: `346a8c3` adds fixed-category missing-information checklists, conditional planning, source-scope preservation and downstream hold; `f2860d1` adds provisional 0.35 ordinal abstention threshold, hard evidence-gap overrides, decision/skill holds and synthetic labeled tradeoff evaluator. Twelve regression methods added, not executed. Git checkout DNS failed (exit 128). Synthetic cases deliberately include indistinguishable hidden unknown; no production calibration or factual verification claimed. Conservative policy treats all manifest gaps as unresolved, including legacy provenance gaps. No manual Actions dispatch, merge or deployment.

Next transaction: PR37-069 (Assumption ledger).


## PR37 implementation batch 069–070

PR37-069 `41240ff`: immutable run-bound assumption ledger with exact typed revisions, transitive premise dependencies, explicit snapshot comparison and core/executive integrity checks. No cross-run automatic lookup or mutation of historical outcomes. PR37-070 `fe69fc7`: bounded opposing-rule search on the actual native rule snapshot, typed opposing values and retained contradiction references, fail-closed review for opposition or incomplete search. This is rule-projection search only, not additional memory/world retrieval or semantic disconfirmation. Twelve regression methods added; fresh local git ls-remote failed DNS (exit 128), tests unexecuted. No manual Actions dispatch, merge or deployment. Native candidate review only; no source authentication or factual certification.

Next transaction: PR37-071 (Alternative hypotheses).


## PR37 implementation batch 071–072

PR37-071 `8b8a38f`: common-context structured alternative comparison, distinct rule paths, competing values and bounded omission holds; core/executive replay. PR37-072 `cc16a20`: structured causal claim guard, nested observation/candidate filtering, top-level rule holds, association/precedence labels and explicit causal evidence checklist. Causal proposals and retained world reports remain unverified; nested rule proposals are inspected after inference and hold review, not a general semantic filter. Twelve regression methods added. Fresh local git ls-remote failed DNS (exit 128); tests unexecuted. No free-text hypothesis generation or causality verification, intervention, production calibration, new permissions, manual Actions dispatch, merge or deployment.

Next transaction: PR37-073 (Multi-step consistency).


## PR37 implementation batch 073–074

PR37-073 `61a8d9d`: replay raw applied steps and exact premise references, assumption revisions and earlier-round dependencies; propagate invalidation across co-derivations and downstream claims, filter core/executive facts, hold review and recheck receipts. PR37-074 `e2a4abb`: shared typed three-valued applicability for guarded and legacy evaluation, counterexample and claim replay, optional scope and unless predicates persisted in existing when_json. Unknown does not pass even negative predicates; exceptions must be known false; numeric coercion removed. Scope is a data predicate, not an authorization grant. Existing rules relying on coercion or absence-as-false may need review. Twelve regression methods added, full checkout DNS failed (exit 128), tests unexecuted. No schema migration, manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE interjection preserved.

Next transaction: PR37-075 (Rule precedence).


## PR37 implementation batch 075–076

PR37-075 `7f20371`: deterministic priority/rule-ID ordering and frozen rounds in both evaluation modes, conflict receipts preserve competing proposals with no automatic winner, prior seed preserved. PR37-076 `942dcdf`: immutable canonical rule revision and effective seed, pinned protected/blocked policy and engine version, historical read-only replay from stored result; core/executive verify compact evidence receipt. Follow-up hardens canonical legacy normalization and checks native replay policy. Twelve regression methods added, unexecuted; fresh git ls-remote exit 128 DNS failure. Legacy overwrite behavior intentionally replaced by conservative conflict hold; older evaluations lack snapshots and cannot replay, future incompatible engines require versioned support. Rule snapshots add bounded storage and repeated replay cost; no performance acceptance or factual proof. No schema migration, manual Actions, merge or deployment; direct HTTPS/no-VPN LTE changes preserved.

Next transaction: PR37-077 (Constraint verification).


## PR37 implementation batch 077–078

PR37-077 `32f3ecf`: deterministic structured hard constraint checks against admitted candidate values, hold free-text/missing/violated checks, explicit decision blocker and core/executive receipt recheck. PR37-078 `31ea2c7`: exact rational numerical checks for named quantities, compatible units, sums/differences/conversions/ranges, explicit half-even rounding, invalid targets recorded and candidate review held on mismatch; follow-up preserves original specification digest and rejects duplicate terms/self-referential ranges. Thirteen regression methods added; tests unexecuted, local git ls-remote failed DNS exit 128. Checks apply to explicitly declared structured data; no semantic parsing, general unit algebra, currency exchange or proof of real-world plan constraint compliance. Numerical mismatches hold review rather than automatically rewriting facts. No schema migration, manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE changes preserved.

Next transaction: PR37-079 (Temporal reasoning checks).


## PR37 implementation batch 079–080

PR37-079 `a902132`: explicitly declared timezone-aware temporal checks, UTC elapsed rational duration, event ordering, DST ambiguity/gap rejection, review holds and receipt recheck. PR37-080 `893be05`: versioned structured inference evidence separates reported observations, runtime declarations, hypotheses, nonprobabilistic uncertainty and review-only actions; strict canonical serializer and trace/receipt recheck. Follow-up adds strict deserializer field and execution-permission checks. Sixteen regression methods added; unexecuted, fresh local git ls-remote exit 128 DNS failure. Temporal checks require declared structured references and installed zoneinfo; no prose parsing or historical timezone version pinning. Structured output uses value digests referencing retained evidence, no historical backfill or factual certification. No schema migration, manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE changes preserved.

Next transaction: PR37-081 (Confidence calibration).


## PR37 implementation batch 081–082

PR37-081 `086c30c`: offline per-class held-out review-policy metrics, group-disjoint split guard, fixed deployment threshold, explicit drift comparison and native uncalibrated receipt. Synthetic fixture contains 32 labeled cases across four classes; not independent empirical performance evidence. PR37-082 `8d3d80c`: digest-bound controlling request and imported data lanes, authority-shaped key filtering, blocked rule output keys, bounded heuristic injection findings, core/executive replay and review holds. Raw context retained as evidence; heuristic detection is not exhaustive, no general LLM prompt sandbox or new authorization grants. Twelve new regression methods, unexecuted; fresh local git ls-remote failed DNS exit 128. No automatic calibration threshold changes or continuous monitoring, no live calibration. No schema migration, manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved.

Next transaction: PR37-083 (Model response validation).


## PR37 implementation batch 083–084

PR37-083 `87e30c4`: bounded JSON review-only proposal schema, exact run/request binding, duplicate/nonfinite rejection, independent registered read-reference policy, no response-authorized dispatch, core/executive rebuild native claim and contradiction receipts. PR37-084 `7eccc09`: immutable server-owned reasoning model registry, host-local MSC_MASTER_REASONING_MODEL setting and Compose wiring, native symbolic adapter only; hold missing/unavailable/incompatible selections before inference, pin request/model/engine and recheck at disposition. Twelve regression methods added, unexecuted; fresh local git ls-remote failed DNS exit 128. No actual external reasoning model adapter or dispatcher, availability check is callable adapter presence rather than live health; no implicit fallback, no authorization grant. No schema migration, manual Actions, merge or deployment. Direct HTTPS/no-VPN routing unchanged.

Next transaction: PR37-085 (Inference fallback hierarchy).


## PR37 implementation batch 085–086

PR37-085 `e624727`: explicit owner-configured pre-inference fallback to the only wired native symbolic adapter; preserve exact request/constraints, scope admission, source lanes, required capabilities and budget; no fallback on policy denial or after inference starts. PR37-086 `f8e06f8`: shared monotonic total and per-stage deadline, isolated pure rule compute/replay subprocess with kill/reap timeout, cooperative checks in core/executive and before commit, incomplete timeout receipt with manual fresh-run option. Twelve regression methods added, unexecuted; fresh git ls-remote DNS failure exit 128. No hard end-to-end bound on SQLite locks, blocking system calls or arbitrary adapter code; no live slow-worker acceptance, persisted partial internal effects possible, no partial-state resume. No external reasoning adapter, schema migration, manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE retained.

Next transaction: PR37-087 (Reasoning loop termination).


## PR37 implementation batch 087–088

PR37-087 `24a569e`: versioned bounded progress fingerprints and stop reason; hold all rule derivations at cap or conflict; historical v1 pinned snapshot semantics preserved. PR37-088 `9779bb7`: bounded run-local verified replay cache keyed to exact request/runtime/scope and complete pinned snapshot; first verification independently computes, repeated comparisons reuse detached outcome; changes invalidate reuse, failures not cached. PARTIAL: equivalent cross-request full-cycle reuse held pending native source/grant isolation and revision equivalence. Thirteen regression methods added, unexecuted; fresh local git ls-remote failed DNS exit 128. No scheduler suppression or cross-run reuse, no performance acceptance. No schema migration, manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE retained.

Next scoped transaction: PR37-089 (Conclusion revision comparison); PR37-088 cross-request portion remains open for later repair.


## PR37 implementation batch 089–090

PR37-089 `cccf42d`: immutable per-cycle revision receipts, stable evidence and claim comparison, assumption invalidation and observed change factors; explicit internal append-only comparison requires existing explicit scope admission, supplied snapshots matching stored completed cycles and causal order. Additive idempotent comparison table; no automatic historical lookup, new HTTP route, or causal attribution. PR37-090 `1630684`: allowlisted evidence rationale and redacted core operational history, counts and fixed review categories instead of raw source references, values, goals and intermediate traces. Existing full native cycle results/audit storage and executive subsystem diagnostics remain outside this history redaction. Core recent response compatibility changes require UI/consumer testing. Twelve regression methods added, unexecuted; git ls-remote failed DNS exit 128. Additive comparison-table migration unverified on Tower. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088 remains partial pending source/grant isolation.

Next scoped transaction: PR37-091 (Domain reasoning adapters).


## PR37 implementation batch 091–092

PR37-091 `3a8b515`: optional typed domain reports for operational, identity, relational and learning requests, exact schema/value checks before source reads, explicit legacy scope admission, nonoperational review holds and receipt verification. PARTIAL: no domain-specific native store reads or authenticated domain grants; generic legacy requests remain supported, not domain certification. PR37-092 `3136e5b`: independent mandatory input and manifest digest checks, optional allocation accounting, detached records and evidence preservation; 12 seeded long-input variants and mutation cases. Fourteen regression methods added; unexecuted, actual git ls-remote failed DNS exit 128. Long-context retention is not semantic comprehension or proof of constraint satisfaction. No schema migration, manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088 and 091 remain partial.

Next scoped transaction: PR37-093 (Ambiguous intent handling).


## PR37 implementation batch 093–094

PR37-093 `d56a94c`: typed optional intent declaration, conservative normalized goal classification for speculation, quotations, apparent approvals and action requests, clarification holds and explicit nonexecution invariants. Heuristic classification may over-hold ordinary analysis and cannot establish semantic intent or native approval. PR37-094 `d243e4d`: explicit separate goal contexts with bounded evidence references and common constraints, typed conflicting-target arbitration, blocked combined rule derivations, replay-policy and structured-output verification. PARTIAL: independent per-goal inference dispatch, semantic conflict detection and natural-language goal decomposition not implemented. Fifteen regression methods added, unexecuted; actual local git ls-remote failed DNS exit 128. No schema migration, manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091 and 094 remain partial.

Next scoped transaction: PR37-095 (Independent self-check).


## PR37 implementation batch 095–096

PR37-095 `63dbab8`: independently recompute grounding, missing-information disposition, retained evidence uncertainty and abstention without candidate score input; verify review-only plan and authority boundary. Structural verifier shares native policy functions, not an external factual oracle. PR37-096 `f19c61a`: bounded native dependency index, live retained memory/lineage and association record rechecks, World Model revision/freshness and rule revision checks, run-local replay cache invalidation and core/executive disposition rechecks. Historical preview marked audit-only. PARTIAL: external grant revocation feeds, authenticated source reauthorization, durable reverse dependency index and atomic cross-store invalidation remain outstanding; cross-request reuse remains disabled. Thirteen regression methods added, unexecuted; actual local git ls-remote failed DNS exit 128. No schema migration, manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094 and 096 remain partial.

Next scoped transaction: PR37-097 (Reasoning regression corpus).


## PR37 implementation batch 097–098

PR37-097 `c6ebc52`: versioned 18-case synthetic reasoning corpus across seven categories, positive/negative coverage, actual native checker calls and redacted result matrix, corpus digest. PR37-098 `c08cb58`: fixed reasoning outcome taxonomy in both native cycle HTTP handlers, distinguishes 12 failure categories and completed review states; suppresses raw exception and gap text, preserves fixed recovery guidance and nonexecution. Twelve regression methods added, unexecuted; local git ls-remote confirmed DNS failure exit 128. Corpus is unit-level synthetic evaluation, not live or end-to-end acceptance evidence. Error response changes (verification 409, resource 503, raw detail/gaps removed) need client/route compatibility tests; unknown runtime ValueError/TypeError conservatively classified as verifier failure. No schema migration, manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094 and 096 remain partial.

Next scoped transaction: PR37-099 (Private reasoning telemetry).


## PR37 implementation batch 099–100

PR37-099 `aa5965d`: privacy-minimized process-local reasoning telemetry with 512-sample bound, lazy 24-hour expiry, fixed outcome codes and monotonic stage duration aggregates; no raw request or run identifiers. Core and executive timings overlap and must not be added. Existing diagnostic/audit records unaffected. PR37-100 `ebf1843`: offline synthetic acceptance gate, pinned pre-099 baseline, identical fixture and harness in separate clean worktrees, five repetitions per case, correctness/abstention/constraint-case/latency comparison, mandatory negative cases and explicit regression failures. PARTIAL: real baseline/candidate execution and full-cycle/live acceptance outstanding. Twelve regression methods added, unexecuted; actual local git ls-remote failed DNS exit 128. Gate thresholds (2x baseline + 1 ms aggregate and 30 s sample cap) provisional engineering defaults, not validated service SLOs. No schema migration, manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE preserved. 088, 091, 094, 096 and 100 remain partial.

Next scoped transaction: PR37-101. Workstream 02 implementation pass concluded; partial repairs and acceptance remain outstanding.


## Partial-transaction repair pass — PR37-088 and PR37-091

Repair pass 088–091 (earliest partial items): PR37-088 `a7fffcac`: native cross-request pure rule computation reuse, including initial inference and verification, after current explicit reasoning grant and fresh source selection/revalidation. Exact request, engine-instance namespace, scope, grant revision and complete rule/source snapshot key; detached values, bounded process cache, independent first miss verification, no old authorization or cycle identity reuse. PARTIAL remains: the original whole-cycle/executive result reuse portion is still not implemented; reusing an entire old result would require time/side-effect/source isolation across executive stores. PR37-091 `bd3bce0`: typed native operational capability/store metadata, identity record label comparison, directed relationship presence and owner-bound learning review state, exact separately authenticated domain grant, native active-person view ACL, fixed source ownership/layer, read-only bounded projections and final live revalidation. IMPLEMENTED_VALIDATION_PENDING for typed native metadata/scope contract; reported identity/relationship/learning truth and writes remain prohibited by design. Existing typed clients must provision the new domain-specific grant header; generic legacy calls remain compatible. Sixteen new regression methods submitted (seven cross-request, nine domain); unexecuted because actual git ls-remote failed DNS. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE unchanged. Provisional shared cache 16 entries, 8 MiB, max 2 MiB/result and 30-second TTL; domain grant catalog max 64 and ACL rows max 64. Native domain source read/identity ACL are metadata-only, no cross-store atomicity, no guarantee against all legacy shared-history disclosure; wider historical source isolation remains a distinct requirement. Later plan review of a new domain result requires current domain grant context and fails closed where that context is unavailable.


## Partial-transaction repair pass — 088 and 094

Repair pass 088/094: PR37-088 `d684fef` opt-in full completed-candidate reuse at both native core and executive entrypoints, original operation identity and separate request receipt, no repeat of internal effects, exact input/grant/config/lane key, live retained-source and durable stage/core verification, read-only SQLite data_version and file-identity fences across participating stores, independent TTL. Changed evidence, grant or configuration forces fresh computation or denial. Whole-result reuse deliberately limited to eligible explicit retries without typed domain, multi-goal or plan/control metadata; those requests retain fresh evaluation and eligible pure rule reuse. Original telemetry is clearly labeled, not fresh measurement. PR37-094 `77ce5e1` separate native pinned rule inference per explicitly declared goal, isolated selected evidence, no target-as-premise or cross-goal facts, shared hard constraint checks, isolated candidate derivation provenance and independent replay verification, typed conflicts across desired and derived values and no automatic winner. Both meet their bounded native transaction criteria; IMPLEMENTED_VALIDATION_PENDING, not validated. General open-ended natural-language goal decomposition and arbitrary semantic entailment are not implemented; unsupported free-text semantics are not treated as verified. Eighteen new regression methods submitted, not executed; actual local git ls-remote failed DNS exit 128. Provisional whole-result cache one per engine/lane, max 4 MiB, 10-second TTL, up to 12 native SQLite watches, goal inference max eight goals, 64 derived keys/goal, 512 claims and 128 KiB receipt. No cross-store atomic snapshot, distributed cache, external execution, new data access, or automatic arbitration; concurrent noncooperative mutation during original computation is not fully excluded, live deployment and latency validation outstanding. No manual Actions, merge or deployment. Direct HTTPS/no-VPN LTE unchanged.


## Partial-transaction repair pass — 096 and 100

Repair pass 096/100: PR37-096 `e83701d`: durable native exact-source withdrawal grants, irreversible local withdrawal receipts plus independent tombstones, reverse dependency index registered in same transaction as every new core cycle, live checks on retained memory/association/world/rule revision and cached computations, current-cycle reverse-index validation, bounded affected-cycle inventory. Native withdrawal criterion implemented; PARTIAL remains because external provider revocation feeds and source-level authenticated external reauthorization, legacy reverse-index backfill and cross-store atomic invalidation are not implemented. PR37-100 `3dfe1cc`: actual native core/executive isolated fixture measurement harness, six cases x two lanes x three repeats per checkout, same harness across pinned baseline and candidate, independent rule replay and constraint checks, lifecycle and no-authority checks, mandatory negative failures, unstable/incomplete baseline and latency gate. PARTIAL remains because real baseline and candidate measurements and live acceptance have not been executed. Git checkout attempt in current turn actually failed DNS (exit 128). Seventeen new regression methods submitted, not run. Provisional source grant cap 64, withdrawal cap 4096, inventory page max 32, three native samples/case, aggregate median limit 2x baseline +25 ms and per-case max 30 s; no automated deletion or reauthorization. No external dispatch, merge, deployment, or manual GitHub Actions. Existing direct HTTPS/no-VPN LTE unchanged.


## Continued acceptance repair — 100

PR37-100 continued completion repair: `a0ece5b` expands native fixtures from 6 to 10 cases (false derivation, nonmatching premise, unknown observation, unstructured constraint), two lanes x three repeats = 60 native samples per revision; negative holds require the expected checklist category. Native report schema 1.1 retains individual samples, fixed redacted error codes, recomputed aggregates and suite identity including thresholds. Persisted core cycle identity/evidence/action are checked against returned results, plus SQLite quick_check and exact lane lifecycle. Positive cases measure local derivation correctness, not unrestricted review or external truth. `3b09e31` rejects incomplete/unstable synthetic baselines, noninteger repeats, extra report fields and invalid durations. `a1fe8e0` verifies baseline ancestry, tracked fixture/harness bytes, worker report shape and final integrity; worker subprocesses use temporary cwd/HOME/TMPDIR, allowlisted environment and Python isolated/no-bytecode mode. This is environment isolation, not an OS/network sandbox. Existing latency thresholds unchanged; 900000 ms report-value bound matches worker timeout. `ce28e77`, `5c8d6b9`, `742b6d4`: nine new regression methods, plus updated existing sample fixtures. Three runner tests actually passed locally (0.037 s) using exact copied files verified by Git blob SHA bfb9c76546939e27320ce5b0078d1ed732521937 and 444c2418ca0a5ba193dbdfd11caa1d912f54c2da. The other six new methods and full native/synthetic baseline-candidate measurements remain unexecuted: actual git ls-remote failed DNS exit 128. No actual correctness/latency improvement or deployed acceptance claimed. No schema changes, manual GitHub Actions, merge or deployment. Direct HTTPS/LTE without VPN unchanged. PARTIAL_VALIDATION_PENDING remains because measured acceptance is the transaction criterion. Next actionable repair 105 Feasibility assessment; keep 100 on measurement ledger.
