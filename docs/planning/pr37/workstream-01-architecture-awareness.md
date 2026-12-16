# Workstream 1 — Architecture and system awareness

**PR37-001–PR37-050 · 50 major targets · IMPLEMENTATION STARTED**

Original scope trace: Core reasoning/orchestration; reliability.

Candidate surfaces to inspect: server_runtime.py; server_integrated.py; services/fabric/msc_cognitive_runtime.py; msc_world_model.py; services/system/msc_system_registry.py.

Master AI is the active system-wide intelligence responsible for the entire operational MSC project, not a parallel AI service. Lab AI is the separate sandbox for simulators, experiments and eventual self-building. PR37 includes Master-side Lab discovery, authorized request/response contracts, evidence review and promotion governance only; Lab internal development is out of scope. No unapproved production self-modification, expanded data access, autonomous approval, or weakened PR36 safeguards. Proposed repair targets are not assertions of confirmed defects. Inspect native implementation first; if existing behavior satisfies the criterion, verify and document rather than duplicate it.

| Transaction | Major fix / upgrade | Proposed minimum acceptance criterion | Status |
|---|---|---|---|
| PR37-001 | Runtime ownership map | Trace deployed entrypoints to authoritative owners; no overlapping write authority. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-002 | Canonical runtime context | Version project, principal, run, policy and component revision; reject incomplete context. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-003 | Entrypoint consistency | Supported entrypoints expose equivalent health and decision contracts. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-004 | Actual component inventory | Distinguish configured, implemented, reachable and placeholder capabilities. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-005 | Write ownership arbitration | Conflicting owners hold mutation and produce typed conflict. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-006 | Topology discovery | Map configured dependencies and missing, disabled or unhealthy nodes. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-007 | Capability registry | Revisioned capabilities and permission requirements; unknown capability cannot schedule. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-008 | Compatibility negotiation | Reject incompatible schemas before dispatch. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-009 | Boot readiness state machine | Required stores and dependencies verified before ready; degraded paths identified. | IMPLEMENTED_VALIDATION_PENDING |
| PR37-010 | Lifecycle coordinator | Serialize boot, run, drain and stop; recover interrupted transition. | OPEN |
| PR37-011 | Persistent world model | Restore bounded last committed observations without claiming freshness. | OPEN |
| PR37-012 | Observation freshness | Expire stale evidence for current-state decisions. | OPEN |
| PR37-013 | Fact versus inference | Store observations, hypotheses and declarations separately. | OPEN |
| PR37-014 | Source authority hierarchy | Preserve conflicting evidence and apply documented authority. | OPEN |
| PR37-015 | Cross-service clock integrity | Detect skew; causal order independent of wall time alone. | OPEN |
| PR37-016 | State revision fences | Concurrent change invalidates stale decision or write. | OPEN |
| PR37-017 | Capability health matrix | Report availability, permission, readiness and evidence separately. | OPEN |
| PR37-018 | Degraded-mode mapping | Safe permitted read work continues when write dependencies fail. | OPEN |
| PR37-019 | State subscription checkpoints | Resume from durable cursor; duplicates have no repeated effect. | OPEN |
| PR37-020 | Reconciliation sweep | Bound paged orphan/missing-state detection; scoped repair only. | OPEN |
| PR37-021 | Configuration schema | Reject unknown critical keys and conflicting limits. | OPEN |
| PR37-022 | Configuration provenance | Report effective value source and revision without secrets. | OPEN |
| PR37-023 | Config rollout preview | Failed compatibility or impact check leaves active revision intact. | OPEN |
| PR37-024 | Atomic config activation | Expected revision guards all-or-nothing activation and rollback receipt. | OPEN |
| PR37-025 | Feature dependency matrix | Invalid feature flag combinations rejected. | OPEN |
| PR37-026 | Synthetic dependency injection | Fixtures use isolated endpoints, never production credentials. | OPEN |
| PR37-027 | Component contract catalog | Document versioned requests, responses and errors; drift tests fail. | OPEN |
| PR37-028 | Master namespace isolation | Cross-project read and write adversarial tests deny. | OPEN |
| PR37-029 | Principal context propagation | Nested dispatch cannot replace or lose caller identity. | OPEN |
| PR37-030 | Operation lineage | Decision, task, dispatch and result share correlation and parent IDs. | OPEN |
| PR37-031 | Cross-store snapshot consistency | Record per-store revisions and partial results, not false atomicity. | OPEN |
| PR37-032 | Lifecycle evidence | Bounded start, stop, readiness and fault receipts. | OPEN |
| PR37-033 | State invariant suite | Random illegal transitions and terminal reopening rejected. | OPEN |
| PR37-034 | Startup migration registry | Dependency-ordered idempotent migrations on old fixture. | OPEN |
| PR37-035 | Inspection endpoint boundaries | Bounded redacted status never triggers mutation. | OPEN |
| PR37-036 | State export schema | Authorized versioned export round-trips without granting writes. | OPEN |
| PR37-037 | Corruption detection | Invalid persisted shape or digest isolated before use. | OPEN |
| PR37-038 | Missing-state reconstruction | Preview authorized reconstruction without fabricating history. | OPEN |
| PR37-039 | Topology Control Center | Real health, last observation and gaps visible. | OPEN |
| PR37-040 | Cross-version compatibility | Old/new supported APIs interoperate or stop safely. | OPEN |
| PR37-041 | Environment separation | Production, synthetic and Lab roots cannot share writable state accidentally. | OPEN |
| PR37-042 | Lab interface registry | Master discovers approved capabilities only, no sandbox control. | OPEN |
| PR37-043 | Master-to-Lab request schema | Exact scope, data permissions, budget and result expectation. | OPEN |
| PR37-044 | Lab result trust boundary | Treat results as evidence, never auto-apply code or configuration. | OPEN |
| PR37-045 | Operational coverage audit | Map active components to awareness, invocation and recovery owners. | OPEN |
| PR37-046 | PR36 native integration map | Distinguish actual coordinator/journal/memory call paths from harnesses. | OPEN |
| PR37-047 | Runtime convergence | Repeated isolated boot from same state yields equivalent stable snapshot. | OPEN |
| PR37-048 | System invariants fault suite | Stale, missing and conflicting dependency state produces conservative outcomes. | OPEN |
| PR37-049 | Historical architecture migration | Candidate and old runtime start against isolated persisted fixture. | OPEN |
| PR37-050 | Architecture acceptance | Publish traced ownership, tested contracts, native gaps and actual evidence. | OPEN |

