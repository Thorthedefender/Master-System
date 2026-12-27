# PR51 numbered transaction closure register

Reviewed base `b99e29e88ff23222831181281de59bb843478312`. Owner directed a shift to finishing and closing numbered transactions. This is the active follow-up **local engineering closure** record; the original 500-row handoff remains immutable. A closure means the originally declared implementation slice has passed its targeted local acceptance and adverse checks, and actual native source wiring has been reviewed. It does not certify an untested deployment, full runtime integration, or owner/product acceptance; those gates remain visible. If later source drift or contrary evidence invalidates a closure, reopen the affected local engineering item instead of silently retaining success.

| Original ID | Declared local engineering closure | Remaining acceptance |
|---|---|---|
| PR37-004 | LOCAL_ENGINEERING_CLOSED — declared local inventory and injected observation evidence | Actual peer/host reachability, socket timeout, native HTTP and complete inventory acceptance pending. |
| PR37-006 | LOCAL_ENGINEERING_CLOSED — declared local bounded dependency projection | Actual native HTTP, observed topology/peer timeout, full installed-system and owner acceptance pending. |
| PR37-009 | LOCAL_ENGINEERING_CLOSED — declared local boot readiness state machine | Actual managed boot, native HTTP, migrations, peer/host and continuous readiness/owner acceptance pending. |
| PR37-011 | LOCAL_ENGINEERING_CLOSED — declared local committed snapshot persistence | Actual managed startup, power-loss/host, historical-volume and formal acceptance pending; no freshness guarantee. |
| PR37-016 | LOCAL_ENGINEERING_CLOSED — declared local expected-version persistence | Actual native/host, cross-store and deployed historical data acceptance pending; legacy unconditional writes not fenced. |
| PR37-017 | LOCAL_ENGINEERING_CLOSED — declared operation-health diagnostic projection | Actual peer refresh/health, native HTTP, authenticated permission evaluation, host and full project acceptance pending. |
| PR37-019 | LOCAL_ENGINEERING_CLOSED — declared local audit metadata checkpoint | Actual native/host, caller authorization, deployed historical migration/retention pending; no external delivery. |
| PR37-020 | LOCAL_ENGINEERING_CLOSED — declared audit metadata reconciliation/receipt integrity | Actual native/host, broader reconciliation/historical-volume and owner acceptance pending. |
| PR37-021 | LOCAL_ENGINEERING_CLOSED — strict versioned Master bootstrap configuration subset | Actual managed boot/host deployment review; other service/domain environment parsers are outside this declared slice. |
| PR37-022 | LOCAL_ENGINEERING_CLOSED — redacted startup configuration provenance subset | Actual HTTP/host and independent caller-authorization verification; process-local activation ID is not a durable rollout revision (separate rollout scope). |
| PR37-023 | LOCAL_ENGINEERING_CLOSED — declared resource rollout preview and inert denial | Actual native/peer/host and wider config impact acceptance pending. |
| PR37-024 | LOCAL_ENGINEERING_CLOSED — revision-fenced disposable storage activation/rollback | Actual native HTTP, deployed volume, cross-service atomicity and owner acceptance pending. |
| PR37-025 | LOCAL_ENGINEERING_CLOSED — declared feature dependency matrix | Native integration, actual peer/host acceptance pending; no expanded permission or exposure. |
| PR37-026 | LOCAL_ENGINEERING_CLOSED — declared disposable diagnostic fixture isolation | Actual full application transport/OS isolation, native HTTP subprocess, external identity and owner acceptance pending. |
| PR37-031 | LOCAL_ENGINEERING_CLOSED — composite per-store observation subset | Actual HTTP/host integration, broader stores and cross-service acceptance pending. |
| PR37-033 | LOCAL_ENGINEERING_CLOSED — declared local lifecycle state invariants | Actual managed host/worker lifecycle, process lease and formal acceptance pending. |
| PR37-034 | LOCAL_ENGINEERING_CLOSED — dependency-ordered master.db migration registry | Deployed historical-volume and rollback acceptance; independent other store migrations pending. |
| PR37-036 | LOCAL_ENGINEERING_CLOSED — bounded redacted state export schema | Actual HTTPS, owner grant provisioning/rotation, host and native integration acceptance pending. |
| PR37-038 | LOCAL_ENGINEERING_CLOSED — declared evidence-only reconstruction preview | Actual native/host/owner acceptance and independent historical provenance pending; no restoration. |
| PR37-041 | LOCAL_ENGINEERING_CLOSED — declared managed application environment-root guard | Actual managed startup/host, OS isolation/network/mount and owner acceptance pending. |
| PR37-286 | LOCAL_ENGINEERING_CLOSED — actual Calendar Node capability inventory and fail-closed client availability | Actual owner-authenticated browser and host acceptance pending; no external calendar operations implemented. |
| PR37-373 | LOCAL_ENGINEERING_CLOSED — shared SQLite contention cap, typed pressure and competing-writer fixture | Actual managed host and wider caller/aggregate diagnostics acceptance pending. |
| PR37-457 | LOCAL_ENGINEERING_CLOSED — measured active-calendar timeline index, historical fixture migration and insert cost | Representative deployed workload/host and broader query optimization acceptance pending. |
| PR37-460 | LOCAL_ENGINEERING_CLOSED — CalendarStore managed connection lifetime, instance cap and cleanup | Other stores, deployed global concurrency and host acceptance remain pending. |
| PR37-392 | LOCAL_ENGINEERING_CLOSED — actual shared SQLite health diagnostic redaction and bounded report evidence hash | Wider runner/other diagnostic surfaces and host acceptance pending. |
| PR37-456 | LOCAL_ENGINEERING_CLOSED — runnable synthetic native calendar query profiler with measured baseline/candidate | Wider deployed workloads and host performance acceptance pending. |
| PR37-393 | LOCAL_ENGINEERING_CLOSED — typed local evidence classes and explicit held host gate on actual local receipts | Independent real-host evidence/owner acceptance and remaining native surfaces pending. |
| PR37-489 | LOCAL_ENGINEERING_CLOSED — repeatable bounded synthetic query profile with source/recipe manifest pin and variance report | Exact deployed revision and broader host/benchmark acceptance pending. |
| PR37-386 | LOCAL_ENGINEERING_CLOSED — separate persistent synthetic fixture restore drill, verified source preservation and full fixture parity | Owner-reviewed actual backup/target, host and formal acceptance pending. |
| PR37-439 | LOCAL_ENGINEERING_CLOSED — Calendar audit append receipts, consistency and independent head comparison | Historical authenticity, separate pin custody, broader native audit and host acceptance pending. |
| PR37-459 | LOCAL_ENGINEERING_CLOSED — bounded redacted keyset pages in one inspection read snapshot | Actual authenticated native HTTP/host and wider pagination acceptance pending. |
| PR37-035 | LOCAL_ENGINEERING_CLOSED — exact base inspection boundary and scoped SQLite read-only guard | Live authenticated HTTP, full legacy/native derived route coverage and host acceptance pending. |
| PR37-037 | LOCAL_ENGINEERING_CLOSED — actual native selected health read isolates invalid rows and holds inconsistent summary | Native sync/proxy and broader host/owner acceptance pending. |
| PR37-454 | LOCAL_ENGINEERING_CLOSED — actual bounded synthetic calendar event replay volume baseline | Broader event fabric and deployed workload/host acceptance pending. |

