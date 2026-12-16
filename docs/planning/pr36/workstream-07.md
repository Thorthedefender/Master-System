# PR36 workstream 07 — Semantic memory conversion/yield

50 planned transactions. Each remains open until implementation, executable evidence, and applicable owner/host acceptance are recorded. Historical baseline is not current. See master ledger for gates and dependency rules.

| Transaction | Repair / upgrade | Acceptance evidence |
|---|---|---|
| PR36-301 | Semantic yield baseline | accepted unique records divided by eligible source units, not fabric event total |
| PR36-302 | Conversion funnel instrumentation | extraction, eligibility, review, commit and retrieval counts reconcile |
| PR36-303 | Memory eligibility policy | document source classes, consent, retention and permitted transformations |
| PR36-304 | Disallowed content guard | unauthorized or sensitive inferred profiles never become semantic memory |
| PR36-305 | Technical fact extraction contract | synthetic explicit facts retain exact source spans and provenance |
| PR36-306 | Source support validation | unsupported generated statements held rather than committed as facts |
| PR36-307 | Source scope authorization | conversion cannot widen original access grants |
| PR36-308 | Distinguish quotation and summary | each output carries transformation type and source version |
| PR36-309 | Text normalization contract | original bytes preserved and normalization version recorded |
| PR36-310 | Chunking determinism | same versioned input yields stable chunk boundaries and identifiers |
| PR36-311 | Chunk overlap deduplication | overlap cannot inflate accepted memory yield |
| PR36-312 | Structured data extraction | declared JSON/CSV facts map to validated schema |
| PR36-313 | Empty content disposition | empty or non-extractable artifact has explicit terminal reason |
| PR36-314 | Unsupported parser handling | source remains intact with recoverable capability gap |
| PR36-315 | Extraction timeout isolation | one large or malformed input cannot block unrelated items |
| PR36-316 | Extraction resource limits | memory and time budgets enforced on synthetic stress fixtures |
| PR36-317 | Versioned extraction configuration | reprocessing can be compared with previous parser version |
| PR36-318 | Semantic candidate identity | same source unit and transformation version deduplicated |
| PR36-319 | Near-duplicate preview | possible duplicates surfaced without automatic lossy merge |
| PR36-320 | Exact duplicate suppression | identical scoped content yields one logical record |
| PR36-321 | Contradiction detection boundary | conflicting explicit facts held without inferring truth |
| PR36-322 | Explicit correction handling | authorized revision supersedes accepted fact with trace |
| PR36-323 | Source version invalidation | changed source marks dependent stale representations |
| PR36-324 | Source deletion cascade policy | derived copies and indexes reflect authorized removal |
| PR36-325 | Retention synchronization | memory expiry respects earliest applicable source deadline |
| PR36-326 | Memory confidence semantics | confidence indicates extraction quality, not personal traits |
| PR36-327 | Abstention reporting | unsubstantiated candidate receives explicit reason |
| PR36-328 | Safe deterministic conversion lane | only approved low-risk source classes auto-stage |
| PR36-329 | Protected review lane | consequential, ambiguous and sensitive content remains held |
| PR36-330 | Review outcome attribution | declined and approved candidates do not inflate automatic yield |
| PR36-331 | Memory write idempotency | retry does not create duplicate committed facts |
| PR36-332 | Atomic commit and receipt | candidate and accepted record stay coherent across interruption |
| PR36-333 | Conversion queue scheduling | bounded fair batches across eligible source classes |
| PR36-334 | Conversion retry policy | only transient errors consume bounded retry budget |
| PR36-335 | Embedding capability boundary | no external transfer without explicit permission and configuration |
| PR36-336 | Index versioning | embedding/index version bound to canonical record version |
| PR36-337 | Index rebuild preview | counts and scope validated before authorized rebuild |
| PR36-338 | Index swap atomicity | failed rebuild leaves prior usable index intact |
| PR36-339 | Retrieval authorization | search and snippets enforce original source scope |
| PR36-340 | Retrieval relevance evaluation | synthetic technical questions match expected facts and sources |
| PR36-341 | Stale retrieval prevention | withdrawn or superseded facts excluded from current results |
| PR36-342 | Semantic UI provenance | approved viewer sees source revision and extraction status |
| PR36-343 | Semantic queue diagnostics | reason categories distinguish legitimate abstention from faults |
| PR36-344 | Memory retrieval latency benchmark | large synthetic corpus tested against documented budget |
| PR36-345 | Legacy semantic migration | historical records remain accessible under existing authorization |
| PR36-346 | Reprocessing impact report | dry run reports new, duplicate, stale and held records |
| PR36-347 | Fault injection conversion suite | parser failure, commit interruption and retry tested |
| PR36-348 | Semantic quality regression corpus | unsupported claims and duplicate facts rejected |
| PR36-349 | End-to-end semantic fixture | permitted source to fact to scoped search with evidence |
| PR36-350 | Semantic memory acceptance report | eligible yield, precision, review holds and bottlenecks measured |