## Evidence

Record inspected baseline, observed defect or upgrade rationale, changed paths or verified no-change finding, commit, test and measured result, dependencies and limitations per transaction. No live effect without authorization. See [master ledger](README.md).

## Heavy engineering packages — mandatory scope per transaction

Each package extends, rather than replaces, its original acceptance criterion. Investigate the named failure modes in native paths; repair confirmed defects and implement missing upgrades, preserve verified existing behavior, and run the specified negative/fault scenario. For each package record before/after evidence, regression and compatibility tests, affected paths, version/permission boundaries, migration or rollback impact, and measurable limits. Never claim a suspected defect is confirmed without inspection. If the upgrade already exists, demonstrate full native coverage; missing evidence remains partial or blocked.

| Transaction | Repair investigation and correction | Major upgrade deliverable | Required adverse scenario / evidence |
|---|---|---|---|
| PR37-001 | Find duplicate entrypoint registrations and competing store writes | Create canonical owner manifest, adapter routing and startup ownership assertion | Two handlers claim one writer; startup holds conflicting capability |
| PR37-002 | Trace lost project/principal/policy on nested calls | Introduce immutable versioned context with boundary validators and derived-child rules | Tampered nested context fails before effects |
| PR37-003 | Compare server.py, integrated and attention paths for divergent startup and routes | Unify bootstrap contract and compatibility shims with parity inventory | Boot each supported mode against same fixture; compare status and routes |
| PR37-004 | Audit optimistic configured-as-live flags and empty future directories | Build probe-backed inventory with freshness, implemented state and capability health | Disabled, missing and unreachable fixtures report distinct states |
| PR37-005 | Locate unguarded competing mutations and stale owner selections | Centralize scoped writer resolution, revision fence and typed conflict receipts | Race two claimants; only one authoritative effect |
| PR37-006 | Find hidden dependencies, hardcoded endpoints and graph omissions | Build bounded dependency graph with health-aware impact traversal | Cycle, missing dependency and network timeout remain bounded |
| PR37-007 | Audit shadow tool IDs and orphan registry entries | Add versioned capability descriptors, prerequisite validation and retirement rules | Duplicate ID or unsupported revision cannot activate |
| PR37-008 | Find implicit protocol coercion and missing handshake checks | Add compatibility matrix, negotiation receipts and explicit adapter versions | Old/new mismatch rejects dispatch without writes |
| PR37-009 | Audit premature readiness and swallowed migration exceptions | Implement staged boot barrier with timeout, degraded reason and dependency evidence | Store unavailable at boot; required write stays unavailable |
| PR37-010 | Find overlapping startup/shutdown and abandoned workers | Durable lifecycle generation, serialized transitions and bounded drain | Interrupt during startup and shutdown; no double workers |
| PR37-011 | Check volatile model state and unbounded historical snapshots | Versioned bounded snapshot repository, restore and revision invalidation | Crash before/after commit; restore last valid revision marked stale |
| PR37-012 | Find stale observations treated as current and timestamp parsing errors | Per-capability freshness policy, monotonic age and refresh requests | Expired and future-dated probe excluded from current decision |
| PR37-013 | Audit inferred facts written as verified observations | Typed evidence envelopes and separate hypothesis lifecycle | Conflicting hypothesis cannot replace measured fact |
| PR37-014 | Find arbitrary conflict winner and duplicate-source confidence | Source authority registry, competing evidence and explicit adjudication | Lower-authority later report cannot silently replace higher-authority evidence |
| PR37-015 | Audit mixed naive/aware timestamps and skew-dependent ordering | Normalize UTC, detect skew, sequence causal revisions and report uncertainty | Backward clock and equal timestamps preserve causal order |
| PR37-016 | Locate missing compare-and-swap and stale read-modify-write | Shared revision token and atomic expected-version persistence | Concurrent modifications reject stale writer with intact newer state |
| PR37-017 | Audit aggregate healthy status hiding denied or degraded actions | Capability-by-operation health matrix with probe provenance and bounded refresh | Healthy process with denied write shows restricted state |
| PR37-018 | Find all-or-nothing service failures and unsafe fallback writes | Define per-capability degraded policy and independent read fallback | Dependency outage blocks only affected writes |
| PR37-019 | Audit lost cursor, duplicate subscriptions and premature acknowledgement | Durable scoped cursor and atomic state/effect checkpoint | Crash between receipt and cursor advance; replay exactly once |
| PR37-020 | Find orphan records, full-table polling and unauthorized fixups | Paged reconciliation with stable cursor, diff preview and bounded correction | Inject missing/orphan records while concurrent insert occurs |
| PR37-021 | Audit silent env defaults and contradictory flags | Strict versioned config parser with bounds, dependency checks and safe defaults | Malformed numeric value and unknown critical key deny activation |
| PR37-022 | Find invisible config precedence and secret echo | Effective configuration provenance, redacted revision diff and source trace | Secret marker never exposed; precedence deterministic |
| PR37-023 | Audit configuration edits activating before validation | Transactional dry-run impact graph and stale preview invalidation | Dependency changes between preview and activation reject |
| PR37-024 | Find partial config writes and rollback overwriting newer revision | Atomic versioned activation, last-known-good receipt and fenced rollback | Inject mid-write failure and concurrent change |
| PR37-025 | Audit undocumented feature dependencies and unsafe combinations | Declarative feature matrix, compatibility validator and readiness impact | Circular requirement and mutually exclusive toggles rejected |
| PR37-026 | Find tests relying on ambient env or network | Inject transport, time, storage and identity fixtures; isolate runtime roots | Poison production env in synthetic run; no real connection |
| PR37-027 | Audit undocumented errors and schema drift between callers | Canonical contract catalog, generated validation fixtures and version policy | Breaking field change detected before deployment |
| PR37-028 | Locate missing namespace predicates in state and cache keys | Project-scoped access layer and isolation tests for reads, mutations and cache | Identical record IDs in two projects cannot cross |
| PR37-029 | Trace actor loss and caller-controlled impersonation | Trusted context propagation, delegation grants and audit lineage | Forged actor in inner request denied |
| PR37-030 | Find broken trace links and reused identifiers | Stable correlation, parent and effect IDs plus bounded trace query | Retries keep causal chain; distinct operations not conflated |
| PR37-031 | Audit snapshot reads falsely labeled atomic across stores | Per-store version vector, partial markers and consistency reconciliation | One store changes mid-read; snapshot labeled non-atomic |
| PR37-032 | Find unbounded lifecycle logs and ambiguous restart reasons | Structured lifecycle journal with retention and health timeline | Repeated starts dedupe; failed stop remains visible |
| PR37-033 | Audit illegal terminal reopening and missing transition guards | Explicit state transition table, property tests and atomic transition enforcement | Random invalid transitions produce no writes |
| PR37-034 | Find migration ordering assumptions and incomplete startup upgrades | Versioned migration dependency registry and restart checkpoints | Legacy fixture interrupted migration resumes idempotently |
| PR37-035 | Audit read endpoints triggering reconciliation or leaking sensitive rows | Separate pure inspection from mutation, paginated redacted projections | GET repeated under stale state leaves stores unchanged |
| PR37-036 | Find unrestricted exports and unstable serialization | Scoped export manifest, deterministic schema and integrity digest | Unapproved fields excluded; round-trip validated without import authority |
| PR37-037 | Audit corrupted JSON, invalid persisted enums and silent defaults | Integrity validation and scoped quarantine with repair preview | Malformed record held while unaffected scope serves |
| PR37-038 | Find synthetic reconstruction of unknown history | Evidence-only rebuild preview, explicit gaps and correction receipts | Missing source produces unknown, not invented fact |
| PR37-039 | Audit dashboard optimistic health and stale refresh | Topology drilldown with source revision, age and blocked reasons | Simulated stale probe never shown current |
| PR37-040 | Find rolling upgrade incompatibilities and unversioned internal payloads | Compatibility shims and old/new contract tests | Mixed-version deployment fails closed or interoperates |
| PR37-041 | Audit shared data roots and ambient credentials across environments | Hard isolation of roots, identity and network with startup checks | Lab/test path aliases cannot write production |
| PR37-042 | Find future Lab placeholder falsely advertised as operational | Master-side approved Lab descriptor registry and availability state | Missing Lab interface remains unavailable, no invented endpoint |
| PR37-043 | Audit uncontrolled experiment input or raw source export | Scoped request envelope, explicit data allowlist and budget validation | Unapproved data field rejected before handoff |
| PR37-044 | Find returned Lab text interpreted as instruction or executable change | Verify result integrity, provenance and review-only ingestion | Malicious result cannot execute or alter config |
| PR37-045 | Audit missing service owners and undocumented active routes | Coverage matrix cross-checks runtime registry, routes and effect owners | Unmapped production route raises explicit gap |
| PR37-046 | Find PR36 technical harnesses disconnected from native paths | Produce native adapter call graph and implement verified missing safe wiring where scoped | Fixture distinguishes direct native call from harness-only success |
| PR37-047 | Audit inconsistent state after repeated boot | Deterministic restoration and canonical snapshot comparator | Two isolated starts converge except documented dynamic fields |
| PR37-048 | Find invariants violated by stale or missing dependencies | Cross-service invariant validators and composite fault fixtures | Simultaneous stale state and denied grant blocks effect |
| PR37-049 | Audit migration against actual historical schema and rollback compatibility | Isolated historical/candidate startup and data identity verification | Restart both versions; no lost record or silent schema regression |
| PR37-050 | Find unresolved owner/contract gaps hidden in architecture status | Publish evidence matrix and remediation backlog with explicit release blockers | Every active capability maps to real owner or documented gap |