| PR37-464 | LOCAL_ENGINEERING_CLOSED — bounded native calendar resource-retention probe with steady-state RSS samples and resource-release observations | Longer and mixed workloads, platform-specific instrumentation and deployed host acceptance pending. |

| PR37-463 | LOCAL_ENGINEERING_CLOSED — measured native calendar timeline allocation reduction and exact full projection parity | Other workloads, uninstrumented/deployed performance and host acceptance pending. |

| PR37-039 | LOCAL_ENGINEERING_CLOSED — native topology observation metadata and actual dashboard refresh, age and expanded drilldown | Actual browser, authenticated peer observations and host acceptance pending. |

| PR37-430 | LOCAL_ENGINEERING_CLOSED — bounded backup manifest shape admission before parse or expensive archive work | Other input surfaces and deployed host acceptance pending. |

| PR37-455 | LOCAL_ENGINEERING_CLOSED — scoped Calendar candidate queue arrival, review throughput and age baseline | Ingest and other queue metrics, broader load and deployed host acceptance pending. |

| PR37-432 | LOCAL_ENGINEERING_CLOSED — archive review data-only selected regular member and verified imported SQLite read policy | Other ingestion mechanisms and host acceptance pending. |

| PR37-493 | LOCAL_ENGINEERING_CLOSED — actual pre-PR37 historical base schema, populated copy migration and storage reopen | Actual old/new images, owner data, deployment and rollback-write acceptance pending. |

| PR37-382 | LOCAL_ENGINEERING_CLOSED — actual native startup migration preflight of all existing planned schema objects before checkpoint/DDL | Actual deployed historical stores, multi-step concurrent mutation and owner acceptance pending. |

| PR37-385 | LOCAL_ENGINEERING_CLOSED — actual manual backup archive verification binds exact independent pins and blocks local copy on mismatch | Actual owner backup/restore admission, deployment and host acceptance pending. |

**Local engineering closures: 43/500. Formal VERIFIED: 0/500.** Twenty-three were already implementation-submitted; PR37-286, PR37-373, PR37-382, PR37-385, PR37-386, PR37-392, PR37-393, PR37-430, PR37-432, PR37-439, PR37-454, PR37-455, PR37-456, PR37-457, PR37-459, PR37-460, PR37-463, PR37-464, PR37-489 and PR37-493 were OPEN in the frozen handoff and are implemented and locally closed in PR51. The frozen ledger remains 120 implemented-validation-pending, 64 partial and 316 open. No transaction is represented as full production acceptance.

## PR37-021 — Configuration schema

Original minimum: reject unknown critical keys and conflicting limits. Mandatory package: strict versioned parser, bounds, dependency checks, explicit defaults, malformed numeric and unknown-critical-key adverse scenario. Earlier submitted implementation `fc9c97e39f86276a1f031de0af351b603a6fecc5` defines the reserved Master bootstrap/proxy/connector subset.

Closure evidence:
- Existing parser is profile-scoped and immutable; explicit default/environment source, version, integer/timeout, boolean and known-key restrictions remain in place. Six new tests cover every applicable profile, defaults and immutable maps, three reserved namespaces, invalid types/version and port bounds, proxy/upload limits and timeout bounds, rejection without changing an existing config, and actual script preflight placement.
- Two previous selected methods passed again (existing malformed flags, numeric, URL, token dependency and conflicting limits). **8/8 methods, six new**, including explicit negative/fault subcases.
- Source AST confirms all four actual entrypoint script guards call the common claim entrypoint before lower-layer import/state initialization, and claim performs config parse before preflight, lease or binding. This is static native wiring evidence, not an actual boot or live authority test.
- No runtime correction was required: inspected declared criterion already satisfies these verified cases. No parser, environment, route, public remote settings, permissions or deployment were modified.

## PR37-022 — Configuration provenance

Original minimum: report effective value source and revision without secrets. Mandatory package: effective source/precedence, redacted revision diff, deterministic fingerprint, secret marker excluded. Earlier implementation `6f06117ba3a4fd0fca02a4f26933e1c635e4593b` supplies this within the declared startup subset, with a process-local activation ID.

Closure evidence:
- Existing projection distinguishes default/environment, private configured status, active/candidate and source/value drift; it does not serialize or fingerprint raw private values. Six new tests cover all four profiles, public revision and exact source labels, private fields and markers, private-only drift preserving public fingerprint, invalid candidate retaining active projection, unmanaged/wrong-profile denial of active revision and native read-only GET route inheritance.
- Two previous selected methods passed again (deterministic precedence, redaction, private-only/source-only drift and invalid candidate). **8/8 methods, six new**. Private fixture markers not present in serialized results; no actual credentials used.
- Source AST confirms the existing base GET returns the pure provenance projection and the three derived handlers retain inherited fallback. No runtime/HTTP handler boot or host acceptance.
- No runtime correction required within the declared subset. Durable activation/rollback revision is a different transaction; no new authority or activation mechanism.

## Reproducibility

Exact source blobs independently matched on the reviewed base:

| Path | Git blob |
|---|---|
| services/system/msc_master_config.py | `28854d3e3b8036ee7e321c8a53204aa822eb3f0d` |
| services/system/msc_master_config_provenance.py | `6a9649f90833a3c53acceb0c400a51be8707ade2` |
| services/system/msc_master_feature_matrix.py | `775cd56c5bc9677d7880ebc55d3ca45f53a660d2` |
| services/system/msc_master_ownership.py | `26055814070e978512000929ece40edbcb7ca4b8` |
| server.py | `496cf48dabbf7234a88f02d12462665d04e05434` |
| server_integrated.py | `9974a16ab60a241c6eb58753c260f5a80004aa72` |
| server_attention_integrated.py | `2f768b3d258f473ff947d05fa44cfbe5f39fa8e3` |
| server_runtime.py | `4cf40e34368b3611a06edc879b6f09829e5d89e3` |
| tests/test_pr37_master_config.py | `8e1d34812018d0201d3fcb1211a552289e221b2d` |
| tests/test_pr37_config_provenance.py | `d306a6fc9bb276a336ac4a4dc2f31f1564808f26` |

With these exact source inputs, targeted local runs of both original test classes and `tests/test_pr51_config_transaction_closure.py` produced 16/16 passes (four earlier selected methods rerun; twelve new distinct methods). The isolated invocation added a Python audit guard against socket, subprocess and process-execution operations, with zero forbidden attempts. It imported only the pure configuration/projection modules and their declared feature-matrix dependency, and inspected server/ownership source as AST text. No live state, network or deployment, no actual runtime start and no CI. Pending independent native boot, integration, suitable release gates and owner acceptance remain distinct.

Previous PR51 batches recorded 126 distinct selected fixture methods. The twelve new methods here are separate evidence; the four rerun methods must not be counted again. Subsequent closure changes require an exact named evidence review.

## Batch 11 storage closure detail

See [PR37-031 and PR37-034 evidence](TRANSACTION_CLOSURES_BATCH_11.md). 20/20 isolated checks passed, including ten distinct new methods and ten previously selected methods rerun. Both declared scopes locally engineering-closed; no formal promotion.

## Batch 12 feature dependency closure

See [PR37-025 evidence](TRANSACTION_CLOSURES_BATCH_12.md). 9/9 selected checks (seven new, two prior rerun), plus 16/16 regression checks for PR37-021/022 after diagnostic correction; five local closures total, formal acceptance pending.

## Batch 13 configuration rollout closures

