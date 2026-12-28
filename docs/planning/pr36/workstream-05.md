# PR36 workstream 05 — Relationship extraction

50 planned transactions. Each remains open until implementation, executable evidence, and applicable owner/host acceptance are recorded. Historical baseline is not current. See master ledger for gates and dependency rules.

| Transaction | Repair / upgrade | Acceptance evidence |
|---|---|---|
| PR36-201 | Relationship scope boundary | allow documented non-person entity links and explicitly declared authorized links only |
| PR36-202 | Relationship ontology registry | permitted relation types versioned and validated |
| PR36-203 | Prohibited inference guard | private interpersonal states and sensitive traits are never inferred |
| PR36-204 | Edge source permission check | unauthorized source cannot produce a persisted link |
| PR36-205 | Explicit relationship evidence contract | accepted link has source reference and declared predicate |
| PR36-206 | Entity endpoint validation | both endpoints exist in authorized namespace |
| PR36-207 | Entity type compatibility | invalid source/target type pair rejected |
| PR36-208 | Relationship direction semantics | directed and symmetric types behave as specified |
| PR36-209 | Deterministic edge identity | same authorized assertion maps to one logical edge |
| PR36-210 | Edge provenance multiplicity | repeat source occurrence retained without duplicating edge |
| PR36-211 | Conflicting assertion handling | conflict held for review instead of automatic conclusion |
| PR36-212 | Unknown predicate handling | unsupported relation remains unclassified |
| PR36-213 | Explicit negation handling | negative assertion cannot be persisted as positive edge |
| PR36-214 | Temporal validity fields | declared validity dates stored without invented dates |
| PR36-215 | Temporal interval validation | invalid range rejected before persistence |
| PR36-216 | Source revision binding | edge links to exact version of declared evidence |
| PR36-217 | Supersession semantics | new authorized assertion can replace active version with trace |
| PR36-218 | Withdrawal handling | revoked assertion no longer appears as active |
| PR36-219 | Edge deletion authorization | only scoped owner can remove eligible links |
| PR36-220 | Edge retention enforcement | expired link excluded or removed according to policy |
| PR36-221 | Candidate queue for ambiguous technical links | ambiguous endpoint remains candidate without auto-binding |
| PR36-222 | Structured reference extraction | synthetic document citations resolve only declared document identifiers |
| PR36-223 | Project containment edges | explicit manifest membership produces deterministic link |
| PR36-224 | Artifact derivation edges | declared build inputs and outputs linked with receipt |
| PR36-225 | File dependency links | explicit package dependencies use scoped identifiers |
| PR36-226 | Service dependency graph | configured service references validate against registry |
| PR36-227 | Evidence attachment association | authorized attachment links to declared parent artifact |
| PR36-228 | Duplicate technical reference normalization | equivalent explicit references share identity |
| PR36-229 | Cross-project edge isolation | cross-scope links refused without explicit grant |
| PR36-230 | Edge write transaction | edge and provenance committed together |
| PR36-231 | Concurrent edge insertion | same key under competing writes yields one active edge |
| PR36-232 | Edge integrity scanner | dangling references reported without automatic reassignment |
| PR36-233 | Orphan recovery preview | proposed technical fix requires explicit verified endpoint |
| PR36-234 | Graph pagination contract | bounded result size and stable cursor on static fixture |
| PR36-235 | Graph traversal authorization | inaccessible nodes and edges not exposed through expansion |
| PR36-236 | Cycle handling | technical cyclic dependencies terminate with explicit cycle marker |
| PR36-237 | Graph query performance | large synthetic graph bounded by depth and row limits |
| PR36-238 | Relationship quality metrics | valid, unresolved and rejected links counted separately |
| PR36-239 | Graph event deduplication | replayed edge receipt does not produce another logical event |
| PR36-240 | Relationship UI provenance | authorized viewer can inspect declared source and revision |
| PR36-241 | Relationship UI correction | explicit correction preserves previous assertion |
| PR36-242 | Relationship audit export | aggregate output excludes private endpoint labels |
| PR36-243 | Schema compatibility migration | legacy explicit edges remain readable |
| PR36-244 | Legacy link provenance review | unknown origin held rather than treated as verified |
| PR36-245 | Fault injection edge persistence | interrupted write leaves neither partial edge nor lost receipt |
| PR36-246 | Ontology version migration | unknown legacy types remain explicit unresolved records |
| PR36-247 | Synthetic extraction benchmark | precision and recall measured on labeled non-person technical references |
| PR36-248 | Authorization and privacy negative tests | sensitive inference and unauthorized linking rejected |
| PR36-249 | End-to-end explicit link fixture | manifest-to-graph-to-receipt works for permitted data |
| PR36-250 | Explicit relationship acceptance report | valid explicit links, unknowns and review backlog measured without inference targets |