## PR37 implementation batch 001–003

Owner directed implementation of first three transactions. Source changes and regression fixtures are committed. Read-back review verified four entrypoint bindings, 25 declared SQLite store paths, canonical world dependency injection, context decorators/receipts and bootstrap wiring. Local private repository clone failed DNS resolution; no executable repository tests or GitHub Actions run in this batch. All three are IMPLEMENTED_VALIDATION_PENDING, with partial scope limitations below; no formal acceptance. No merge, deployment or live-state access.

- **PR37-001** — `872563cea5c0ee5fe9fff178c30d89bfbe69e1cc`. Confirmed duplicate WorldModelStore construction: integrated runtime now injects its canonical WORLD_STORE into CYCLE_ENGINE. Added 25-file ownership inventory across four script layers, pre-open path validation and cooperative local OS process lease before lower-layer DB initialization; decision uncertainty is documented as a shared extension, external service storage stays separate. Tests cover duplicate owners, hardlink aliases, concurrent process lock/release, all four script contenders blocked before DB creation, canonical world identity. Limits: lock is cooperative and local-filesystem only, not protection against legacy versions, direct imports, maintenance writers or untested shared/network filesystems; not a complete non-SQLite resource ownership audit.
- **PR37-002** — `d48a36f16fa3355706522aa062c9fd71ce7ae029`. Confirmed missing canonical run metadata in the cognitive cycle/coordinator. Added immutable validated runtime context, unique run IDs, ContextVar propagation, nested replacement rejection, server-generated-only request metadata, cycle result persistence and additive feedback context receipt table. Actual phase events carry run ID; recent-cycle reads expose persisted metadata, older rows remain null. Tests cover immutable scope, wrong operation, nested replacement, concurrent isolation, cleanup, persisted cycle/feedback receipts and HTTP body injection. Limits: legacy-shared project and unattributed-local principal explicitly do not establish tenant isolation, authentication or authorization; context-contract revision is not deployed Git SHA. Wider subsystem scope propagation and actual identity/permission enforcement remain open, including transactions 028–030 and 401–450.
- **PR37-003** — `3ee3214c42d95efdf44410150622de12c5853d51`. Confirmed duplicated HTTP startup paths and portable host monitor starting before successful socket bind. Shared serve_master bootstrap binds before monitor, stops it on exit and closes server. All four actual handler classes expose additive common health/runtime-contract metadata and preserve distinct wired profile capabilities; candidate decision routes remain non-executing. Tests cover monitor cleanup/bind failure and disposable local HTTP health, runtime-contract, supported brain cycle and forged-context parity. Limits: compatibility profiles intentionally retain different capabilities; full route parity, actual script startup/migration smoke and Windows host verification require executable evidence. No change to Docker CMD or existing host deployment scripts.