See [PR37-023 and PR37-024 evidence](TRANSACTION_CLOSURES_BATCH_13.md). 10/10 checks, eight newly counted and two previously counted rerun; seven local closures total, formal acceptance pending.

## Batch 14 state export closure

See [PR37-036 evidence](TRANSACTION_CLOSURES_BATCH_14.md). 12/12 isolated checks: six new and six prior rerun. Eight local closures total, formal acceptance pending.

## Batch 15 reconstruction preview closure

See [PR37-038 evidence](TRANSACTION_CLOSURES_BATCH_15.md). 11/11 local checks (six new, five rerun). Nine local closures total; formal acceptance pending.

## Batch 16 environment separation closure

See [PR37-041 evidence](TRANSACTION_CLOSURES_BATCH_16.md). 11/11 isolated checks (six new, five prior rerun); ten local closures total, formal acceptance pending.

## Batch 17 lifecycle invariant closure

See [PR37-033 evidence](TRANSACTION_CLOSURES_BATCH_17.md). 11/11 local checks (five new, six prior rerun); eleven local closures total, formal acceptance pending.

## Batch 18 audit metadata closure

See [PR37-019 and PR37-020 evidence](TRANSACTION_CLOSURES_BATCH_18.md). 13/13 isolated checks (eight new, five rerun); thirteen local closures total, formal acceptance pending.

## Batch 19 revision fence closure

See [PR37-016 evidence](TRANSACTION_CLOSURES_BATCH_19.md). 7/7 isolated checks (five new, two rerun); fourteen local closures total, formal acceptance pending.

## Batch 20 snapshot persistence closure

See [PR37-011 evidence](TRANSACTION_CLOSURES_BATCH_20.md). 7/7 isolated checks (five new, two rerun); fifteen local closures total, formal acceptance pending.

## Batch 21 capability health closure

See [PR37-017 evidence](TRANSACTION_CLOSURES_BATCH_21.md). 7/7 isolated checks (six new, one rerun), five adverse subcases reproduced and corrected; sixteen local closures total, formal acceptance pending.

## Batch 22 inventory and topology closures

See [PR37-004 and PR37-006 evidence](TRANSACTION_CLOSURES_BATCH_22.md). 13/13 isolated checks (eight new, five rerun); eighteen local closures total, formal acceptance pending.

## Batch 23 diagnostic fixture isolation closure

See [PR37-026 evidence](TRANSACTION_CLOSURES_BATCH_23.md). 9/9 isolated checks (seven new, two rerun); nineteen local closures total, formal acceptance pending.

## Batch 24 local boot readiness closure

See [PR37-009 evidence](TRANSACTION_CLOSURES_BATCH_24.md). 9/9 isolated checks (six new, three rerun); twenty local closures total, formal acceptance pending.


## PR37-286 — Calendar capability inventory (single-transaction closure)

Original workstream 6 acceptance: distinguish implemented and placeholder capabilities; inventory actual operations and supported boundaries; unavailable calendar write held; no fabricated event. The native CalendarStore state now includes a revisioned inventory of the two existing read operations, seven existing local write/review operations, and three explicitly unavailable external operations. It describes existing authority boundaries but never asserts a grant. The actual Calendar Node renders that inventory. Missing, incompatible, duplicate, falsely authorized or stale inventory holds the existing UI write requests, even if a handler is invoked directly; stale/nonpending candidate review is also held. Existing native authorization and request routes are unchanged. Actual fixture store confirms empty state stays empty, candidate remains separate until explicit review, and the inventory lists existing methods only. The runtime GET handler returns the store state directly; reviewed exact server source `4cf40e34368b3611a06edc879b6f09829e5d89e3`. No external calendar or invitation delivery is offered.

Acceptance: 12 new local checks (4 actual CalendarStore tests and 8 exact Calendar Node entrypoint tests with synthetic transport/DOM); 20 prior regression methods rerun (4 store, 16 scope renderer); 32/32 passed. A real synthetic store payload was passed into the actual JS entrypoint fixture; no network or process effects from Python tests, no external requests from JS. Source pins: store `4fe8471baa2bcd388b2136e2deb2a2b04867d75c`, JS `407611ffc25ceecf5ba25c9584f8d7d9629b5c1d`, HTML `6e934da6122a73a3d964a8ceb6e5b351eee8cd5f`, native fixture `d20031f037bcf065e7880f528363e9fd4fc358b0`, client fixture `f9905915a30c1375221e3e6b6bd20531f60d38ae`. Parent `68e26a9a373ad8e0e5d5c60f532c2ac8b0689d39`. Local implementation and declared acceptance complete; actual owner-authenticated browser/host acceptance remains, formal VERIFIED not claimed. No new authority, credentials, actual runtime, or production changes.

 
## PR37-373 — Database contention (single-transaction closure)

Original workstream 8 acceptance: bounded SQLite lock timeout, contention telemetry and typed error handling; a competing writer yields a bounded wait without losing committed records. The shared actual SQLite helper now caps connection and busy timeouts to 30 seconds, rejects invalid settings before opening, closes failed setup connections without retry, and validates the upper cap. Native read-only health checks use a 500 ms default wait per lock, report typed SQLite BUSY/LOCKED result (no raw exception detail), wait setting, elapsed inspection time, zero application retries and explicit write-lock-unchecked state. Unavailable health is not no contention. A WAL read succeeding during a competing write does not assert writable availability. The existing native storage-health aggregation calls this exact helper and returns individual reports (unchanged server source `4cf40e34368b3611a06edc879b6f09829e5d89e3`). Per-lock budget is not a global execution deadline; aggregate policy-drift classification and host acceptance remain separate.

Acceptance: seven new methods, thirteen prior store/integrity regressions rerun, 20/20. Actual two-connection disposable WAL fixture holds a competing writer with 25 ms lock budget, then verifies the previously committed record and successful first writer persist; explicit later manual write succeeds. Exclusive rollback-journal writer causes typed read-health contention, no retry, and original committed row remains on rollback. No real user store, network or process events. Tests cover default/capped timeout, invalid input with no file creation, setup cleanup, WAL read while write active, and unknown missing state. Source `2fea2184df9408ee73e1e398c37d303d16730f33`, fixture `96baf4e5c868dac84b38581621a0f4989434a268`; parent `e04b8b283f50e198929446fd0765f0c5627e669b`. Local declared shared-helper acceptance complete; actual host and all native callers remain formal gates. No forced writes, automatic retries, restore, or operational authority added.

 
## PR37-457 — Measured index optimization (single-transaction closure)

Original workstream 10 acceptance: demonstrate an index benefit, historical migration compatibility and write cost. The calendar timeline orders non-superseded events by person, start time, then event ID. Its prior index on person/start/status required a temporary B-tree for the tie-break. Added only the matching partial active-timeline index in the actual additive CalendarStore schema; existing general-purpose index, source uniqueness, SQL filtering and ordering remain unchanged. The historical disposable schema (new index absent) reopened normally, added the index exactly once, preserved every original row and FK integrity, and returned identical deterministic results via the actual timeline method.

