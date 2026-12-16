# Workstream 2 — Advanced reasoning and contextual intelligence

**PR37-051–PR37-100 · 50 major targets · OPEN**

Original scope trace: Core reasoning/orchestration; decision flow; guardrails.

Candidate surfaces to inspect: services/fabric/msc_cognitive_cycle.py; msc_cognitive_fabric.py; msc_logic_rules.py; msc_conflict_fabric.py; msc_uncertainty_preservation.py.

Master AI is the active system-wide intelligence responsible for the entire operational MSC project, not a parallel AI service. Lab AI is the separate sandbox for simulators, experiments and eventual self-building. PR37 includes Master-side Lab discovery, authorized request/response contracts, evidence review and promotion governance only; Lab internal development is out of scope. No unapproved production self-modification, expanded data access, autonomous approval, or weakened PR36 safeguards. Proposed repair targets are not assertions of confirmed defects. Inspect native implementation first; if existing behavior satisfies the criterion, verify and document rather than duplicate it.

| Transaction | Major fix / upgrade | Proposed minimum acceptance criterion | Status |
|---|---|---|---|
| PR37-051 | Reasoning request contract | Validate objective, constraints, evidence scope, output schema and budget. | OPEN |
| PR37-052 | Cognitive lifecycle | Durable context, inference, verification and disposition stages; no partial-as-final. | OPEN |
| PR37-053 | Context manifest | Every input has origin, revision, grant and relevance; flag missing evidence. | OPEN |
| PR37-054 | Context retrieval relevance | Labeled fixtures exclude irrelevant and cross-project distractors. | OPEN |
| PR37-055 | Temporal context integrity | Changed chronology and stale facts tested. | OPEN |
| PR37-056 | Identity grounding | Raw names never implicitly associate with confirmed identities. | OPEN |
| PR37-057 | Relationship grounding | Accepted declared relations retain source and uncertainty. | OPEN |
| PR37-058 | Semantic context selection | Rank permitted memories; resist adversarial distractors. | OPEN |
| PR37-059 | Working-memory isolation | Concurrent sessions cannot read or overwrite intermediate context. | OPEN |
| PR37-060 | Context budget allocation | Reserve mandatory constraints before optional material. | OPEN |
| PR37-061 | Compression fidelity | Golden tests retain material evidence, uncertainty and source links. | OPEN |
| PR37-062 | Contradiction detection | Conflicting assertions both preserved. | OPEN |
| PR37-063 | Contradiction adjudication | Resolution requires applicable authority and evidence; otherwise unresolved. | OPEN |
| PR37-064 | Uncertainty propagation | Repeated source cannot increase independent confidence. | OPEN |
| PR37-065 | Evidence independence | Copied lineage does not count as corroboration. | OPEN |
| PR37-066 | Claim verification | Material claim links to admissible evidence or is marked hypothesis. | OPEN |
| PR37-067 | Missing-information strategy | Clarification or safe conditional outcome when prerequisite absent. | OPEN |
| PR37-068 | Abstention calibration | Measure unsupported conclusions on labeled unknown cases. | OPEN |
| PR37-069 | Assumption ledger | Changed assumptions invalidate dependent outcomes. | OPEN |
| PR37-070 | Counterexample search | Bounded opposing evidence check retains material disconfirmers. | OPEN |
| PR37-071 | Alternative hypotheses | Compare plausible explanations on same evidence. | OPEN |
| PR37-072 | Causal reasoning safeguards | Correlation and precedence not labeled causation without justification. | OPEN |
| PR37-073 | Multi-step consistency | Invalid dependency blocks final conclusion. | OPEN |
| PR37-074 | Rule applicability | Check premises, scope and exceptions; unknown not true. | OPEN |
| PR37-075 | Rule precedence | Conflicts resolve explicitly or hold. | OPEN |
| PR37-076 | Rule revision replay | Same evidence and version reproduce structured result. | OPEN |
| PR37-077 | Constraint verification | Independent deterministic check of all hard constraints. | OPEN |
| PR37-078 | Numerical reasoning checks | Recompute totals, units and ranges. | OPEN |
| PR37-079 | Temporal reasoning checks | DST, duration and event order fixtures pass. | OPEN |
| PR37-080 | Structured inference output | Separate facts, hypotheses, uncertainty and next actions. | OPEN |
| PR37-081 | Confidence calibration | Report held-out task-class calibration metrics. | OPEN |
| PR37-082 | Context injection resistance | Imported instructions cannot override controlling request or grant. | OPEN |
| PR37-083 | Model response validation | Malformed or unauthorized proposal rejected. | OPEN |
| PR37-084 | Model capability negotiation | Only configured eligible model selected; unavailable held. | OPEN |
| PR37-085 | Inference fallback hierarchy | Fallback preserves constraints, scope and budget. | OPEN |
| PR37-086 | Reasoning timeout | Bound inference and verifier stages; recoverable incomplete outcome. | OPEN |
| PR37-087 | Reasoning loop termination | Repeated state and nonprogress stop at configured cap. | OPEN |
| PR37-088 | Reasoning deduplication | Equivalent current authorized request reuses valid result; changed evidence recomputes. | OPEN |
| PR37-089 | Conclusion revision comparison | Explain material outcome change with evidence revision. | OPEN |
| PR37-090 | Evidence rationale summary | Concise evidence and alternatives; no private intermediate trace. | OPEN |
| PR37-091 | Domain reasoning adapters | Typed operational, identity, relational and learning inputs. | OPEN |
| PR37-092 | Long-context evaluation | Critical facts and constraints survive varied position/distractors. | OPEN |
| PR37-093 | Ambiguous intent handling | Speculation and request cannot become approval. | OPEN |
| PR37-094 | Multi-goal separation | Independent objectives remain separate; conflicts surfaced. | OPEN |
| PR37-095 | Independent self-check | Verification does not rely solely on candidate confidence. | OPEN |
| PR37-096 | Source withdrawal invalidation | Revoked or revised evidence invalidates cached inference. | OPEN |
| PR37-097 | Reasoning regression corpus | Synthetic ambiguity, contradiction and uncertain cases pinned. | OPEN |
| PR37-098 | Reasoning error taxonomy | Typed missing context, conflict, timeout and malformed outcomes. | OPEN |
| PR37-099 | Private reasoning telemetry | Stage durations and outcome codes only; no sensitive raw input. | OPEN |
| PR37-100 | Reasoning acceptance gate | Measured correctness, abstention and constraint adherence versus baseline. | OPEN |

## Evidence

Record inspected baseline, observed defect or upgrade rationale, changed paths or verified no-change finding, commit, test and measured result, dependencies and limitations per transaction. No live effect without authorization. See [master ledger](README.md).