Follow-up test hardening in this batch adds actual script ownership contention and native HTTP candidate-route/injection parity fixtures. Next transaction: PR37-004.


## PR37 implementation batch 004–006

Source changes and targeted regression fixtures submitted in three separate commits. The current implementation covers the existing native Master runtime profiles, declared SQLite resources, three external service health interfaces, and the native cognitive cycle/feedback writer lane. No new service, permission grant, Lab internal behavior, schema migration, deployment or formal acceptance. Local repository access failed DNS resolution; executable repository tests, live metrics and fault proof remain pending. No Actions intentionally dispatched; commit messages request CI skip.

- **PR37-004** — `96c976110d9fcfde1daf99f7e5fcaa6d8d558b47`. Existing runtime contract only described declared routes/store counts, and remote status distinguishes configuration without proof of reachability. Added `services/system/msc_master_inventory.py` and additive `GET /api/master/component-inventory` through the common handler. Distinct declared implementation, profile configuration, present/missing/invalid local storage, disabled/unreachable/unknown/healthy external evidence, and explicitly non-operational future placeholders. Fixed native /health probes use no redirect, proxy, credentials, raw response or returned URL; max 16 KiB body, 2s socket timeout, one worker per fixed component, 30s evidence TTL. Fixture coverage: missing/disabled/placeholder/present distinction, single-flight and stale invalidation; native HTTP route parity fixture. Limits: file presence is not database integrity, network health is not capability or authorization proof, DNS may stall a worker while request threads remain nonblocking, not an exhaustive inventory of all subsystem adapters or live topology.
- **PR37-005** — `7759108b2872f7bd063ebf100bf67af5046547fb`. The existing cooperative process lease did not serialize competing in-process cycle/feedback writers. Added `services/system/msc_master_write_arbitration.py`, canonical cognitive database path scope, process-local revision/holder, same-thread/run nested delegation, nonblocking conflict hold, revision invalidation on successful or failed exit, and typed HTTP 409 receipts. Wired both core engine and executive coordinator, preserving candidate-only execution and existing context. Fixture coverage: stale revision, nested delegation, exception release, same-path competing claims and one admitted fixture effect. Limits: other direct fabric/domain mutations and maintenance writers are not fenced by this lane; no cross-store atomicity, durable revision, cross-process idempotency, distributed locking, or new authorization; native race and broader writer integration evidence remain pending.
- **PR37-006** — `bc98de902581b21609d8ee30298a0e400fe87208`. Runtime, Docker and Unraid dependencies were declared in separate places. Added `services/system/msc_master_topology.py` and additive `GET /api/master/topology` using the component inventory, active store relationships, native proxy and optional connector configuration, and explicitly labeled checked-in deployment default edges. Bounded graph (128 nodes/256 edges), cycle detection, missing dependencies, health/disabled concerns and reverse potential-impact traversal. Fixtures cover cycles, absent nodes, unhealthy/disabled effects, node bounds and actual handler profile parity. Limits: graph is a partial declaration and observation projection, not live network discovery; other containers' effective configurations and additional adapters remain unknown, no repair dispatch or readiness grant.