On identical seeded 2,400-row fixtures, with 200 results, the actual query plan changes from index + temporary sort to the new index with no temporary sort. SQLite VM instructions: 13,339 before, 5,488 after (58.9% reduction); 80 appended inserts: 5,998 before, 6,636 after (10.6% increase); allocated pages after insert: 218 before, 246 after. These are local operation counts, not claimed wall-clock speed or live host performance. 11/11 local checks (3 new, 8 prior CalendarStore regressions rerun), zero socket/process events; tests hold result parity, index re-open/idempotence, actual row counts and integrity, measured work and write overhead. Exact source `d6215e2c5fec906d403186673d22dad5249fae79`, fixture `c748b9911b3fe031bf52c5e1a0cd39d6794b8e0b`; parent `3d10ab634e71c471410afbd0b1d36eccee4c0465`. Declared measured local index implementation complete; broader production query profile, native host performance and owner acceptance remain pending. No live-data migration, deployment or CI.

 
## PR37-460 — Connection management (single-transaction closure)

Original workstream 10 acceptance: bound lifetime/count and cleanup, expose contention telemetry; stress concurrent tasks and injected failures, open connections return to baseline. CalendarStore's native implementation used SQLite transaction context managers without explicitly closing the handles. Added a calendar-instance managed connection context that commits/rolls back and closes on every exit, caps concurrent managed connections at eight, waits at most 500 ms for a slot and records active/peak/capacity denial counts. Every owned store path and the shared ingest-candidate callback now use the managed context; selected timeline reads reuse the state connection to avoid nested admission. Existing manual raw connect helper remains caller-owned; global/other store connection counts are not claimed. Native current calendar state includes scoped diagnostics without new authority.

16/16 actual synthetic store checks (five new, eleven prior regression reruns). Repeated 20 state reads with all captured handles closed and baseline active zero; eight concurrent connections held, ninth denied within the fixture time bound, then all release and normal state reopens. Injected opening failure returns slot and invalid participant transaction rolls back without event creation; real shared ingest fixture register/reject returns all handles to closed and zero events. Zero forbidden socket/process events. Exact source `ac94767f6e80e81d5a210f23f1893cdd14cc0b6d`, fixture `843d1434b33fcebe45de46523e15587c6e5ccb39`; reviewed parent `9f34c782fd70708cabca123aa97652c911652441`. Declared local CalendarStore managed-connection implementation complete; broader native stores, real host/global concurrency and owner acceptance remain separate. No process runner, global scheduler or external operations added.

 
## PR37-392 — Diagnostic redaction (single-transaction closure)

Original workstream 8 acceptance: synthetic secrets and protected payload absent from diagnostic output; structured reason codes, bounded redacted diagnostics and output hashing. Actual shared SQLite health response now uses a fixed redacted path, exact numeric table count with at most 100 fixed redacted markers (legacy list shape), fixed integrity result, bounded one-result quick check, fixed typed error and contention labels, and SHA-256 of the emitted redacted JSON (not source contents/authenticity). Native storage health report already calls the function and returns individual store reports; unchanged server source `4cf40e34368b3611a06edc879b6f09829e5d89e3`. No raw table names, file paths, row contents, or underlying errors are emitted. No authority or access expansion.

18/18 checks (6 new and 12 prior integrity/contention fixtures rerun), zero forbidden socket/process events. Actual fixtures verify private pathname/table/row payload absent; real malformed FK error contains synthetic marker, redacted output omits it; injected raw SQLite error and observed quick-check diagnostic redacted, held; missing/OS error paths and table marker limit, exact counts, report hash recomputed. The initial CHECK-constraint quick-check test showed this SQLite version can omit expression checks on readonly connection; raw diagnostic observed in a fixture was injected at result boundary to test redaction, not represented as a real readonly integrity rejection. This is a separate integrity coverage gap, not redaction failure. Source `ac17a7c949da6962e4809f932a841c9b0286f9a3`, fixture `3b76420f05306e1c35e62555b9409fb792d7d16c`; parent `1fefe059d3e75c752f884d58eb32c486d8911fbf`. Declared shared-storage diagnostic redaction complete; other runners/diagnostics, actual host acceptance and comprehensive integrity remain pending. Neither trace data nor active stores accessed.

 
## PR37-456 — Database query profiling (single-transaction closure)

Original workstream 10 acceptance: representative query plans, row counts, timing and measured bottlenecks; compare same seeded query set before/after optimization. The actual CalendarStore timeline and state now share the fixed query builder. A runnable manual synthetic-only profiler uses that query plan and instruments the actual timeline method on one disposable seeded database before and after the reviewed partial index. It counts native SELECTs and SQLite VM instructions, measures instrumented elapsed time, hashes ordered synthetic identifiers for parity, reports SQLite and fixture-recipe revisions, and explicitly labels synthetic evidence as not live acceptance. It accepts bounded fixture size/limit only; no arbitrary SQL, database path, live data or external access.

    python -m services.calendar.msc_calendar_profile --events 2400 --limit 200

Actual module invocation: 2,400 seeded events / 200 results, exact ordered result digest parity, old root plan requires temporary B-tree and candidate uses active timeline index. Native full timeline VM instructions 20,745→12,894; native SELECT count remains 601 (one root + three per returned event), explicitly identifies remaining N+1 query amplification, not optimized by this transaction. Instrumented timing is reported but not a live wall-clock benefit claim. Oversized fixture denied (exit 2). 19/19 local checks (3 new, 16 prior CalendarStore regressions rerun), zero forbidden socket/process events. Source `10edb172705c4ebe70cc006797f102c3024ef6bc`, profiler `62a11382d721d88db20425f1b80efb39e752988c`, tests `22ed68a3ec54740d8d5bbf247446d2463829d3d8`; parent `4a5c714a86b83d10f9fd49aa9fce7a579d415303`. Declared local runnable profiling complete; deployed/wider DB workloads and host acceptance remain formal gates.

 
## PR37-393 — Live/synthetic evidence labels (single-transaction closure)

Original workstream 8 acceptance: typed evidence class, environment/workload/revision and explicit acceptance status; fixture must not satisfy live-host requirement. The actual calendar profiler, backup verifier receipts and native shared SQLite health reports now use fixed typed local evidence labels (synthetic fixture, supplied snapshot, unattested local observation). Each includes fixed environment/workload/revision and an explicit host gate held result. The local classifier cannot mint a live-host assertion; unknown sources, a forged class, changed acceptance status, bool/integer substitution and false grant claims are invalid and held. Actual backup/store verification success is not confused with host acceptance; existing backup prepare manifest bytes remain unchanged. The shared SQLite diagnostic digest covers the redacted label and held host gate. No independent live-host authority provider is implemented or implied.

37/37 checks (4 new, 33 prior profile/diagnostic/backup regression methods rerun); actual profiler module invocation on synthetic fixture returns exact parity and held host gate; actual temporary native health response, missing store and backup verify held receipt likewise remain local. Adverse mutated label cases reject. Zero forbidden socket/process events. Sources `2544af7067d45f09932ccb3482084a85bf76365d` labels, `5e641efbbae301deb2ed030f713843bcdb2e6b05` profiler, `0594cfa9e7f1600de50129ac159874b8eddf679e` SQLite, `d5bbb224b2e0253fc64df06ebe624b2b28eef312` backup CLI, `8967975f1d1b91d6aa16fb4cc4173aee0ea9bc4b` tests; parent `78b08345a4af3b72055229c45db0d2c47cc2e75c`. Local evidence classification and fail-closed gate on these actual receipt entrypoints complete; independent real-host evidence, additional native/runner sources and formal owner acceptance remain pending. No actual deployed inspection or new authority.

 
## PR37-489 — Benchmark reproducibility (single-transaction closure)

Original workstream 10 acceptance: pin workload seed, revision, environment, commands, duration and bounded artifacts; independent repeat comparable within recorded variance. The actual manual calendar profiling command now supports `--repeat` (1–5 fresh synthetic fixtures) and an independently recorded `--expected-manifest-sha256`. Its canonical manifest pins the fixed deterministic fixture recipe, bounds, installed source byte hashes (five fixed modules), Python/SQLite/system/machine and exact command. It explicitly does not attest a Git commit. The expected manifest pin is checked before fixture creation, changed inputs/source/toolchain hold. Multi-run stable plan, row digest, SELECT count and VM instruction parity checked exactly, instrumented elapsed min/max disclosed, single-sample isn't marked comparable. Output is bounded; no live data, arbitrary SQL/source path or host authority.

Example: `python -m services.calendar.msc_calendar_profile --events 60 --limit 10 --repeat 2`; review and record manifest digest independently, repeat with `--expected-manifest-sha256 DIGEST`. Two separate actual module invocations with independently retained first digest yielded status "comparable", two fixture runs, matching digest `16da1c6ea47228e0752e238f618357c8c4719f5fb77ae7162142d0631e44025a` on the reviewed installed sources/toolchain. The manifest's exact installed source hashes, not an asserted deployed commit, bind the run. 12/12 checks (5 new, 7 prior regression reruns), wrong pin/change workload held before fixture, differing stable metrics held, bounds, single-sample honesty, timing variance range. Zero forbidden socket/process events. Source `b415abecedd752a0bb73ade9a0a499fe112bad72`, fixture `e3e135564d769adb6559a2d2d79b208dfebea204`; parent `6ec95b71b43ac3ddfad581df78ca19ca03c4da51`. Declared local reproducible profiler acceptance complete; wider benchmark suite, independently validated deployed revision and formal host acceptance remain pending.

 
## PR37-386 — Isolated restore drill (single-transaction closure)

Original workstream 8 acceptance: restore a fixture into a separate target, verify data and invariants, no change to active state, explicit promotion boundary. The earlier batch 32 memory-only rehearsal remains available for supplied archives; now a separate manual command runs the full persistent *synthetic fixture* restore in a fresh private temporary directory. It constructs a known SQLite fixture and archive, reviews the exact fixture archive and manifest bytes and source integrity, runs SQLite backup into an exclusively created separate persistent target, then independently reopens both files read-only and compares all known fixture rows, complete schema and user/application version, and verifies destination structural/FK integrity. Source archive, manifest and original bytes remain unchanged. First actual persistent backup copy had physical header differences beyond schema cookie; physical equality is explicitly false and not excused or used as generic owner-data parity. Complete known fixture logical parity and structural invariants are verified separately. Command accepts no source, arbitrary archive or target arguments, cleans its private fixture directory, never supports persistent owner restore or promotion, evidence class synthetic and host gate held.

    python -m services.backups.msc_fixture_restore_drill

Actual module invocation passed with separate persistent fixture, source preserved, row/schema metadata parity and destination integrity. 33/33 local checks (5 new, 28 prior backup/evidence rerun), zero forbidden socket/process events. Actual destination mutation in fixture with structurally valid DB is held by row parity, pre-existing fixture target refuses overwrite, archive verification failure denies target, unsupported argument rejected before fixture. Source `09e6ab245878d9aba1286adf636b671ced6f60a2`, evidence labels `b1d4267f0efbae7099c88392ac90bfa50a12afde`, tests `00b31d0a27c1967c1852379a127874a9a505817a`; parent `9befa3abe2a018086063a670545cffe5b88ec965`. Declared local isolated synthetic persistent target drill complete, real owner backup/target, promotion, deployed host acceptance remain explicitly separate. No actual user data or server restore.

 
## PR37-439 — Audit integrity checks (single-transaction closure)

Original workstream 9 acceptance: detect altered/missing audit receipt, append corrections/supersession rather than rewrite or reconstruct fake history. Actual CalendarStore audit append now writes a chained receipt over its exact row and previous digest with a checkpoint in the same SQLite transaction. Existing correction/supersession operations append their original distinct audit events; prior receipts are unchanged. An additive schema migration creates receipts/checkpoint without retroactive claims for historical rows. Missing prior receipt/checkpoint discontinuity holds further append so the ordinary caller transaction rolls back. The actual calendar state includes bounded read-only audit consistency review under one snapshot, explicitly counts historical unbound rows and supports an independently retained expected head through the store review method. Unavailable/altered/missing/orphaned receipt, invalid pin, checkpoint mismatch or excess review budget hold. A verified digest match is not historical authenticity: the unkeyed local chain/checkpoint alone cannot protect against wholesale coordinated tampering, and no independent pin custody or host authorization is asserted.

22/22 actual synthetic store checks (6 new, 16 prior regression reruns), zero forbidden socket/process events. Correction adds two receipts and preserves previous exact receipt rows; old head pin held, new independently retained head matched. Altered audit payload held in actual state; missing last receipt holds review and prevents new event commit; complete receipt deletion with retained checkpoint held; historical unbound row remains explicitly unbound after additive schema reopen; review budget and invalid pin held. Source `82820de549b909c290082eef88e6949d26136948`, tests `a76921841dd31ae8dd4e8f86fc4ffc55a355e6b0`; parent `7cd43c35c7e6cdbd1e2a38473c55d078a31decfc`. Declared local CalendarStore receipt integrity and correction evidence complete; actual deployed independent head custody, historic authenticity, other audit surfaces and formal acceptance remain pending. No reconstruction, active store, service, permission or externally signed claim.

 
## PR37-459 — Pagination scalability (single-transaction closure)

Original workstream 10 acceptance: stable bounded ordering under concurrent insert/delete, deterministic tie-break and revision semantics. Actual existing read-only Master inspection supports opt-in `snapshot_pages=1..10` paired with existing lane and page limit. The total distinct returned rows are still capped at the existing 100 per request. All pages are traversed by internal fixed keyset in one SQLite read snapshot with timestamp descending/id ascending tie-break (or route ascending), fixed redacted projection only. The internal cursor, row IDs, timestamps, private values and arbitrary SQL are never emitted. No cross-request snapshot/continuation is asserted; incomplete bounded scope is reported explicitly rather than offering a false continuation. Legacy offset behavior and authorization are unchanged. Exact existing server native GET route calls the helper directly, reviewed source `496cf48dabbf7234a88f02d12462665d04e05434`.

13/13 local checks (6 new, 7 prior local regressions rerun), zero forbidden socket/process events. Actual two-connection disposable WAL fixture inserts and deletes after first keyset page; same read snapshot preserves the exact earlier ordered results/total while subsequent read sees changed inventory. All five lanes match legacy fixed projection without identifiers, including equal-time tie-break and single route key. Incomplete/empty scope and invalid duplicate/offset/budget inputs tested. Exact source `1f2d51184debf4eb93e2d9558bfe9329905b2033`, test `384fc4fbbe8de85beeadb2347a316424e5412cfc`; parent `48a2dcd41455df1431ddd6e07c74168264cfecd9`. Declared bounded one-snapshot inspection pagination complete; cross-request continuity deliberately not offered, broader pagination/native host and owner acceptance remain pending. No real runtime, data, permission expansion or CI.

 
## PR37-035 — Inspection endpoint boundaries (single-transaction closure)