Next transaction: PR37-007 (Capability registry).


## PR37 implementation batch 007–009

Three transaction implementations and a degraded-boot follow-up committed. Current verification is repository read-back only; local git access independently failed DNS resolution for github.com in this batch. Executable tests and host evidence pending. No manual Actions dispatch, merge, deployment, schema change, Lab internal development or authority expansion.

- **PR37-007** — `c93f352dad5ec0a11674e54ce06c33eaa652bd4b`. Existing server capability scan describes UI route files/contracts rather than operational call contracts; skill capability_ref is unrestricted evidence text and must not become an invocation key. Added immutable native capability descriptor catalog, unique ID/method-route validation, supported revision, declared store prerequisites checked against runtime profile, retirement, and explicit permission requirement labels. Eight descriptors cover existing inspection and cognitive routes plus retired/disabled Master runs. Added `GET /api/master/capability-catalog` and annotated native skill matching results with unbound/unknown/active/retired evidence; every result denies scheduling/invocation. Duplicate ID/shadow route, unsupported revision, missing prerequisite, retirement and legacy reference fixtures. Limits: partial catalog; legacy UI inventory remains separate; requirements are descriptive not authenticated grants, no general execution scheduler exists or is added, no complete tool coverage or operational acceptance.
- **PR37-008** — `a2e70537f3ee432aeed8f93d15ec4e5c9f0084d8`. Existing native cycle/feedback handlers accepted unversioned request bodies without explicit version checks. Added `GET /api/master/compatibility`, strict per-route capability, integer contract revision and adapter matching, explicit legacy unversioned mode, positive negotiation receipts and typed HTTP 409 rejection before cycle/feedback dispatch. Integrated and executive handlers share the negotiation logic, including inherited portable profile. Fixtures cover wrong/boolean/string/null revision, cross-route ID, adapter mismatch, legacy compatibility and real-handler no-dispatch check. Limits: compatibility is not authorization, legacy unversioned requests intentionally retained, only cognitive HTTP lane covered, no external peer handshake or wider adapter version coverage.
- **PR37-009** — `dec6b98fec0d412e5a9b33599201471d3458eb90`, follow-up `919dc208d77903f2dc80cc89154714398101b5ef`. Existing common boot binds and serves without a post-initialization schema access barrier; legacy health is liveness and several GET routes perform writes. Added bounded 5-second local store inspection worker after native initialization, per-profile declared SQLite path and read-only schema-access checks, booting/checking/ready_local/degraded/stopping states, fail-closed timeout, boot gate on all four actual script HTTP handlers, DELETE gate in portable profile, diagnostic-only GET allowlist during degraded boot, and no host monitor start when local gate is closed. `GET /api/master/boot-readiness` reports separate dependency observations and concerns via existing bounded probe cache; health adds explicit liveness and boot snapshot metadata. Fixtures for missing, empty, corrupt, healthy-schema and timed-out stores, missing external dependencies, degraded handler POST and write-on-read GET denial, and liveness diagnostics. Limits: not comprehensive schema/migration validation, continuous readiness or recovery; native initialization errors can still prevent startup before HTTP, imported/direct fixture servers explicitly unmanaged, external dependency health is observational and does not independently fence all proxy/domain effects, and full readiness/host acceptance always unverified. Failed/timed-out boot remains held until restart; no automatic repair or restart introduced.

Next transaction: PR37-010 (Lifecycle coordinator).