Original workstream 1 base API acceptance: bounded redacted status independent of refresh/mutation; repeated GET under stale state leaves source unchanged. The earlier partial evidence proved five-lane local projection but not the native read-only guard. The actual base `db()` inspection connection now explicitly confirms query-only policy and closes any failed setup before holding the request. Four new tests execute the exact base `api`, `db`, `q` and `write` definitions from the reviewed source via AST-only fixture, without importing/initializing the application or invoking other native routes. Real disposable DB repeated legacy-pagination and snapshot GET preserves exact bytes, no dispatch to refresh, POST and malformed query denied, missing file remains absent, deliberate accidental write inside the guarded test wrapper returns fixed 503 source unchanged, token resets, failed query-only setup releases the connection. Previous read-only projection, keyset snapshot and quarantine checks rerun. 17/17 selected checks (4 new, 13 prior), zero forbidden socket/process events. Source `c5d8548996fe0832858ad68a4157886c54c9376f` and new fixture `02ea91d42740d2fcce9df7a75ed5dbb8e1804ba2`, parent `77b43008d669db6a9e9c36871acc94cd204eebed`. This completes declared local base inspection and guard acceptance without actual server startup/network; all other legacy/detail/derived routes, authenticated HTTP/host formal acceptance remain open. Prior partial evidence preserved, no authorization changes.

 
## PR37-037 — Corruption detection (single-transaction closure)

Original workstream 1 acceptance: malformed persisted data logically quarantined before use; unaffected scope remains available; read-only repair preview without fake history. Earlier partial evidence covered strict object parsing, per-record validation and bounded quarantine preview. The actual base selected-health native read previously validated the run's internal summary arithmetic but could present a validated parent when rows were missing, malformed or truncated. It now uses one explicit read-only snapshot, deterministic latest-run selection and bounded checks; invalid parent or any malformed selected check holds the parent, partial scope cannot certify it, and a complete validated check count must match declared summary counts before reporting summary integrity verified. Unaffected individually validated checks remain visible; invalid checks retain fixed redacted quarantine markers; no repair/sync, historical backfill or invented summary.

15/15 actual fixture checks (6 new, 9 prior strict parsing/projection/preview methods rerun), zero forbidden socket/process events. Exact native latest_health function AST-isolated without runtime import, using actual disposable SQLite: matching counts pass unchanged; missing actual check holds internally valid parent; malformed check held/redacted with unaffected validated check; limited scope explicitly partial; malformed/no latest run, invalid limits and absent DB held/no creation. Source `1bdcefe163882848b9a720e02ba0485573b869bc`, fixture `80199e18c6e17c299c494714b81b2049ce5e7744`; parent `2f828d468c88458455ea3ec9f55b5848f48483ab`. Declared local native record-read isolation and preview acceptance complete; native sync/proxy, deployed history, whole DB/other stores and formal host acceptance remain separately pending. No native sync/recovery execution or expanded authority.

 
## PR37-454 — Event volume baseline (single-transaction closure)

Original workstream 10 acceptance: measure unique logical events, occurrences, retained bytes and duplicate amplification; replay same workload and prove unique effects stay stable. New manual synthetic-only CalendarStore volume command creates a fresh disposable fixture, repeats bounded identical events using actual native store operation and existing source identity, compares actual persisted event count and recorded audit effect count after each pass, reports duplicate occurrences/ratio, occurrences per observed unique effect and retained DB/sidecar bytes. Audit receipt consistency checked, fixed synthetic evidence label and held host acceptance. No external calendar, user data, supplied DB, or execution workflow.

    python -m services.calendar.msc_calendar_event_volume --unique 50 --passes 3

Actual module invocation: 150 occurrences, 100 duplicates (66.7%), 50 unique records and 50 recorded effects after each of the three passes, 196,608 retained fixture DB bytes at each observation (logical file sizes, not physical disk traffic). Three occurrences per unique effect, audit consistency passed. 14/14 checks (4 new, 10 prior native store/audit receipt reruns), zero forbidden socket/process events. Invalid workload held before fixture creation, deliberately inconsistent duplicate observation held even if stored count stable, actual bounded CLI receipt and replay parity. Sources `ce4a652da72630ae0b68f17190fc6247f787182a`, evidence labels `7e1f1eb159b4615d8a162b601a15aa35c28e58d9`, tests `d24c5e1bd79525e7addb439e690c3f3ab5b8dae7`; parent `f11db31cf1b7c43014e28b0af5243a059b6bfbb7`. Declared calendar synthetic event-volume baseline locally complete; wider event fabric and real host/load acceptance pending.

 
## PR37-464 — Long-run leak detection (single-transaction closure)

Original workstream 10 acceptance: repeated bounded cycles tracking steady-state RSS, handles, threads and connections; measure slope and final release without asserting zero leaks. The new manual Linux-only fixture probe runs actual CalendarStore selected timeline reads, no-match reads, and repeated deliberately invalid fixture limit reads which fail after managed connection acquisition. A fixed synthetic 240-event fixture is created in a new private temporary directory; 100 warm-up cycles precede 300–6000 measured cycles (100-cycle sampling interval). Current process RSS and thread counts are collected from /proc/self/status, and handle counts through /proc/self/fd (the measurement itself may include a transient directory handle). Managed-instance connection counts are observed at each sample. Exact stable result digest within the fixture, expected failure count, final handle/thread/connection release and steady-state least-squares RSS slope/range are reported; unavailable metrics or resource-count drift are explicitly held. No claim of zero leaks or host acceptance.

    python -m services.calendar.msc_calendar_leak_probe --cycles 6000

Actual separate command returned measured: 6000 measured cycles, 100 warm-up, 610/610 expected failed reads, stable read results, 61 RSS samples (range 4096 bytes, slope about 0.994 bytes/cycle, 7.67 seconds in this observed fixture). Before/after process FD count 4/4, thread count 1/1, managed connections 0 at all sample endpoints. This bounded observation is not evidence of zero leak or long-duration deployed operation; no threshold was invented. 14/14 selected fixture methods (5 new, 9 prior connection and event volume reruns), zero forbidden socket/process events. Invalid workload, unavailable metrics, synthetic handle/thread growth and nonzero exit on missing metrics tested. Exact source `8e6a4402556c26179f638ad72c58ee94e4165f4c`, label `4674479b50daf0e79dabe05bb502efaad01ccfe9`, test `da4a0902cdd8e9d5cf5f9460211f4bbe1e0a79ac`; parent `a07dbd8d107819bcaf4ed83c83253f69bb7c85f6`. Declared bounded local leak measurement complete; wider workloads, longer actual observations, platform/host acceptance pending.

 
## PR37-463 — Allocation profiling (single-transaction closure)

Original workstream 10 acceptance: peak RSS measured on fixed workload; identify copied payloads and reduce measured redundant retention without changing output. Actual native CalendarStore timeline now iterates the bounded result cursor rather than retaining all raw rows and their undecoded metadata until the projection completes. Existing fixed query, scope, limit, ordering, decoded detail and connection cleanup remain unchanged. The new manual Linux fixture command holds the exact prior fetchall implementation only as a comparator, creates its own deterministic 1600-row synthetic data store (6607 metadata bytes/row), measures Python traced peak and current allocation during the actual timeline call, and records process-lifetime peak RSS before and after that call. A length-framed digest covers every full ordered returned row; no supplied paths or external services.

    python -m services.calendar.msc_calendar_allocation_profile --mode baseline --rows 1600
    python -m services.calendar.msc_calendar_allocation_profile --mode candidate --rows 1600

Two pairs of independent process invocations: identical complete output digest `5aa69598bb1900055dfc2889d80b10bdde18b163602f21f2ea2c61d1150212d2` and all 1600 rows; traced peak 32,344,674 -> 21,290,970 bytes (-34.2%) in both pairs. Actual process lifetime peak RSS 73,244,672 -> 61,624,320 bytes (-15.9%) and 73,105,408 -> 61,624,320 (-15.7%). RSS includes recipe setup and allocation instrumentation; these are measured local synthetic observations, not uninstrumented deployed claims. 20/20 actual fixture checks (5 new and 15 prior timeline/profile/index/connection tests), zero forbidden socket/process events. Complete ordered projection parity and allocation reduction, bad fixture budget, cleanup after failed measurement, tracing ownership, unavailable RSS and held host gate. Actual native source `90103f4e54f0bf8e30c5a01e2dd7d3480d90ebc5`, profiler `3fb02beb1aa6e5f202a6eeb21be840876470b321`, label `f9f68866cede95ecfdeb222a877c3e7d15a8ff98`, test `b334248d328b08915bab7ad59733e5ed07cc9c12`; parent `bf3f105841666fa1f9d23e3547b0b4999a4ab09d`. Declared local fixed calendar workload allocation optimization complete, broader workload/deployed host acceptance pending.

 
## PR37-039 — Topology Control Center (single-transaction closure)

Original workstream 1 acceptance: display health, last observation, source revision, age and blocked reasons; simulated stale probe must never render as current. Prior partial repaired isolated renderer/expiry tests. Actual native projection now rejects purported current observation with non-finite/malformed age/TTL, missing or non-string revision, and invalid/naive timestamp, holding health/reachability and clearing untrusted metadata with explicit reason. Existing native read-only topology route remains unchanged. Actual dashboard topology refresh is separately testable with existing single fixed GET and refresh epoch. Current age updates visible labels without replacing details or requesting more data; expiry or invalid monotonic observation holds health, preserves expanded detail, and stale/pending reachability is unknown. Invalid dependency/concern scope is held, missing reason not falsely reported as none. Native current health still requires fixed native source and typed valid metadata; fixture inputs are never native peer evidence.

30/30 selected local checks: 5 new JS actual renderer/load/tick methods with synthetic DOM/requests, 2 new Python native projection methods, 23 preceding methods (12 JS + 11 Python) rerun. Zero forbidden socket/process events in Python; JS uses only fixture responses, no real fetch, browser or timers. Verified age advances 1s to 3s without DOM rebuild or additional read, expiry demotes while preserving expansion, old slow reply cannot replace newer unavailable state, request delay counted conservatively, orphan edge/duplicate concerns/naive timestamp held, invalid native metadata clears output and permits strict JSON serialization. Previous escaping regression now checks an actual two-node graph and precise age span rather than accepting an orphan edge. Source `0e506519ac89f4695b6fb223e75953ee69295c68`, native projection `bceeeee08b5228a2ff6d1658029f193324dd4db8`, JS test `61eaa3a0efb202584a368f4f5a84781debbd2e80`, Python test `c8e5fa0d8194a95ea681d86fe40f895d8646e602`; parent `9dcb5a9cd99b543fc2086ba4b5bce12e7dc58590`. Declared local topology display and native metadata acceptance complete; browser/native authenticated peer observations, distributed monitoring and formal host acceptance remain separately pending. Earlier partial evidence preserved.

 
## PR37-430 — Resource/input validation (single-transaction closure)

Original workstream 9 acceptance: oversize, recursive and malformed input rejected before excessive allocation, field/depth and processing bounds. Actual backup byte-review and manual archive verification implement a fixed-schema structural admission pass before JSON decoding. Manifest bytes remain capped at 65,536, the scan performs at most one iteration per admitted byte with constant auxiliary state, object depth is capped at three (inner) or four (outer), field counts at 386/392 respectively, and arrays are absent from both schemas. Quoted/escaped delimiters are ignored by structural scanning; strict parsing, canonical encoding and duplicate checks still apply. Supplied store inventory count is checked before constructing a comparison set. Actual verify CLI now checks independent manifest size/pin/shape/selected profile/root/inventory/declared byte budget before any archive open/decompression; exact generated byte comparison and subsequent source integrity validation remain mandatory. Nothing authorizes restore or automatically acts on host state.

39/39 selected tests (5 new, 34 prior archive and manifest fixture reruns), zero forbidden socket/process events. Proved bounded oversized/structural rejection before decoder, maximum legitimate 128-store inventory acceptance, quoted delimiters handled, actual CLI invalid pinned manifest/independent pin/declared byte budget held before archive read/decompression, source archive/manifest bytes unchanged; valid complete CLI still succeeds. A separate maximum 65,536-byte synthetic scanner-only observation took 1,335,735 ns with 92 bytes traced auxiliary peak; bounded iteration is the deterministic budget, timing is not a hard wall-clock guarantee. Actual native byte reviewer source `a1a9da70ea579cc599c0eff15d636143e718b6dc`, actual CLI `9281d32e2ccd0ff5265834946ee9a3d816625872`, tests `e60bc83caf6ecedeb7d19ed55e2b7ae349a30cea`; parent `e776a5467e3271a6691f367e4550c6b9968df34c`. Declared local backup manifest admission complete; broader request, archive decompression and native deployed input limits/formal acceptance remain separate. No actual owner archive or service was touched.

 
## PR37-455 — Queue age/throughput baseline (single-transaction closure)

Original workstream 10 acceptance: arrivals, completion, held/oldest age per subsystem; reconcile with actual bounded inventory and distinguish unknown source. Existing native CalendarStore state now includes a fixed one-hour candidate review-queue baseline using its existing selected person scope and same SQLite read snapshot. Counts arrival and terminal review decisions separately, uses receipt status/timestamp comparison rather than interpreting event delivery as completion, returns pending review count, oldest pending age and three age buckets. Timestamps must be timezone-aware and internally consistent; missing/mismatching/duplicate review receipts, future/naive time or bounded scope overflow hold the whole metric set rather than manufacturing zero. No IDs, titles, review text, or other private data are added. Both candidate rows and joined scoped review rows cap observation at 1000 (limit-plus-one; not a wall-time/DB-scan guarantee). Actual sample observation includes UTC timestamp; no claim of live host freshness beyond the scoped local observation. Other ingest queue source explicitly not measured, no external delivery inferred. Actual native Calendar state route calls unchanged store state method.

18/18 local checks (5 new, 13 prior calendar store/capability/connection reruns), zero forbidden socket/process events. Actual disposable store created two pending rows (one 26 hours old, one 30 mins old), one terminal rejected decision receipt within hour and an unrelated person row. Selected scope returned two pending, one arrival, one review completion/h, oldest 93,600 seconds, expected age bins; unscoped existing inventory returned two arrivals. Empty observed zero distinct from missing terminal receipt and over-budget unknown, future/naive clock held, repeated read preserved original rows and did not expose fixture identity or title. Code actual store `6f3f75773b32073ddc6d3015858438fd4240b08a`, metric helper `97fd3cc48b9b6cdfc9ba8c851ea066c6c557ba9f`, tests `28144b7d2342451be0bba36c787e1fb1d12e9d98`; parent `9290b37aae7ebef4206f73dca959f9e34e11b4f5`. Declared Calendar candidate subsystem baseline locally complete; broader subsystem inventory, ingest queue, actual load and host formal acceptance pending. No queue mutation or worker scheduling.

 
## PR37-432 — Unsafe imported content (single-transaction closure)

Original workstream 9 acceptance: treat archive members and embedded instructions as data, never execution; malformed content produces no execution effect. Actual manual backup verifier opens only exact selected ordinary regular non-sparse store members as bytes; special selected member representations hold before content open. Unselected regular, executable-looking or nonregular members are never opened or followed, and no extraction to disk or command execution is supported. Verified receipt now explicitly reports selected/ignored counts and data-only handling, without changing the independently pinned manifest format or claiming authenticity/restore. Imported SQLite snapshots explicitly verify trusted_schema=OFF and query_only=ON before integrity or memory-copy reads; failed policy holds before review. The synthetic persistent restore fixture caller accepts the added typed archive evidence without changing its separate target behavior.

39/39 selected local checks (5 new, 34 prior backup/restore/budget methods), zero forbidden socket/process events. Actual disposable archive with unselected inert instruction text, link and folder opened exactly the selected store in prepare and verify, never invoked extraction to disk, left original archive unchanged and produced only selected manifest; selected nonordinary representation denied before any member read. Actual memory database read policy verified and attempted ordinary fixture write denied; injected missing/readback policy held without integrity claim. Code `24280afda00074549bf5511ff224c23863f17d5e`, synthetic restore caller `36a4822422a27b668d8011522efba7dbfa03c3cc`, tests `677951a00e35cea54b604b701a6cec505f666842`; parent `3952aefa966ccc0ae0ebf0d292b11bf277aaf01f`. Declared local selected backup data-only path complete; broader import surfaces, actual owner archives and formal deployed host acceptance remain pending.

 
## PR37-493 — Historical migration test (single-transaction closure)

Original workstream 10 acceptance: historical persisted fixture IDs/counts preserved across candidate migration and old/new restart comparison, distinguish rollback-write proof. Manual synthetic-only fixture pins exact historical PR36 deploy-approved repository revision `59ccc9bd2dc95b047fd9920a02eaf55dd5d77861`, historical server Git blob `b0ab3cfe293783d744b3573aa2b85bad5581e3eb`, and extracted literal base DDL plus final newline SHA256 `0f99c9017d6d11384c96efeb1c1db8e5a2f15b9b1518f44c892f44188863435b`. Historical server module is not executed. Fixture seeds two fixed synthetic records in each of the 13 actual historical tables, preserves original separate source, previews exact source bytes with existing preflight, applies actual registered migrations on freshly copied disposable candidate, independently reopens it read-only and checks complete original table schema and rows. Reapply after reopen must preserve five migration receipts and schema version with zero new migrations. Separately reopen historical source read-only and verify original physical bytes and logical projection remain exact. No actual runtime restart, old/new container images, rollback-write proof or owner state claim.

    python -m services.system.msc_historical_migration_fixture

Actual module passed: 26 historical rows in 13 tables; original, migrated, reopened complete ordered projection digest `ff0baa1f4defc2643d9a0a82d995bf9be86a4a9bc07131c4eba0044ce1ef8add`; five registered migrations, zero newly applied on reopen, stable checkpoints and schema version, old source bytes preserved, integrity/FK checks passed. 25/25 selected checks (5 new, 20 prior migration/preflight/storage reruns), zero forbidden socket/process events. Wrong pinned historical DDL held before fixture, preflight denial prevented migration, deliberate logically altered candidate despite structural integrity held, explicit no supplied target. DDL Git blob `4cadb7ead83d8239081adf76c87c776fc710ffea`, command `3765ae1f1191883d7f262e697375bacf3bbc4241`, label `e0916ba13444981bc2989077ea3d71382dcadba1`, test `8a7b3cdd85fae8a1e4c93c012429144dd0cefcae`; parent `313177ff4ce7411c12f6e3979694ca7a48e26bca`. Declared historical base storage fixture migration/reopen locally complete; actual container and runtime restart, real owner historical data and rollback-write acceptance pending.

 
## PR37-382 — Migration preflight (single-transaction closure)

Original workstream 8 acceptance: read-only historical schema inventory and ordered migration prerequisites; missing historical columns/indexes fail explicitly or migrate safely. Earlier offline pinned snapshot reviewer and CLI remain available. Actual native startup migration previously committed an empty checkpoint table and sometimes earlier compatible migration steps before encountering an already incompatible later planned table. It now checks all existing planned objects and existing checkpoint/dependency signatures under the existing immediate transaction lock before any checkpoint or DDL writes. Actual prior-column/key/FK compatibility rules remain; missing uncheckpointed tables remain planned creations in native bootstrap, no implicit repair or destructive reset. Existing per-step verification remains, and preflight is not an all-migration atomicity guarantee. Offline counts are still separately provided by the historical snapshot review.

29/29 actual synthetic fixture checks (4 new, 25 prior migration/preflight/storage/historical fixture reruns), zero forbidden socket/process. Incompatible later legacy table with missing FK now rejects before checkpoint creation or earlier migrations, exact original database bytes unchanged with rows intact; prior base checkpoint and rows preserved on later mismatch, wrong later object type denied without writes, valid historical partial schema still adopts all five steps and reopens with intact row. Two historical regressions were tightened to require unchanged bytes/no earlier checkpoint commits instead of allowing empty checkpoint or intermediate revision. Actual native code `8e02a5d78a85f3489d9caaf486cb0bf273efb6b1`, new fixture `b270d9487e4e62c02f835b06836cdfb55784e94c`, revised prior tests `14dcfb5592f56d9108840aabdf9b7ce58c1f074c` and `7f3624541bf0e2c350f84d4b7731f015c270ee36`; parent `fed4526fd778fc031d189856205c944729f3eec7`. Existing partial/functional evidence retained. Declared native planned-schema admission locally complete; actual deployed historical stores, live lock/lease and concurrent multi-step migration/recovery acceptance remain pending.

 
## PR37-385 — Backup integrity (single-transaction closure)

Original workstream 8 acceptance: canonical required-store manifest hashes and failure receipts; tamper/omit required store and restore blocked. Existing independent byte reviewer and manual archive CLI now bind successful supplied-archive verification to an explicit typed receipt containing exact independently pinned archive SHA256, reviewed complete outer manifest SHA256, canonical store-manifest SHA256 and verified store count. No byte receipt is granted before independent pin and exact generated manifest/byte verification. Actual optional local memory-copy path remains separately dependent on SQLite integrity; valid bytes alone do not establish structural integrity, authenticity or restoration authority. Failed structure after valid bytes retains exact byte evidence while holding the larger operation. No actual owner restore or deployment.

54/54 selected fixture checks (5 new, 49 prior backup byte, actual CLI, data-only, input-budget and isolated fixture methods rerun), zero forbidden socket/process events. Successful actual command receipt independently recomputed all three pins, exact selected store count, integrity passed; altered archive bytes, rebuilt archive with old manifest and omitted required store failed/no byte evidence, copy not invoked; exact archive with invalid SQLite bytes retained verified byte receipt but held integrity and refused copy. Source archive preserved. Code `3a50ca34609d7b6dd65bcc2ae5745e0ae75a8962`, test `23ef81f9b294235a07534e13cd8add11fc6ef852`; parent `21a47fce18524fe0e0f4b918e4493eddd04eeaf1`. Earlier partial and manual functional evidence retained; declared local backup byte verification and failed-copy boundary complete, actual owner backup restore admission, deployed runtime and formal host acceptance still separate.
