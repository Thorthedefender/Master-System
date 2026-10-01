# PR #33 — Learning Thor Build Ledger

**Branch:** `learning-thor-migration-v1`  
**Purpose:** move the Learning Thor ChatGPT project into MSC as working native code/state, not as a planning exercise or provenance-only archive.

This file is the durable resume point for PR #33. Update it after every build transaction so a new chat can continue without reconstructing the whole conversation.

## Non-negotiable execution rules

- Work in **~15 minute build transactions**.
- Every transaction ends in a durable result: code + targeted validation + commit, or a precisely recorded blocker.
- Do not spend a transaction only planning. Inspect only the files/source shapes needed for the current adapter, then build it.
- Do not fetch PR-wide diffs when a file/function fetch is enough.
- Do not use GitHub Actions before **2026-10-01**.
- Until **2026-10-01**, branch commits must use a GitHub Actions skip directive such as `[skip ci]` so normal push/pull-request triggers do not consume Actions minutes.
- GitHub is the durable source/commit surface; targeted validation should use the available sandbox/local runtime where possible.
- A Learning Thor artifact is not considered migrated because it was discovered, indexed, or given provenance. It is migrated when its useful state reaches the correct MSC-native engine/store and can be consumed there.
- Owner review remains for ambiguous identity, unsafe promotion, or genuinely uncertain source semantics. Known/allowlisted structures should execute through real adapters.
- Do not create a second Learning Thor runtime beside MSC. Translate legacy responsibilities into MSC-native engines.
- Do not silently alias `Els`, `Ellie`, and `Elli`; project-role binding remains explicit.
- Do not artificially serialize PR #33 work. Independent decode/materialization work should be batch/parallel-friendly. The current host has substantially more headroom than MSC is using.
- Do **not** hard-code today's host specs into MSC. System resource discovery/adaptive scheduling belongs to later system work; PR #33 should simply avoid needless single-thread bottlenecks.

## Current host note

Current Unraid host shown by owner on 2026-09-28:

- AMD Ryzen 5 5600G, 6 cores / 12 threads
- 32 GiB DDR4
- observed load approximately 1% at the time of the screenshot

PR #33 should not impose arbitrary low worker counts or sleep/poll delays that make the migration crawl on this machine.

## Already implemented on PR #33

Working code already exists for:

- trusted Learning Thor package recognition, hash locking, approval, execution, and reconciliation
- first-class `ProjectRegistry`
- explicit project actor/counterpart binding
- project-scoped source labels without global alias mutation
- relational replay candidates and approved immutable evidence materialization
- allowlisted legacy V2.2 control-state extraction
- frozen historical project-state materialization
- exact `LT-MUAC-0.2 -> LT-MUAC-0.3_R6` measurement architecture cutover translation
- native MSC V2.2 relational control plane / runtime
- native historian, calibration, overlay, growth, prediction, simulator, EOD, and dashboard services
- migration/runtime UI surfaces and owner review paths

The remaining job is to turn the Learning Thor source architecture into **executable adapters feeding those engines**, not merely describe bindings.

## Build transactions

### Wave 0 — stabilize the current branch

**2026-09-28 transaction 00 result:** verified PASS-only runtime dedupe/gating is present in `server_runtime.py`; the previously reported duplicate `test_hash_approval_apply_and_rollback_over_http` definition is not present on the PR branch. No Python cleanup edit was required for this stale item.

**2026-09-28 transaction 01 implementation:** commit `32ce97e` records failed native runtime attempts back into the migration/project state, keeps every non-PASS attempt retryable, deduplicates only after PASS, and exposes explicit `PENDING` / `FAILED` / `PASS` reconciliation state. Targeted tests were added for forced runtime failure -> retry -> PASS -> dedupe and for completion-state classification. The push auto-triggered Actions run `36486024718` before the no-Actions guardrail could be enforced at commit-message level; it failed without job steps, was not re-run, and future PR #33 commits must use `[skip ci]` until October 1. Executable checkout test validation remains pending, so transaction 01 stays open.

**2026-09-30 PR33 executable validation action prepared — NOT RUN:** `.github/workflows/pr33-validation.yml` is a `workflow_dispatch`-only action named **PR33 Transactions 00-81 Full Validation**. A final workflow PASS is intended to serve as executable validation for every transaction from 00 through 81 inclusive; after PASS, transaction 01 can close and one durable validation receipt can stamp transactions 00-81 as implemented + executable-validated. It is locked to `learning-thor-migration-v1`, requires the manual confirmation token `VALIDATE-PR33`, and has no push/pull-request/schedule trigger. Its prepared scope covers ledger/forensic baseline integrity through transaction 81, Python compile/static checks, JSON route/config/source-lock parsing, changed UI JavaScript and Learning Thor shell syntax, full ingest/migration regressions, all current Learning Thor adapter/native-state tests, relational runtime/Historian/calibration/simulator/growth/EOD regressions, Compose parsing, ingest + integrated-Master image builds, and live Master smoke checks for `/api/health`, `/msc`, `/master/migrations`, and `/master/relational`. Validation logs are uploaded per shard. Preparing this action does **not** satisfy transaction 01 executable-validation debt; transaction 01 remains open until the workflow is deliberately run and its result is reviewed.

**2026-10-01 PR33 executable validation run 36829945512 — FAIL, DO NOT CLOSE 00–81 YET:** the full validation was intentionally triggered once against commit `9ceafee`, then the workflow was restored to manual-only. Static/ledger/contract/syntax validation passed, and the PR33 Docker/Compose/runtime smoke path passed including ingest image build, integrated Master image build, `/api/health`, `/msc`, `/master/migrations`, and `/master/relational`. Executable regression shards did not pass: Learning Thor adapters/native-state ran 146 tests and failed with 18 failures + 17 errors; ingest/migration ran 195 tests and failed with 30 failures + 12 errors + 1 skip; relational runtime/Historian ran 259 tests and failed with 3 failures + 79 errors. Dominant failure clusters are (1) Sweep-02 source-inventory identity digest mismatch; (2) ingest subprocess import-path failures `ModuleNotFoundError: No module named 'services'`; (3) relational runtime schema/readback mismatch `no such column: formal_eod_head_id`; plus smaller Learning Thor adapter regressions including missing `deduplicated_events`, materialization returning false, stale adapter expectation `lt-system-definition`, and a raw-text mismatch test no longer raising. Because the executable suite failed, transaction 01 remains open and transactions 00–81 are **not** stamped executable-validated. Repair must target these failure clusters, then rerun this workflow to PASS before declaring the 00–81 validation block complete.

**2026-10-01 PR33 executable validation run 36877564864 — PASS / TRANSACTIONS 00–81 EXECUTABLE-VALIDATED:** after the targeted repair passes, the full **PR33 Transactions 00-81 Full Validation** workflow completed successfully against tested commit `b9b3e6e`. Scope/ledger/syntax/contracts, ingest+migration regressions, Learning Thor adapters/native state, relational runtime+Historian regressions, and PR33 Docker/Compose/runtime build+smoke all concluded `success`; the final summary explicitly reported `PR33 transactions 00-81 full executable validation: PASS`. This supplies the outstanding executable-validation evidence for transaction 01. Transaction 01 is therefore closed, and transactions 00–81 are declared implemented + executable-validated by the durable receipt `docs/migrations/PR33-TRANSACTIONS-00-81-VALIDATION-RECEIPT.json`. The workflow was restored to manual-only immediately after the run; that restoration did not alter the tested implementation surface.


- [x] **00 — branch syntax / regression cleanup**
  - verify the latest `server_runtime.py` native-runtime PASS gating actually landed
  - fix the duplicated `test_hash_approval_apply_and_rollback_over_http` definition in `tests/test_migration_runtime.py`
  - targeted Python syntax validation for files touched in this transaction
  - commit

- [x] **01 — runtime completion semantics**
  - a failed/non-PASS Learning Thor runtime run must remain retryable
  - only a PASS run satisfies `native_runtime_bootstrap`
  - reconciliation must expose pending / failed / PASS distinctly
  - targeted unit tests
  - commit

### Wave 1 — executable control-state adapters

- [x] **02 — Boot Manifest adapter**
  - decode exact `LT-GE-BOOT-MANIFEST-1.4`
  - translate legacy control-plane requirements into MSC runtime boot inputs/component readiness
  - persist adapter result with source provenance
  - no raw JSON owner typing
  - tests + commit
  - **2026-09-28 result:** exact-schema adapter added in `msc_learning_thor_boot_manifest.py`; it maps the four documented V2.2 cold-start roles to their existing MSC-native control-plane bindings, persists a provenance-linked Project boot profile, exposes ready/incomplete component state without guessing missing declarations, and is invoked automatically when an approved Boot Manifest project-state candidate materializes. Added dedicated adapter/project-registry tests and adapter-dispatch coverage. Standalone decoder smoke validation passed locally. Implementation commit `732bdd2`; fail-closed reconciliation hardening commit `5abade7`. Both commits use `[skip ci]`.

- [x] **03 — Current Heads adapter**
  - decode exact `LT-GE-CURRENT-HEADS-1.1`
  - map current formal head, runtime horizon, architecture version/cutover, and relevant native boot seed fields
  - preserve historical freeze semantics
  - write usable MSC-native state after review, not just a frozen Project Registry copy
  - tests + commit
  - **2026-09-28 result:** added `msc_learning_thor_current_heads.py` plus a durable relational migration-head seed ledger. Reviewed Current Heads now contributes formal-head lineage, runtime horizon, measurement architecture/cutover references, and safe head identifiers to native runtime boot/readback state; legacy numeric wall/calibration values remain excluded and the frozen Project Registry copy is retained. Native runtime boot receipts now include the migration seed through head resolution, and runtime-run metadata records the seed/horizon provenance. Added dispatch and dedicated safety/idempotency/binding tests, plus direct runtime-head seed visibility coverage; decoded relational state no longer leaks raw JSON storage columns. Implementation commit `260ebca`; cleanup commit follows with `[skip ci]`. Executable checkout validation remains deferred with Actions disabled.

- [x] **04 — Runtime / Writeback State adapter**
  - decode supported LT runtime/writeback schemas
  - translate verified receipts, feature status, head lineage, and persistence metadata into MSC runtime lineage/checkpoint state
  - reject unsupported/incomplete source shapes visibly
  - tests + commit
  - **2026-09-28 result:** added `msc_learning_thor_runtime_state.py` with an explicit schema allowlist for runtime-state 1.2–1.4 and writeback-state 1.1–1.4. Reviewed records now materialize into a separate native migration runtime-checkpoint ledger carrying bounded legacy run/horizon lineage, receipt references, feature statuses, safe head references, persistence/readback metadata, and verification state. Verified writeback checkpoints and complete runtime checkpoints can seed native boot lineage, but legacy run IDs/receipts are never inserted as MSC runtime runs/receipts and no wall payload is promoted. Unsupported schemas raise visibly; incomplete/unchecked writeback shapes are rejected without a checkpoint write. Added dispatch plus version/safety/idempotency/runtime-head tests. Implementation commit `d4e40c0`; follow-up preserves rejected adapter detail through the outer materialization result so missing requirements remain owner-visible. Both commits use `[skip ci]`; real-corpus shape confirmation remains part of transaction 19 acceptance.

- [x] **05 — EOD Close adapter**
  - decode exact `LT-GE-EOD-CLOSE-1.2`
  - import the prior formal close/checkpoint into the MSC historian/EOD side in a historical-safe form
  - make it usable by next-day native boot without pretending the old close was generated by MSC
  - tests + commit
  - **2026-09-28 result:** implemented against the real `GE_EOD_Close_Schema.json` and corpus EOD close shape. `msc_learning_thor_eod_close.py` enforces all required 1.2 fields plus PASS/readback/promotion and next-day checkpoint coherence. Reviewed closes materialize into separate relational migration-EOD and migration-day-checkpoint ledgers; the frozen Project Registry copy remains authoritative for the legacy formal-wall payload, and no native snapshot/EOD close/runtime receipt is fabricated. Native runtime head resolution can use the imported close/checkpoint as an explicitly `migrated_legacy_source` prior formal EOD on the next day. Added dispatch, exact-contract, idempotency, no-live-wall/native-close, failed-writeback, and next-day cold-start coverage. Core commit `533839f`; integration/test commit `ada0540`. Both use `[skip ci]`; both produced zero Actions runs.

### Wave 2 — evidence and interaction adapters

- [x] **06 — timeline / historical reconstruction adapter**
  - translate Learning Thor timeline/event-ledger records into native temporal historian events/samples
  - preserve source time, channel/context, provenance, and historical/current eligibility
  - tests + commit
  - **2026-09-28 result:** added `lt-timeline-historian` plus deterministic extraction for real Learning Thor `GE_Event_Ledger.jsonl`, `GE_Timeline_Index.json`, Timeline-located current-day registers, current timeline Markdown, and canonical historical reconstruction Markdown. Approved derived chronology now expands through the existing relational replay review path into provenance-bearing native evidence events and temporal samples with source time precision/timezone, channel, context regime, and stable source identities. Every transaction-06 event is `migrated_legacy_derivation` and `runtime_eligible=false`; temporal samples are likewise excluded from live temporal modeling. The Historian can query the imported context directly, while `runtime_eligible_only=true` excludes it. Numeric wall/calibration state and message bodies are not promoted by this adapter. Temporal-sample writes are idempotent, Timeline runtime telemetry is no longer misclassified as a system definition, and the real Timeline path is accepted for current-day register preservation. Added real-shape extraction, Historian visibility/live-exclusion, provenance, no-wall-promotion, and idempotency tests. Implementation commits: `90c077a`, `b0c18d5`, `caf33bd`, `26cb1f6`. All use `[skip ci]`; executable checkout validation remains deferred while Actions are disabled.

- [x] **07 — interaction/action-sensor adapter**
  - feed reviewed raw/current interaction evidence through `msc_interaction_decoder.py`
  - materialize directedness, initiator, reciprocity, sustain/escalation and related decoded interaction fields into native relational evidence
  - derived/recovered sources remain non-live unless source policy allows them
  - tests + commit
  - **2026-09-28 result:** added `lt-interaction-action-sensor`, a decoder-ready `MSC-LT-INTERACTION-CANDIDATE-1.0`, and `msc_learning_thor_interaction.py`. Exact reviewed message rows from legacy current-day registers now preserve source time/channel, project-scoped speaker/target labels, formal reply targets and bounded structured action fields, then pass through `msc_interaction_decoder.py` before native evidence-event + action-observation writes. The deterministic decoder materializes explicit/structural directedness, packet-scoped initiation, minimal formal-reply reciprocity, structural sustain, and any explicitly supplied reinitiation/escalation/intensity/constraint fields without interpreting message text or inferring consent, selection, enactment, comfort, or hidden intent. Current Growth-register copies are `migrated_legacy_derivation` and non-live; the same adapter accepts an explicitly raw Tier-1 source policy for transaction 08 without changing decoder semantics. Identity resolution uses only the migration's project-scoped source-label binding; unknown labels are rejected/skipped rather than globally aliased. Event and action writes are idempotent. Approved current-day artifacts can now materialize Timeline/Historian and interaction/action-sensor facets together. Core commit `0fa8c05`; integration/test commit `0b16072`; dispatch hardening commit `7915520`. All use `[skip ci]`; all produced zero Actions runs.

- [x] **08 — screenshot/raw evidence bridge**
  - make trusted Learning Thor raw screenshot evidence actually reach the decoder/evidence path where extractable metadata/content exists
  - preserve raw-source tier and time
  - no provenance-only dead end
  - tests + commit
  - **2026-09-28 result:** added `lt-raw-evidence-bridge` and extended trusted package/reanalysis handling so raw screenshot artifacts no longer terminate at provenance. Every owner-reviewed raw/recovered screenshot can materialize a native Tier-1 evidence event even when no interaction decode exists. Where the package's own canonical Timeline/reference text explicitly cites the screenshot filename, bounded source-visible message rows are converted into the transaction-07 `MSC-LT-INTERACTION-CANDIDATE-1.0` and sent through the deterministic native interaction/action-sensor decoder. No OCR is claimed and no image semantics are invented. Canonical screenshot groups carry stable group/revision identities so overlapping screenshots deduplicate decoded evidence/actions; current `RAW_SCREENSHOT` sources with eligible evidence credit may be runtime-eligible after review, while recovered/historical and duplicate-credit sources remain non-live. Raw image asset events remain actor/target-neutral until decoded message evidence establishes those roles. Source date/time precision, canonical timezone, raw tier, screenshot/reference lineage, and package provenance are retained. Pre-bridge staged screenshots can recover canonical decode groups from already-staged Timeline siblings during reanalysis, supporting migration without forcing a re-upload; older recovered screenshots that predate canonical-reference metadata can fall back to explicit filename membership in those reanalyzed groups. Fresh-package parsing now handles the real inline-bullet and outside-bold formal-reply Timeline formats while cutting off Decode/Wall prose before transcript extraction. Implementation chain: `6767aca`, `6df6e6c`, compatible server wiring `00f59fd`, staged-source recovery `535b0ac`, semantic hardening `badb12b`, regression coverage `7fb5311`, format hardening `19891ab`, old-staged recovery hardening `0e555a2`, and real-format regression `0b3e370`. All use `[skip ci]`; all produced zero Actions runs.

### Wave 3 — relational state and calibration adapters

- [x] **09 — wall/recalculation adapter**
  - translate known, exact Learning Thor wall/recalculation structures into MSC relational snapshot/state structures
  - owner-reviewed historical state stays frozen; current authoritative seed requires exact source semantics
  - no guessed numeric mapping
  - tests + commit
  - **2026-09-28 result:** added `lt-wall-recalculation` and exact wall extraction/materialization against the real Learning Thor Master Wall shapes. Recognized `LT-MUAC-0.2` and `LT-MUAC-0.3_R6` sources map only explicitly declared scalar/vector/enactment coordinates into normal MSC `snapshots` / `snapshot_coordinates`, wrapped by an idempotent `relational_migration_wall_snapshots` provenance ledger. Historical/formal walls import as immutable `snapshot_kind=migration` records and are excluded from current runtime head resolution. Only a source that explicitly declares itself `OFFICIAL CURRENT LIVE MASTER WALL` with a supported measurement architecture can set `usable_as_current_seed=true`; runtime exposes that lineage separately as `migration_wall_seed` and never claims MSC generated the legacy wall. Candidate/floor prose, calibration candidates, gates, and modifier interpretations are not auto-installed, and documents without an exact supported measurement architecture fail closed to generic review rather than numeric state. The parser handles real inline `E_R/E_S/E_DC/E_REL/E_CH` fields and preserves exact source horizon/tolerance semantics. Added R6 current-seed, frozen LT-MUAC-0.2, idempotency, unknown-architecture rejection, inline-enactment, current-head exclusion, and migration-lineage coverage. Implementation chain: `d02c226`, `ad1c1f3`, `ab4f36b`, `4a3b1e5`, `6c4a4df`, `9100153`, `48c1f6e`, `51a6521`, `86b9aee`, `d02d55d`, `82abd56`, `1f07f70`. All use `[skip ci]`; all produced zero Actions runs. Executable checkout validation remains deferred while Actions are disabled.

- [x] **10 — calibration adapter**
  - translate exact calibration/measurement architecture records into native calibration registry/overlay structures
  - preserve epoch/cutover lineage and frozen history
  - tests + commit
  - **2026-09-28 result:** added bounded extraction for the real `LT-GE-CALIBRATION-STATE-1.0` source, immutable native calibration-source lineage, and an exact R6 measurement overlay adapter. The legacy `LT-RS-CAL-0.8` promotion is preserved as source lineage only: MSC does not create a runnable calibration/simulation profile because the trusted corpus does not declare a complete numeric R1-R10 lattice, and no missing thresholds are back-solved. Reviewed Current Heads can install the explicit `LT-MUAC-0.3_R6` DC/REL/GI/CH centers plus source-declared ±5 descriptive tolerances, ±2 DC/REL/GI BehavioralSelection, ±1 CH BehavioralSelection, and evidence-hard zero-tolerance FormalSelection into the native overlay store without mutating wall/snapshot/gate state. Materialization is source-revision idempotent and fails closed if the tolerance contract or six-coordinate schema changes. Added ingest privacy/bounding, adapter dispatch, lineage-vs-profile, exact tolerance, evidence-hard, idempotency, and fail-closed tests. Implementation commit `44e82a0`; `[skip ci]` enforced and zero Actions runs observed.

- [x] **11 — boundary/consent authority adapter**
  - translate explicit Learning Thor boundary/consent/gate definitions into the MSC native authority representation used by relational runtime
  - keep authority separate from observational evidence
  - tests + commit
  - **2026-09-28 result:** added exact extraction of the canonical RC7 `## 16. Current Gates` authority section and native owner-reviewed `boundary_consent` materialization. Seven authority gates migrate: friendship/messaging, post-breakup space, dating/relationship, room-sharing, severe-intoxication physical/sexual contact, sober physical affection, and specific sexual consent. Romantic-partner selection, R-domain Selection, and R/S Enactment remain state/evidence and are never promoted into gate authority. Existing native gate authority blocks historical overwrite, identical source revisions deduplicate, and changed/missing canonical labels fail closed. Implementation commit `062764e`; `[skip ci]` enforced with zero Actions runs. Targeted tests were added; executable archive checkout validation was unavailable in this session, so no retry loop was started.

### Wave 4 — growth / Sirius / prediction adapters

- [x] **12 — Thor regulation/growth adapter**
  - translate Learning Thor actor-regulation / personal-growth state into native relational growth plus Homeostasis/Skill fabrics where the source fields are explicit
  - keep historical telemetry distinct from live telemetry
  - tests + commit
  - **2026-09-28 result:** added exact extraction of the Sept. 12 Daily Growth Tracker's explicit Thor-side regulation fields and current-growth classifications, then materialized reviewed source state into native Relational Growth plus separate historical-only Homeostasis and Skill lanes. Historical Growth imports remain `current_telemetry_observed=false`; Homeostasis history is excluded from `latest_resources()` / current regulation, and historical skills are excluded from active matching, invocation, and procedural-memory creation. No Ellie/counterpart state is inferred or mutated, no Sirius candidate is created, and missing candidate metrics are not invented. The source's `~21:35 CDT` scope is preserved as approximate source metadata rather than an exact event timestamp. Added extraction, historical/live separation, idempotency, and fail-closed tests. Implementation commit `10d0af5`; time-precision follow-up `8d36d6b`. Both use `[skip ci]`; zero Actions runs observed. Executable checkout validation remains deferred while Actions are disabled.

- [x] **13 — Sirius / behavioral-envelope adapter**
  - translate explicit Sirius / behavioral-envelope / candidate-competition source state into native growth/sustainability structures
  - preserve owner-gated promotion where the legacy source itself marked candidates rather than conclusions
  - tests + commit
  - **2026-09-28 result:** added exact extraction for the RC7 B0/B1/B2/B3/B4/BLOCKED behavioral-envelope contract and the Sept. 13 cold-start regression Sirius competition. Native Relational Growth now has separate historical envelope-policy and historical competition ledgers. RC7 policy is preserved as source history and never replaces the live envelope algorithm. The Sept. 13 three-candidate competition preserves source statuses, scores (19/17/15), Sirius PASS/no-probing note, legacy selected objective, and selection basis, but creates no live candidate or selection. Because the source competition did not assign per-candidate B-levels, MSC records `behavioral_envelope=null` rather than inventing one; automatic live promotion is forbidden and owner review remains explicit. Added extraction, dispatch, history/idempotency, no-live-reopen, and fail-closed tests. Implementation commit `0d3bf4e`; `[skip ci]` enforced with zero Actions runs. Executable checkout validation remains deferred while Actions are disabled.

## 2026-09-28 source-project forensic audit reset

The corpus-only re-audit that produced the provisional 14–31 plan is superseded by the **actual source-project forensic audit** supplied in two volumes on 2026-09-28.

The forensic audit recovered **261 independently meaningful capabilities**, **22 formal coverage gaps**, and **120 destination parity tests**. It also records that verbatim enumeration of every raw ChatGPT Project conversation was not available, so raw-chat exhaustiveness must remain an explicit gap rather than being silently assumed.

The previous provisional transactions 14–31 are therefore retired **before implementation began**. No implementation work from those provisional transaction numbers exists to preserve.

Authoritative detailed mapping: `docs/migrations/PR33-LEARNING-THOR-FORENSIC-COVERAGE.md`. Source audit volumes are preserved under `docs/migrations/source-audit/`.

### Execution law

- Transactions **00–13** remain completed/foundation lineage exactly as recorded above.
- Transactions **14–274** map **one-to-one** to the forensic audit's 261 migration units. A previous foundation transaction may reduce the work to verification/mapping, but does not automatically close the capability.
- Transactions **275–296** disposition the audit's 22 explicit forensic gaps.
- Transaction **297** is the combined source/artifact/capability migration-coverage exit gate.
- Transactions **298–309** execute the audit's 120 parity tests in 12 domains (10 tests each).
- Transactions **310–316** finish destination-specific migration throughput, owner UI, native boot, real-corpus acceptance, behavioral parallel-run acceptance, resource controls, and final release validation.
- Work **one transaction at a time** on the active PR33 trunk. Do not pre-stage later transactions.

### Wave — A — Evidence, provenance, decoding, coverage

Transactions **14–40**. Exact source evidence, MSC destination, foundation hints, and parity test live in the forensic coverage ledger.

- [x] **14 — LT-AUDIT-MIG-047 — Immutable source archive**
  - foundation reconciled: transaction 08 preserved the top-level original ingest container; transaction 14 adds independently addressable immutable artifact-source objects
  - **2026-09-28 result:** exact artifact bytes are now preserved before downstream content analysis in a content-addressed, write-once archive under the ingest source store. First write verifies SHA-256 and byte count; reuse re-verifies both, rejects non-regular/symlink targets, and reasserts read-only mode. Mutable route staging is explicitly separated from source-of-truth bytes. Each artifact carries `MSC-IMMUTABLE-SOURCE-ARCHIVE-1.0` provenance with archive path, logical source path, hash, size, immutability/write-once flags, and `derived_engines_may_rewrite=false`. Interrupted-job resume backfills the immutable archive link without creating a new source copy. Added regression coverage for staging mutation isolation, content-addressed reuse across logical paths, filesystem write-bit removal, and preservation of the transaction-08 top-level original archive.
  - implementation commit: `d234e8f` (`feat(ingest): preserve immutable artifact sources [skip ci]`)
  - verification: exact two-file GitHub diff; PR mergeable; zero Actions runs. A single local syntax/test checkout attempt was blocked by environment DNS resolution for `raw.githubusercontent.com`; no retry loop was entered.
- [x] **15 — LT-AUDIT-MIG-048 — Source identity/hash**
  - foundation reconciled: transaction 08 already persisted SHA-256 on jobs/artifacts; transaction 15 makes source identity semantics explicit and durable rather than leaving hash fields implicit
  - **2026-09-28 result:** each artifact now carries `MSC-SOURCE-IDENTITY-1.0` with Evidence Engine authority. Exact bytes produce a path-independent `content_identity=sha256:<digest>`; each source occurrence separately receives a deterministic occurrence identity derived from immutable container SHA-256 + logical path + content SHA-256. Trusted-manifest declared hashes are retained and marked verified only when they match the computed ingest hash. Identity explicitly records that derived engines may not rewrite it. Most importantly, transaction 15 does **not** decide duplicate/evidence credit: `evidence_anchor_decision=pending_evidence_governor` and `duplicate_credit_decided=false`, leaving one-anchor/duplicate-credit semantics to transaction 16. Interrupted-job resume backfills identity metadata without creating a different occurrence.
  - regression fixture: `tests/ingest/test_source_identity.py` verifies stable identity, path-independent content identity, distinct occurrence identity for byte-identical logical paths, exact-revisit stability, and trusted-manifest hash alignment
  - implementation commit: `84ccdca` (`feat(ingest): persist source identity semantics [skip ci]`)
  - verification: exact two-file GitHub diff; PR mergeable; zero Actions runs. Executable test execution remains deferred in this connector-only environment rather than falsely claimed.
- [x] **16 — LT-AUDIT-MIG-049 — Duplicate detection**
  - foundation reconciled: transaction 08 provided SHA-based source preservation and trusted-package duplicate hints; transactions 14–15 made immutable content/occurrence identity explicit. Transaction 16 adds Evidence Governor authority and effective evidence-credit enforcement.
  - **2026-09-28 result:** added durable `evidence_anchors` / `evidence_occurrences` state owned by the Evidence Governor. Exact-byte duplicates share a stable evidence anchor; the first occurrence receives canonical anchor credit and later occurrences receive `zero_incremental_duplicate` / 0.0 credit while remaining preserved for provenance. Trusted Learning Thor manifest duplicate groups can also collapse byte-different representations such as crop/re-encode variants into one anchor without inventing perceptual similarity; absent exact identity or an explicit trusted grouping, byte-different sources remain independent. Artifact metadata/source identity now carry the anchor and final credit decision. Native projection preserves duplicate provenance/project indexing but suppresses duplicate context/system candidates, Learning Thor semantic adapters, generic Learning candidates, and extracted semantic-memory contribution; Learning records the duplicate source as superseded/zero-credit rather than as fresh evidence.
  - regression fixture: `tests/ingest/test_duplicate_detection.py` covers PAT-001 style exact duplicate ingestion, stable one-anchor/two-occurrence state, zero incremental credit, exact revisit idempotence, trusted byte-different duplicate groups, and fail-open separation for unrelated byte-different sources
  - implementation commit: `0a7344b` (`feat(ingest): enforce duplicate evidence credit [skip ci]`)
  - verification: exact four-file GitHub diff; PR mergeable; zero Actions runs. Executable test execution remains deferred in this connector-only environment rather than falsely claimed.
- [x] **17 — LT-AUDIT-MIG-050 — Episode/burst grouping**
  - foundation reconciled: transaction 08 already carried `episode_id` on relational evidence events and the Learning Thor canonical screenshot bridge already exposed stable `group_id` values, but the bridge defaulted many observations to an artifact-level packet bucket and had no durable episode-level longitudinal-credit state
  - **2026-09-28 result:** added reusable `evidence_episodes` persistence to the shared relational evidence store. An episode owns one deterministic longitudinal anchor, member count, source/revision, time bounds, runtime eligibility, grouping basis, and 0–1 episode-level credit; replay of the same episode is idempotent and cannot mint another anchor. Learning Thor canonical interaction groups now map directly to `lt-episode:<group_id>` / `lt-longitudinal-anchor:<group_id>`. Every turn remains an individually preserved/decoded evidence event and action observation, but carries `turn_incremental_longitudinal_credit=0.0` and points to the shared episode anchor. Separate canonical groups remain separate episodes. Server projection receipts now expose episode/anchor counts and the `episode` longitudinal replication unit.
  - regression fixture: `tests/migrations/test_learning_thor_episode_grouping.py` covers PAT-007 directly: ten turns in one canonical burst persist as ten events/actions but one durable episode/longitudinal anchor; replay remains one anchor, and two canonical groups remain two anchors
  - implementation commit: `25eb238` (`feat(evidence): group burst turns into episodes [skip ci]`)
  - verification: exact four-file GitHub diff; PR mergeable; zero Actions runs. Executable test execution remains deferred in this connector-only environment rather than falsely claimed.
- [x] **18 — LT-AUDIT-MIG-051 — Source-tier assignment**
  - foundation reconciled: transaction 08 and the relational store already carried a three-tier field, while Learning Thor package metadata preserved source-tier labels. However, migration consumers independently guessed normalized tiers from strings (including permissive `raw` matching and default-to-Tier-2 behavior), so Evidence Engine authority was not actually enforced.
  - **2026-09-29 result:** added shared Evidence Engine source-tier authority in `services/ingest/msc_source_tier.py` with schema `MSC-EVIDENCE-SOURCE-TIER-1.0`. Canonical hierarchy is enforced as Tier 1 direct logs/screenshots/exact observable UI/timing telemetry; Tier 2 direct user report/recollection/context/longitudinal prior; Tier 3 derived/model/calibration/protocol/simulator/runtime output. The declared source label is preserved separately; Tier 1 requires direct-source provenance; ambiguous/unsupported provenance remains `unresolved` rather than being guessed upward. Ingest persists the assignment on artifacts/resume and exposes a native source-tier projection. Project indexing uses the normalized tier while retaining the declared label and full assignment. Learning Thor interaction, replay, and historian/timeline materializers now consume only the Evidence Engine assignment; unresolved tier becomes an explicit `waiting_source_tier` state rather than a Tier-2 default, and runtime eligibility requires authoritative Tier 1. Project-state, prediction, and Learning adapter candidates carry the same assignment so downstream surfaces cannot redefine it.
  - regression fixture: `tests/ingest/test_source_tier_assignment.py` covers the canonical Tier 1/2/3 hierarchy, unsupported Tier-1 claims, unresolved provenance, PAT-003 direct screenshot vs longitudinal-report separation, and a consumer test proving a raw-looking artifact cannot override an authoritative Tier-3 decision. Transaction-17 episode fixture was updated to supply its authoritative Tier-1 assignment.
  - implementation commit: `897a890` (`feat(evidence): enforce authoritative source tiers [skip ci]`)
  - verification: exact nine-file GitHub diff; PR mergeable; zero Actions runs. Executable test execution remains deferred in this connector-only environment rather than falsely claimed.
- [x] **19 — LT-AUDIT-MIG-052 — Provenance lineage graph**
  - foundation reconciled: transaction 08 already exposed a cross-Fabric job/artifact/projection visualizer, while transactions 14–18 made immutable archive, source identity, duplicate anchor, episode, and source-tier authority durable. Transaction 19 turns those source facts into one explicit provenance-lineage read model instead of leaving them as disconnected metadata fields.
  - **2026-09-29 result:** added `MSC-PROVENANCE-LINEAGE-GRAPH-1.0` to the native ingest projection store. Each registered artifact now exposes a bounded source-container -> exact-content/source-occurrence -> immutable-archive -> ingest-artifact -> evidence-anchor/source-tier -> native-projection graph. Missing source components remain explicit partial/unknown state; the graph never fabricates absent lineage, embeds raw bytes, reassigns duplicate credit, or permits derived projections to rewrite source facts. The existing Fabric Visualizer now merges these authoritative provenance nodes/edges into the owner UI with dedicated layout lanes and inspector links. Added regression coverage for a complete Learning Thor screenshot lineage and a legacy/missing-source case that must remain visibly partial.
  - implementation commit: `72e3086` (`feat(evidence): expose authoritative provenance lineage [skip ci]`)
  - regression fixture: `tests/ingest/test_provenance_lineage_graph.py`
  - verification: exact four-file implementation diff; PR mergeable; zero Actions runs. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **20 — LT-AUDIT-MIG-053 — Coverage vector**
  - foundation reconciled: transaction 08 already carried ad-hoc coverage fields into relational evidence and the native projection store already had a separate `coverage()` method for pipeline-completion accounting. Transaction 20 explicitly separates evidentiary observability from workflow completion so missing source visibility cannot be misread as a negative observation.
  - **2026-09-29 result:** added `MSC-EVIDENCE-COVERAGE-VECTOR-1.0` as an Evidence Engine-owned per-artifact state model. Trusted canonical interaction sections become explicit sample windows with bounded source date/time, timezone, channel, sample count, and stable source grouping. The vector records source material, exact canonical text, event time, channel, speaker, timezone, and explicit reply-target visibility as `observed`, `partial`, `unknown`, `unsampled`, or `censored` states. An absent formal reply target remains unknown rather than becoming a no-directedness claim; source-only artifacts remain unsampled rather than inactive. MSC intentionally reports no synthetic global coverage percentage when the real-world sampling denominator is unknown. The vector is persisted as the `evidence_coverage` native projection and returned in artifact state; existing pipeline-completion coverage remains unchanged.
  - implementation commit: `bed28aa` (`feat(evidence): preserve source coverage vectors [skip ci]`)
  - regression fixture: `tests/ingest/test_evidence_coverage_vector.py`
  - verification: exact two-file implementation diff; PR mergeable; zero Actions runs. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **21 — LT-AUDIT-MIG-054 — Bitemporal event clocks**
  - foundation reconciled: transaction 08 and the relational evidence ledger already persisted `event_time`, `available_to_engine_at`, and `ingested_at`, and forecast creation already blocked basis events whose availability exceeded the evidence cutoff. The missing parity was an authoritative event-clock contract at write time plus a reusable reconstruction query that could not confuse historical chronology with prior system knowledge.
  - **2026-09-29 result:** added `MSC-EVIDENCE-BITEMPORAL-CLOCK-1.0` at the relational evidence boundary. New events must carry offset-aware absolute time or an explicit IANA source timezone for local timestamps; Learning Thor canonical local timestamps now pass their source timezone and are normalized before persistence. The clock enforces `EventTime <= AvailableToEngineAt <= IngestedAt`, preserves UTC-normalized equivalents and source-zone context, records valid-to-knowledge and knowledge-to-ingest lag, and marks late recovery without backdating knowledge. Legacy rows that cannot be resolved remain explicitly `unresolved_legacy_clock` instead of being guessed. Added `events_as_known_at()` plus read-only `GET /api/relational/evidence-known-at`: historical placement is ordered by EventTime, but epistemic inclusion is controlled by AvailableToEngineAt, so a source recovered later cannot contaminate a prior forecast/replay cutoff merely because its event happened earlier. IngestedAt remains the persistence-audit axis. The Relational route contract now pins this invariant.
  - implementation commits: `28f1987` (`feat(evidence): enforce bitemporal event clocks [skip ci]`), corrected before closure by `c5c102c` and `80aa3a7`; knowledge-view/API commits `88bba4e` and `d711f5d`.
  - regression fixtures: `tests/test_relational_calibration_store.py`, `tests/test_learning_thor_interaction.py`, and `tests/test_relational_runtime.py` cover local-time normalization, invalid clock ordering, late-recovery cutoff exclusion, Learning Thor source-timezone materialization, and the public read-only knowledge-view endpoint.
  - verification: exact seven-file transaction diff; PR mergeable; zero Actions runs across all five commits. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **22 — LT-AUDIT-MIG-055 — Derived decision record**
  - foundation reconciled: transaction 08 already had a `derived_decisions` table with engine/kind/version/payload/confidence/source tier/model epoch and basic supersession. The forensic source contract requires the accepted interpretation record itself to freeze source provenance, prestate, schema/model version, and version lineage rather than relying on mutable surrounding runtime context.
  - **2026-09-29 result:** added `MSC-DERIVED-DECISION-RECORD-1.0` to the Evidence Engine decision store. New decision records require explicit decision schema, model epoch, architecture version, source provenance (normally reconstructed from the immutable evidence event), and an explicit prestate. Snapshot-backed prestates are frozen with their coordinates and SHA-256; explicit prestates are likewise hash-stamped. Each record receives a deterministic content fingerprint and exposes its authority boundary. Accepted revisions must explicitly supersede the current accepted version in the exact same event/engine/decision-kind lineage. Supersession now marks the old version inactive and links both directions without erasing its historical `accepted=true` state; rejected candidates cannot supersede accepted history. Legacy rows are migrated as visibly legacy/unversioned rather than falsely upgraded. Replay consumption was narrowed to accepted + active decisions so preserved historical acceptance does not create duplicate current interpretations.
  - inspection/API: added read-only `GET /api/relational/decisions` with optional `active_only`; POST decision creation now carries decision schema, prestate, optional explicit source provenance, and architecture version. Relational route invariants pin source/prestate freezing and strict lineage supersession.
  - implementation commit: `292c46d` (`feat(evidence): freeze derived decision records [skip ci]`)
  - regression fixtures: `tests/test_relational_calibration_store.py` includes a representative Learning Thor decision record plus explicit supersession/lineage tests; `tests/test_relational_runtime.py` pins POST/GET API behavior and replay compatibility.
  - verification: exact five-file implementation diff; PR mergeable; zero Actions runs. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **23 — LT-AUDIT-MIG-056 — Replay mode**
  - foundation reconciled: transaction 08 already exposed a read-only `replay()` trace over evidence, accepted decisions, and calibration decisions, but event-sequence filtering could still attach a newer decision version to an older event. Transactions 21–22 supplied the missing bitemporal knowledge clock and frozen derived-decision version records needed to close that hindsight gap.
  - **2026-09-29 result:** added `MSC-HISTORIAN-REPLAY-1.0`. Replay remains strictly read-only and historical-lane-only: no re-inference, no recalibration, no audit/state mutation, and no live-lane write. An optional `knowledge_cutoff` now applies the bitemporal Evidence clock to event inclusion, excludes unresolved/late-unavailable source rows rather than guessing, and selects the latest historically accepted derived-decision version that actually existed by that cutoff even when a later reanalysis is active today. Calibration decisions are likewise cutoff-bounded. Replay emits a frozen version manifest containing event identities/horizons, selected decision IDs + record fingerprints + decision/model/architecture schemas, calibration IDs/model epochs, and referenced snapshot architecture/measurement versions; the manifest receives a deterministic SHA-256 replay fingerprint.
  - horizon honesty: `through_sequence` remains an event-set bound. Without `knowledge_cutoff`, MSC explicitly marks sequence-only replay as not historically decision-version exact instead of pretending ingest sequence proves when a later derived interpretation existed. Current unbounded replay is labeled as the current frozen record set; historical version-exact replay uses the explicit knowledge cutoff.
  - API/contract: `GET /api/relational/replay` now accepts `knowledge_cutoff` alongside `through_sequence`; Relational invariants state that replay is read-only, uses frozen versions, and cannot substitute today's active interpretation for a cutoff-bounded historical one.
  - implementation commits: `84484c8` (`feat(historian): freeze replay version horizons [skip ci]`) and `cea762c` (`fix(historian): disclose replay horizon precision [skip ci]`).
  - regression fixtures: `tests/test_relational_calibration_store.py` pins historical decision-version selection, bitemporal late-event exclusion, calibration cutoff behavior, zero replay writes, deterministic version-manifest fingerprints, and sequence-only horizon disclosure; `tests/test_relational_runtime.py` pins HTTP replay schema, cutoff, manifest, fingerprint, and read-only semantics.
  - verification: exact five-file transaction diff; PR mergeable; zero Actions runs across both commits. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **24 — LT-AUDIT-MIG-057 — Reanalysis mode**
  - foundation reconciled: transaction 08 already permitted `mode=reanalysis` runtime transactions and transaction 22 supplied strict versioned decision supersession, but there was no first-class Historian operation that bound source + old accepted decision + changed model/schema under the source project's required validation gate. Transaction 23 supplied the historical replay cutoff needed to prove prior interpretation history remains reproducible after reanalysis.
  - **2026-09-29 result:** added `MSC-HISTORIAN-REANALYSIS-1.0` via `reanalyze_decision()` and `POST /api/relational/reanalysis`. Reanalysis is explicit and non-automatic: it requires the currently active accepted decision, a non-empty rationale, a changed model epoch / decision schema / architecture descriptor, and an `approved` validation receipt whose `owner_engine` matches the decision's owning engine and contains stable validation identity/actor fields. The accepted reinterpretation is written through the hardened Decision Store as the next version, explicitly superseding the prior version; the prior accepted record remains durable/inactive rather than being erased.
  - source/prestate integrity: the new decision freezes the full prior decision descriptor + SHA-256, validation receipt, rationale, and source-event bitemporal clock in its prestate. Source provenance is preserved from the prior decision, including explicit-source decisions that have no event id. Reanalysis never edits raw source evidence and records an explicit `HISTORICAL_REANALYSIS_ACCEPTED` audit receipt.
  - authority/effects: replay remains separate from reanalysis; historical replay at an earlier knowledge cutoff still selects the prior accepted version. Reanalysis does not automatically recalibrate, rewrite snapshots, mutate the live wall, or rewrite prior forecast knowledge; any downstream recompute remains a separate owning-subsystem action.
  - implementation commits: `f1f8189` (`feat(historian): gate explicit reanalysis versions [skip ci]`) and `fb03b39` (`fix(historian): preserve explicit reanalysis source [skip ci]`).
  - regression fixtures: `tests/test_relational_calibration_store.py` pins owning-engine validation, changed-version enforcement, preserved raw event source, version supersession, and earlier-cutoff replay preservation; `tests/test_relational_runtime.py` pins the public reanalysis API and no-live-auto-mutation contract. A separate explicit-source/no-event fixture was not added after the connector rejected that isolated test-file write; the production path was hardened directly and reviewed in the final source.
  - verification: exact five-file transaction diff; PR mergeable; zero Actions runs across both implementation commits. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **25 — LT-AUDIT-MIG-058 — User correction ingestion**
  - foundation reconciled: transaction 08 already had immutable evidence events and versioned derived decisions; transactions 22–24 added strict decision lineage, cutoff-exact replay, and explicit reanalysis. The missing source-project parity was a first-class Correction Handler that treated a user's correction as new evidence, re-checked the referenced source, preserved raw evidence, and only superseded derived interpretation through the owning engine.
  - **2026-09-29 result:** added `MSC-EVIDENCE-USER-CORRECTION-1.0` and durable `user_corrections` state. `ingest_user_correction()` requires correction claim + source provenance + bitemporal correction time + idempotency key + target lineage + explicit source re-check. The correction is recorded as a new `user_correction` evidence event causally linked to its target; it never uses `supersedes_event_id` and never edits the original event. Corrections without an accepted replacement remain `recorded_pending_owner_recompute`.
  - derived correction path: when a correction proposes a replacement interpretation, the target must be the current accepted decision and the owning engine must explicitly approve it. The handler creates the next Decision Store version under the correction evidence, freezes prior-decision state + correction claim + source-recheck + owner-validation provenance, and preserves the former decision as historically accepted/inactive. Earlier replay cutoffs therefore continue to reproduce the old interpretation.
  - downstream handling: core decision consumers in Action Sensor, formal state, and process state are enumerated as affected references. MSC reports whether downstream recompute is required but does not silently rewrite those records, recalibrate, or mutate live state; recomputation remains owner-governed.
  - idempotency: identical retries return the existing correction even after the target decision becomes inactive, including requests that specify only `target_decision_id` and infer its event lineage. Reuse of the same key for a different claim/source/lineage/owner-validation/replacement payload is rejected.
  - API/state: added `POST /api/relational/corrections`, read-only `GET /api/relational/corrections`, correction inventory/counts in relational state, and route invariants that raw source is never rewritten.
  - implementation chain: `0ffe545` (`feat(evidence): ingest user corrections immutably [skip ci]`), `8cc497c` (idempotency hardening), `a8a8b48` (resolved-lineage dedupe), `7177ab5` (fixture placement repair), and `96ec4e8` (post-supersession retry gate).
  - regression fixtures: `tests/test_relational_calibration_store.py` pins Learning Thor source immutability, derived-version correction, earlier-cutoff replay, pending correction state, exact retry behavior, and conflicting-idempotency rejection; `tests/test_relational_runtime.py` pins POST/GET API inventory and retry behavior.
  - verification: exact five-file transaction delta; PR mergeable; zero Actions runs across all five implementation/hardening commits. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **26 — LT-AUDIT-MIG-059 — Exact raw-text preservation**
  - foundation reconciled: transaction 08 already carried message text inside Learning Thor interaction metadata, but it had no independent immutable transcript store or hash contract proving that visible typos/spacing/newlines survived normalization and presentation layers. The forensic source rule (CO-054 / PAT-009) requires the exact typo to remain in the transcript while any normalized interpretation is separate.
  - **2026-09-29 result:** added `MSC-EVIDENCE-RAW-TEXT-1.0` and durable `evidence_text_payloads` rows keyed one-to-one to the evidence event. `record_text_evidence()` persists the source string without `strip()`, cleanup, correction, truncation, or semantic normalization; it stores the exact UTF-8 SHA-256, byte length, character length, source/content origin, and read-time hash verification. Raw text is immutable for an event. Optional normalized text is a physically separate field with its own hash + required normalization schema and cannot overwrite the raw transcript.
  - Learning Thor integration: canonical screenshot/reference-message candidates capture the exact source string and SHA-256 before deterministic decoder work. Materialization verifies any declared hash before episode/event creation, so a corrupt/mismatched transcript descriptor cannot leave a partial evidence event. Event coverage/metadata point to the immutable text payload and preserve a legacy compatibility copy without granting it authority. Re-running approved materialization against an already-deduplicated event can safely create/dedupe the text payload, allowing the new store to backfill from the same reviewed candidate path.
  - forensic boundary: this contract preserves the exact message/transcript string available to MSC at the canonical source-text boundary. It does not claim that screenshot pixels were OCR'd when the source package explicitly says `ocr_performed=false`, and it does not claim unavailable raw Project-chat bytes beyond the audit's recorded GAP-001/GAP-005/GAP-006 limits.
  - inspection/state: added read-only `GET /api/relational/text-evidence?event_id=...`, relational text-payload inventory/counts, and authority flags forbidding derived/presentation layers from rewriting raw text.
  - implementation chain: `e897493` (`feat(evidence): preserve exact raw message text [skip ci]`), `41af6fd` (`fix(evidence): point transcript metadata at raw text [skip ci]`), and `09acb64` (`fix(evidence): verify raw text before event write [skip ci]`).
  - regression fixtures: `tests/test_learning_thor_interaction.py` pins visible typo + leading/trailing whitespace + newline + Unicode preservation, UTF-8 hash/lengths, immutable mismatch rejection, canonical candidate hashing, dedupe behavior, and pre-write rejection for a bad declared hash; `tests/test_relational_runtime.py` pins verbatim HTTP retrieval and authority flags.
  - verification: exact six-file transaction diff; PR mergeable; zero Actions runs across all three implementation/hardening commits. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **27 — LT-AUDIT-MIG-060 — Typo/correction-sequence handling**
  - foundation reconciled: transaction 26 made exact raw message text immutable, but Learning Thor also requires adjacent source-message correction sequences to be interpreted without rewriting either original turn or double-counting the repair as independent relational evidence.
  - **2026-09-29 result:** added `MSC-TEXT-CORRECTION-SEQUENCE-1.0` decoding plus durable `MSC-EVIDENCE-TEXT-CORRECTION-SEQUENCE-1.0` lineage. The Text Decoder recognizes explicit correction linkage / conventional `*` correction markers, and a deliberately narrow unmarked typo candidate only when adjacent turns are from the same speaker/channel, have a real 0–120 second source-time gap, the earlier message has context beyond one token, and the later single token is edit-distance 1–2 from the prior final token. Ordinary adjacency alone is never enough.
  - source-project parity fixture: the Sept. 22 `A but` then `Bit` sequence is preserved as two exact raw payloads/events while the separate interpretation record is `likely_token_correction / likely_unconfirmed` with candidate normalization `A bit`. The normalized candidate has its own schema and does not populate or mutate either raw-text payload. The decoder also pins a negative `Probably yes` → `I need to finish my car` adjacency case as non-correction.
  - persistence/authority: each correction sequence links ordered original/correction event IDs and exact text-payload IDs, records confidence, target token span, decoder basis, and optional normalized interpretation. Source ingest order is enforced; reversed sequence lineage is rejected; deterministic sequence keys dedupe identical re-materialization and cannot be rebound to different semantics. Neither evidence event uses source supersession.
  - evidence weighting: both sequence-member events/actions retain their raw presence but carry `text_correction_membership` plus `independent_relational_evidence=false`, making the pair one semantic evidence unit rather than two independent relational signals. No wall/calibration/gate state is auto-mutated by the correction decoder.
  - inspection/state: relational state exposes correction-sequence inventory/counts/invariants and read-only `GET /api/relational/text-corrections?relation_id=...&event_id=...`.
  - implementation chain: `e84eeab`, `8b6cb41`, `393c67d`, `6ef8e19`, `581971d`, `b750f44`, `359b4ff`, `c91b8b8`, `2c71860`, `111afb5`, `810c85c` (all `[skip ci]`).
  - regression fixtures: `tests/test_interaction_decoder.py` pins the source-like positive and ordinary-adjacency negative cases; `tests/test_learning_thor_interaction.py` pins exact raw preservation, no event supersession, single-semantic-unit event/action metadata, normalized-candidate separation, and idempotent re-materialization; `tests/test_relational_runtime.py` pins read-only sequence inspection.
  - verification: exact eight-file transaction diff; PR mergeable; zero Actions runs across all eleven implementation/hardening/test/contract commits. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **28 — LT-AUDIT-MIG-061 — Telegram sent/delivered decode**
  - foundation reconciled: transaction 08 already had a deterministic `decode_delivery_state()`, but it collapsed later reply/read evidence into a generic `seen` state and did not preserve the checkmark UI state that was actually visible at screenshot capture. The raw-screenshot adapter also did not carry canonical checkmark tokens/source confidence into materialized evidence.
  - **2026-09-29 result:** added `MSC-TELEGRAM-DELIVERY-1.0` semantics. Telegram `✓` is persisted as `sent_unseen_at_capture`; `✓✓` is persisted as `seen_at_or_before_capture`. Two-check state establishes exposure by capture time but does not manufacture an exact `SeenAt`; exact message-level read timing remains transaction 29.
  - capture vs later proof: the decoder now keeps `capture_state`, `seen_at_capture`, and `capture_read_state_known` independent from `eventual_seen_established` / `eventual_seen_basis`. A later reply may prove prior exposure while the earlier one-check observation remains permanently recorded as one-check/unseen at its capture. This prevents hindsight from rewriting screenshot UI history.
  - nonresponse boundary: one-check and unresolved/obscured delivery state both block nonresponse inference at capture. Delivery/sent state never proves seen; seen never proves replied; delivery UI alone never moves wall, relational, consent, selection, or enactment state.
  - source validation: the decoder accepts either numeric checkmark count or literal `✓` / `✓✓`, derives the missing representation when only one is present, rejects unsupported counts/tokens, and rejects contradictory count/token pairs.
  - Learning Thor integration/persistence: canonical raw-screenshot candidates now carry checkmark count/token, optional SeenAt/ReplyAt passthrough, and delivery source confidence. Materialized evidence persists the full delivery decode plus checkmark count/capture state/source confidence in event coverage and the full delivery record/source confidence in Action Sensor metadata. The canonical regression fixture uses an outgoing Thor message for the checkmark UI rather than incorrectly attaching delivery marks to an incoming message.
  - implementation chain: `7be9adf`, `29aa6f6`, `391b3e3`, `f7ebea7`, `e40c734`, `ed9e716`, `e13af80`, `1d1c43a`, `355a79b`, `479153d`, `ee7713f`, `f2b6c2d`, `477aeeb` (all `[skip ci]`).
  - regression fixtures: `tests/test_interaction_decoder.py` pins one-check, two-check, later-reply exposure without capture rewrite, literal UI-token decoding, contradictory-source rejection, and unresolved-state noninference; `tests/test_learning_thor_interaction.py` pins canonical outgoing checkmark capture plus durable event/action delivery state and Tier-1 source-confidence preservation.
  - verification: exact six-file transaction diff; PR mergeable; zero Actions runs across all thirteen implementation/hardening/test/contract commits. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **29 — LT-AUDIT-MIG-062 — Telegram SeenAt decode**
  - foundation reconciled: transaction 28 separated Telegram checkmark capture-state from later exposure proof, but exact message-details read telemetry still existed only as a loose `seen_at` scalar. Learning Thor's Telegram Decoder v1.1 requires `SentAt`, `SeenBy`, `SeenAt`, `ReplyAt`, channel, and source confidence to remain separate, including multiple viewer-specific read timestamps in groups.
  - **2026-09-29 result:** added `MSC-TELEGRAM-SEEN-1.0` via `decode_seen_receipts()`. Exact Telegram message-details/read-view observations are persisted as message-specific read receipts carrying viewer label, exact SeenAt value, timezone/precision, raw UI label, source confidence, and explicit flags that the record is neither presence-derived nor checkmark-derived.
  - source-project parity fixture: the Sept. 13 Thor 10:47 DM is represented with `SentAt=10:47`, exact message-info `SeenAt=11:35`, raw label `read at 11:35`, viewer `Els`, Tier-1 message-details confidence, and `ReplyAt=None`. The event/action persistence keeps those clocks distinct and therefore supports later post-view-latency computation without rewriting send time or inventing a reply.
  - group/viewer handling: `seen_receipts` can preserve multiple viewers with independent timestamps rather than collapsing group exposure into one generic read event. When all timestamps share comparable clock precision MSC can expose an earliest receipt; mixed aware/naive timezone records deliberately return `mixed_timezone_unresolved` instead of fabricating cross-viewer ordering. Receipt existence still establishes viewer-specific exposure even when an aggregate earliest clock cannot safely be computed.
  - chronology/validation: non-ISO read-time strings are rejected as normalized SeenAt values; exact source wording remains available separately as `raw_seen_label`. Comparable timestamps are checked so SeenAt cannot precede SentAt or follow an already-known ReplyAt. Canonical screenshot candidates preserve SeenBy, per-viewer receipts, read timezone, raw read label, and SeenAt source confidence.
  - authority boundary: profile online/last-seen telemetry and `✓✓` may establish broader/capture exposure state but cannot manufacture exact message-level SeenAt. Exact read telemetry establishes exposure timing only; it does not prove reply, intent, consent, selection, enactment, or automatically move relational/wall/gate/calibration state.
  - implementation chain: `44174d1`, `b687a74`, `92b5a06`, `612a6fa`, `7094a0d`, `2fb5786`, `cad3c05`, `a68ab4d`, `7b9b3b0`, `c6bbb89`, `9720eee` (all `[skip ci]`).
  - regression fixtures: `tests/test_interaction_decoder.py` pins exact single-viewer receipts, multiple viewer-specific receipts, malformed timing rejection, read-before-send/read-after-reply conflicts, mixed-timezone nonordering, and read-proof consistency; `tests/test_learning_thor_interaction.py` pins Sept. 13-style exact SeenAt persistence independently from SentAt/ReplyAt in event coverage and Action Sensor metadata.
  - verification: exact six-file transaction diff; PR mergeable; zero Actions runs across all eleven implementation/hardening/test/contract commits. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **30 — LT-AUDIT-MIG-063 — Telegram reply-target decode**
  - foundation reconciled: transaction 08 carried a loose `formal_reply_target` / `reply_to` scalar and treated its mere presence as direct evidence, but it had no first-class reply-target schema, no explicit source-metadata contract, no distinction between a named target and a resolved target message, and no durable reply-target record in migrated evidence/action metadata.
  - **2026-09-29 result:** added `MSC-TELEGRAM-REPLY-TARGET-1.0` plus package-side `MSC-LT-TELEGRAM-REPLY-METADATA-1.0`. Explicit Telegram reply metadata may establish formal reply linkage and a directed target; target labels, chronological proximity, adjacency, and cross-chat ordering cannot manufacture a formal reply target.
  - resolution discipline: target label, raw reply descriptor, optional source clock label, source confidence, optional explicit target event time, and optional target message key remain separate. A source such as `formal reply to Thor 07:04` can preserve `Thor` and `07:04` while `target_message_resolved=false` until a source-provided canonical message key actually exists; the decoder never converts a clock label or neighboring turn into a message ID.
  - source bridge: canonical Learning Thor reference text strips message-body backticks from reply metadata, emits the explicit reply descriptor separately from exact raw message text, marks `adjacency_inferred=false`, and carries source confidence into the native decoder. Legacy reviewed action-register rows remain compatible when `response_mode=formal_reply` plus an explicit `reply_to` descriptor already exists.
  - validation/authority: explicit reply metadata requires a formal-reply assertion and formal reply requires an explicit target descriptor/label/key; supplied target event time must be ISO-decodable. Established reply metadata is direct evidence of reply linkage/directed targeting only. It does not prove semantic intent, consent, partner selection, enactment, or move relational/wall/gate/calibration state.
  - persistence: Learning Thor materialization stores the complete decoded reply-target record in Evidence event coverage and Action Sensor metadata alongside, but independent from, Sent/Seen telemetry. Existing actor/target person binding remains project-scoped and does not turn reply metadata into global identity aliases.
  - implementation chain: `1accb4c`, `c046c5f`, `26caa40`, `7145e12`, `60bfb4d`, `d8a7d1e`, `747aa44`, `4bd3bfb`, `dc3dd26` (all `[skip ci]`).
  - regression fixtures: `tests/test_interaction_decoder.py`, `tests/ingest/test_learning_thor_package.py`, and `tests/test_learning_thor_interaction.py` pin explicit-metadata authority, target-label nonproof, source bridge shape, unresolved canonical message identity, and durable event/action persistence.
  - verification: exact six implementation/test files changed for the transaction before ledger closure; no GitHub Actions execution was invoked. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **31 — LT-AUDIT-MIG-064 — Ambiguous adjacency preservation**
  - foundation reconciled: transaction 30 established that only explicit Telegram reply metadata may create formal reply linkage, but an absent reply target still collapsed to generic unresolved state without preserving which nearby source messages made the sequence ambiguous. PAT-014 requires adjacency ambiguity itself to survive migration so later code cannot silently choose the nearest turn.
  - **2026-09-29 result:** added `MSC-TELEGRAM-AMBIGUOUS-ADJACENCY-1.0` via `decode_ambiguous_adjacency()`. The decoder preserves the current message key plus the ordered set of adjacent prior candidate message keys, candidate count, ambiguity state, source-order confidence, and explicit `selected_target_message_key=None` / `target_message_resolved=false` / `response_linkage_established=false` authority fields.
  - noninference law: chronological proximity alone can never establish a formal reply target. Multiple candidates produce `ambiguous_multiple_adjacent_candidates`; even a single adjacent candidate remains `single_adjacent_candidate_unresolved` until explicit reply metadata exists. The adjacency record cannot infer semantic intent, consent, or move relational state.
  - Learning Thor persistence: for non-formal-reply observations, the migration bridge preserves the contiguous preceding opposite-speaker message window in canonical source order, stopping at channel change or a same-speaker boundary. Explicit formal-reply observations bypass this ambiguity lane and remain owned by transaction-30 reply metadata. The decoded adjacency object is durably stored in Evidence event coverage and Action Sensor metadata alongside, but independent from, `telegram_reply_target`.
  - representative fixture: two Thor 11:05 DM messages followed by Els `Yea` at 11:19 with no Telegram reply metadata retain both `thor-1105-a` and `thor-1105-b` as candidates; no target message is selected and the formal reply-target record remains unestablished.
  - authority/state: relational invariants now pin that adjacency cannot establish reply linkage, ambiguous candidate sets must remain preserved, and adjacency metadata cannot independently alter relational, consent, selection, enactment, wall, gate, or calibration state.
  - implementation chain: `ef2610c`, `9209067`, `a1c4c84`, `f80409e`, `10e804d`, `992b7b9` (all `[skip ci]`).
  - regression fixtures: `tests/test_interaction_decoder.py` pins multi-candidate ambiguity and single-candidate nonresolution; `tests/test_learning_thor_interaction.py` pins candidate-set persistence plus separate unresolved formal-reply state in both event coverage and Action Sensor metadata.
  - verification: exact six-file transaction diff; PR mergeable/clean; zero Actions runs across all six implementation/test/contract commits. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **32 — LT-AUDIT-MIG-065 — Channel classification**
  - foundation reconciled: transaction 08 preserved raw channel labels, but there was no first-class topology contract and generic group labels could not distinguish private-group from big-group semantics.
  - **2026-09-29 result:** added `MSC-CHANNEL-CLASSIFICATION-1.0` in the deterministic interaction decoder. Source-declared/canonical metadata can classify `direct_dm`, `private_group`, `big_group`, and `presence`; a generic group remains `group_unspecified`, and unrecognized topology remains `unknown`. Participant count is preserved when supplied but is never used to guess private-vs-big group topology.
  - Learning Thor canonical screenshot/reference extraction now preserves `channel_type` plus `channel_source_confidence`; the raw channel label remains intact. The migration bridge carries the classification into immutable Evidence coverage and Action Sensor metadata, and direct-DM counterpart binding now keys off the explicit decoder classification rather than a loose string alias set.
  - authority boundary: channel topology is contextual evidence only. Classification alone cannot prove specific exposure, SeenAt, reply, semantic intent, consent, selection, enactment, or relational/wall/gate/calibration movement. Generic group labels fail closed instead of being promoted to a stronger topology.
  - implementation chain: `b5ed9e4`, `15d4008`, `c722d8c`, `5e7ab1f`, `3c2d668`, `643e999`, `5a8ce19` (all `[skip ci]`).
  - regression fixtures: `tests/test_interaction_decoder.py`, `tests/ingest/test_learning_thor_package.py`, and `tests/test_learning_thor_interaction.py`.
  - verification: exact seven-file implementation/test/contract diff; PR mergeable; zero Actions runs across all seven commits. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **33 — LT-AUDIT-MIG-066 — Big-group exposure nonproof**
  - foundation reconciled: transaction 08 preserved group/channel context and transaction 32 added first-class channel topology, but MSC still needed an explicit exposure record preventing big-group activity from being mistaken for person-specific viewing.
  - **2026-09-29 result:** added `MSC-TELEGRAM-EXPOSURE-1.0` in the deterministic Telegram/Evidence decoder. Big-group activity is preserved as channel context while target-specific exposure remains `big_group_specific_exposure_unresolved` unless viewer-specific source evidence identifies the target. Exact viewer receipts can establish that viewer's exposure, but group membership, group activity, participant count, or co-presence cannot.
  - migration materialization now persists the exposure decision in immutable Evidence coverage and Action Sensor metadata. A source may explicitly identify a target/person while exposure remains unresolved, preventing target metadata from silently becoming a SeenAt/view claim.
  - authority boundary: exposure evidence never proves reply, intent, consent, selection, enactment, or relational/wall/gate/calibration movement. Presence/channel context cannot manufacture message-specific viewing.
  - implementation chain: `abee118`, `8733606`, `24b79f8`, `b285356`, `ae5e64c` (all `[skip ci]`).
  - regression fixtures: `tests/test_interaction_decoder.py` and `tests/test_learning_thor_interaction.py`.
  - verification: exact five-file implementation/test/contract diff; PR mergeable; zero Actions runs across all five commits. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **34 — LT-AUDIT-MIG-067 — Direct-DM specificity**
  - foundation reconciled: transaction 08 already used direct-DM source context and transaction 32 classified it, but recipient specificity and exposure authority were not represented as separate facts.
  - **2026-09-29 result:** `MSC-TELEGRAM-EXPOSURE-1.0` now marks direct-DM sources as `recipient_scope=single_counterpart` with `specific_recipient_channel_established=true` while leaving message exposure unresolved until viewer/read evidence exists. Direct-DM specificity therefore identifies channel scope without manufacturing SeenAt or reply.
  - Learning Thor materialization resolves a missing DM target only through the explicit project relation binding, persists the bound recipient person id and binding basis into the exposure record, labels the identity scope `project_relation_only`, and records that no global identity alias was created.
  - authority boundary: direct-DM specificity cannot prove viewing, reply, intent, consent, selection, enactment, or relational/wall/gate/calibration movement.
  - implementation chain: `c1deefd`, `dcf0d8e`, `217110c`, `fc928f8`, `f7ee34e` (all `[skip ci]`).
  - regression fixtures: `tests/test_interaction_decoder.py` and `tests/test_learning_thor_interaction.py`.
  - verification: exact five-file implementation/test/contract diff; PR mergeable; zero Actions runs across all five commits. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **35 — LT-AUDIT-MIG-068 — Presence/online telemetry separation**
  - foundation reconciled: transaction 08 already treated online/last-seen context as non-message-specific, but the decoder returned only a loose presence object and Learning Thor materialization did not persist it as an explicit evidence lane.
  - **2026-09-29 result:** added `MSC-TELEGRAM-PRESENCE-1.0`. Online status, exact last-seen, coarse last-seen, raw status text, observation time, and source confidence are represented as presence context independently from message delivery/read receipts. Exact clock fields are validated rather than accepting non-time labels as normalized timestamps.
  - Learning Thor materialization now persists `telegram_presence` in Evidence coverage and Action Sensor metadata. A presence-only fixture retains `online_now` while read-receipt count stays zero, `telegram_seen_at` stays null, and exposure remains `presence_context_only`.
  - authority boundary: presence is never message-specific and cannot create SeenAt, prove reply/intent/consent/selection/enactment, or move relational/wall/gate/calibration state.
  - implementation chain: `94c5891`, `3871d98`, `e5743ac`, `704a29c`, `7049de9` (all `[skip ci]`).
  - regression fixtures: `tests/test_interaction_decoder.py` and `tests/test_learning_thor_interaction.py`.
  - verification: exact five-file implementation/test/contract diff; PR mergeable; zero Actions runs across all five commits. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **36 — LT-AUDIT-MIG-069 — Source-horizon stamping**
  - foundation reconciled: MSC runtime already froze a live `source_horizon_sequence` and EOD stored a declared `source_horizon`, but live features/dashboard outputs did not carry a structured stamp showing exactly which evidence window produced them.
  - **2026-09-29 result:** added `MSC-SOURCE-HORIZON-1.0` to the relational runtime. Each run freezes the runtime-eligible evidence set through its ingest sequence plus event-time, `AvailableToEngineAt`, and ingest-time horizons. Boot/writeback receipts, every feature output, every dashboard section, and run-state metadata carry the same structured stamp.
  - late-recovered safety: the stamp preserves event-time horizon separately from knowledge/availability horizon, so a source recovered later can be placed at its historical EventTime without pretending it was known earlier.
  - formal EOD now requires the verified runtime horizon stamp, persists it through writeback verification/head promotion/next-day checkpoint data, and ignores runtime-ineligible historical migration rows when checking whether the live event-ledger horizon advanced.
  - authority boundary: horizon metadata describes the included source window only; it does not itself move relational state or upgrade evidence authority.
  - implementation chain: `3b57de0`, `e2635aa`, `947fdb8`, `753a129`, `ee81ea0` (all `[skip ci]`).
  - regression fixtures: `tests/test_relational_runtime_controller.py` and `tests/test_relational_eod.py`.
  - verification: exact five-file implementation/test/contract diff; PR mergeable; zero Actions runs across all five commits. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **37 — LT-AUDIT-MIG-070 — Screenshot archive linkage**
  - foundation reconciled: transaction 08 already preserved screenshot/reference provenance, transaction 14 provided immutable content-addressed source bytes, transaction 15 provided exact source/occurrence identity, and transaction 19 provided provenance lineage; the missing capability was an explicit resolver from canonical screenshot filename references to those archived source identities.
  - **2026-09-30 result:** added `MSC-SCREENSHOT-ARCHIVE-LINK-1.0`. After all Learning Thor package members are staged, Ingest resolves canonical screenshot references against the complete job, stores the exact artifact id/path, source identity, evidence anchor, and immutable archive descriptor on the screenshot artifact, and injects resolved archive refs into canonical interaction-decode sections before projection.
  - uncertainty disposition: filename text alone is never authoritative. A unique job-scoped filename match links to exact source identity; missing or duplicate filename matches stay `unresolved_missing_filename` / `unresolved_ambiguous_filename` with candidate ids and no invented source identity.
  - downstream disposition: screenshot archive refs are carried into raw screenshot interaction observations/episodes and persisted through Evidence coverage and Action Sensor metadata. Derived records may reference archived screenshots but cannot rewrite immutable source bytes or source identity.
  - implementation chain: `42f64cf`, `81ac9db`, `9f8278d`, `c054b40`, `964b22c` (all `[skip ci]`).
  - regression fixtures: `tests/ingest/test_screenshot_archive_linkage.py` and `tests/test_learning_thor_interaction.py`.
  - verification: exact five-file implementation/test/contract diff; PR mergeable; zero Actions runs across all five commits. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **38 — LT-AUDIT-MIG-071 — Contextual telemetry low-weight lane**
  - foundation reconciled: transaction 08 already preserved raw screenshot/context provenance and later Evidence Governor work separated source tier, duplicate credit, presence, exposure, and channel semantics. The missing capability was a durable governor decision that keeps weak contextual telemetry low-authority even when its provenance is direct.
  - **2026-09-30 result:** added `MSC-EVIDENCE-CONTEXTUAL-TELEMETRY-1.0`. Explicit music/Spotify, presence/online/last-seen, and social-hint telemetry is routed to `low_weight_contextual` with `weight_class=low` while preserving its independent source-tier decision.
  - source-tier separation: a direct UI observation may remain Tier 1 provenance while still being context-only semantically. Tier 1 therefore cannot promote presence/music/social hints into stronger behavioral evidence.
  - numeric discipline: the source project defines this lane qualitatively, not with a canonical numeric coefficient. MSC stores `numeric_weight=null` and `numeric_weight_invented=false` rather than fabricating a coefficient.
  - authority boundary: contextual telemetry may corroborate context but cannot independently establish specific message viewing, reply, intent, consent, selection, enactment, relational movement, wall movement, gate movement, or calibration movement; derived/presentation layers cannot promote the lane.
  - persistence: Ingest stores the governor descriptor for explicitly classified contextual telemetry, and Learning Thor interaction materialization persists the same decision through Evidence coverage/event metadata and Action Sensor metadata. Existing presence separation remains intact.
  - implementation chain: `4cf3f83`, `a9ac7b7`, `0266249`, `7825687`, `ee87e11`, `b3583af`, `3cffabd` (all `[skip ci]`).
  - regression fixtures: `tests/ingest/test_contextual_telemetry_governance.py`, `tests/ingest/test_source_tier_assignment.py`, and `tests/test_learning_thor_interaction.py`.
  - verification: exact seven-file implementation/test/contract diff; PR mergeable; zero Actions runs across all seven commits. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **39 — LT-AUDIT-MIG-072 — Tier-2 longitudinal report lane**
  - foundation reconciled: transaction 08 preserved source/project provenance and transaction 18 established authoritative source-tier assignment; the relational store already contained a native Context/Manual `context_records` lane. The missing capability was a Learning Thor adapter that recognizes explicitly labeled user longitudinal reports, preserves their own Tier-2 provenance independently from the container artifact, and materializes reviewed reports into that native manual-prior store.
  - **2026-09-30 result:** added `MSC-LT-LONGITUDINAL-REPORT-CANDIDATE-1.0` extraction and `MSC-LEARNING-THOR-CONTEXT-MATERIALIZATION-1.0`. Only explicit longitudinal/user-report/manual-context markers inside Daily Growth Tracker artifacts create a candidate; ordinary tracker prose is not guessed into the lane.
  - source-tier disposition: the report itself is assigned authoritative `tier2` with basis `direct_report_or_context`. That report-level tier is independent from the surrounding tracker artifact's container tier and is never silently promoted to Tier 1.
  - native destination: owner-approved reports materialize idempotently into relational `context_records` under `learning_thor_user_longitudinal_report` provenance with exact section text + SHA-256. The approval path returns after Context/Manual materialization so the same report is not duplicated into generic Learning memory.
  - authority boundary: Tier-2 longitudinal reports are manual priors, not direct observation or hidden-state truth. They cannot independently raise R/S, prove romance/exclusivity/partner choice/consent/enactment, or mutate counterpart, wall, gate, calibration, evidence-event, or Action Sensor state. Stronger claims require separate corroborating direct evidence.
  - implementation chain: `19176ad`, `6607229`, `48878ba`, `a31e0fb`, `98c9543`, `be39af7`, `dd71e28`, `5cf8a34`, `8560bd5` (all `[skip ci]`).
  - regression fixtures: `tests/test_learning_thor_context.py`, `tests/ingest/test_ingest_content_analysis.py`, and `tests/test_learning_thor_adapters.py`.
  - verification: exact eight-file implementation/test/contract diff; PR mergeable; zero Actions runs across all nine commits. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **40 — LT-AUDIT-MIG-261 — Conversation-derived supplement preservation**
  - foundation reconciled: transaction 08 preserved split-package/control-source bytes and provenance, transaction 14 supplied immutable content-addressed archive identity, and transaction 18 supplied source-tier authority. The missing capability was a durable provenance distinction between a conversation-reconstructed supplement and the absent original standalone artifact.
  - **2026-09-30 result:** added `MSC-LT-CONVERSATION-RECOVERY-1.0`. Recognized Learning Thor conversation-recovery controls are staged as `CONVERSATION_DERIVED_SUPPLEMENT` under `project/learning-thor/conversation-recovery`, with explicit recovery scope/canonical source label, `raw_source=false`, and `evidence_credit=none`.
  - identity disposition: the content hash/source identity belongs only to the supplement bytes. Metadata explicitly records that the original standalone artifact is absent/unidentified, the supplement bytes are not original artifact bytes, and the supplement may not claim the original artifact hash or timestamp.
  - source-tier disposition: conversation-recovery supplements are authoritative Tier 3 derived provenance (`derived_or_model_source`) even inside a trusted repaired package; trusted package membership does not upgrade them to direct evidence.
  - downstream disposition: the recovery descriptor persists through artifact metadata, World state, Learning source metadata, extracted Memory tagging, and generic Learning document/structure candidates. Recovery supplements do not create training candidates or System Definition candidates merely because recovered conversation text contains architecture-like language.
  - split-repair disposition: optional growth-repair/cross-era conversation supplements remain preserved when a verified split package is rebuilt, while the repaired artifact continues to state that no original standalone identity was established.
  - implementation chain: `e4b4706`, `b828668`, `5c3a454`, `a85d1b5`, `475656d`, `bc83610`, `9304467`, `82d2839`, `127abe7`, `b2fbe14` (all `[skip ci]`).
  - regression fixtures: `tests/ingest/test_learning_thor_package.py`, `tests/ingest/test_learning_thor_split_package_repair.py`, `tests/ingest/test_source_tier_assignment.py`, and `tests/test_learning_runtime.py`.
  - verification: exact eight-file implementation/test/contract diff; Ingest route contract parses as valid JSON; PR mergeable; zero Actions runs across all ten commits. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.

### Wave — B — Runtime, heads, persistence, EOD lifecycle

Transactions **41–68**. Exact source evidence, MSC destination, foundation hints, and parity test live in the forensic coverage ledger.

**2026-09-30 ledger reconciliation:** `PR33-LEARNING-THOR-FORENSIC-COVERAGE.md` is ahead of this build-ledger checkbox block and contains durable completed receipts for transactions 44–58. Those checkboxes are repaired below without re-executing the transactions. Transaction 59 is completed in this continuation; the next sequential cursor is transaction 60. Transaction 317 remains a valid out-of-order source-lock receipt and does not affect the sequential cursor.

- [x] **41 — LT-AUDIT-MIG-019 — Local-day rollover**
  - foundation reconciled: transactions 02–05 already supplied Boot Manifest service ownership, current-head lineage, verified runtime/writeback checkpoints, and migrated EOD/next-day checkpoint inputs. Native `cold_start` already advanced `relational_runtime_heads.local_date`, but rollover status/semantics were implicit and the Daily State/Event Register stages falsely appeared complete.
  - **2026-09-30 result:** added explicit `MSC-RELATIONAL-DAY-ROLLOVER-1.0` control-plane resolution with three states: `INITIALIZE`, `SAME_DAY`, and `ROLLOVER`.
  - monotonicity: invalid ISO dates and requested dates earlier than the persisted runtime head fail closed with `MSC-RC-DAY-ROLLOVER-001`; the source-project pinned-prior-day failure remains mapped to `GE2-ROLLOVER-001`.
  - new-day semantics: a true rollover opens a fresh observation window with `current_day_status=OPEN`; the prior day is `baseline_only`, prior-day evidence is not backfilled as current-day evidence, unresolved branches are preserved by non-mutation, and analytics remain forbidden before the boot receipt.
  - same-day semantics: repeated boots on the active date return `SAME_DAY` and reuse the current observation window rather than creating a false rollover.
  - scope boundary: transaction 41 records date/rollover state only. `CREATE_OR_LOAD_CURRENT_DAY_DAILY_STATE` and `CREATE_OR_LOAD_CURRENT_DAY_EVENT_REGISTER` now report explicit `PARTIAL`/deferred state, leaving persistent Daily State and Event Register implementation to transactions 43 and 44. Prior formal EOD resolution remains transaction 42.
  - visibility: rollover state is persisted in runtime metadata, emitted in the `RESOLVE_LOCAL_DATE` pre-analytic stage, boot/writeback receipt payloads, verification checks, and the required `DAY_ROLLOVER_STATUS` dashboard section.
  - regression fixtures: first boot initialization, same-day reuse, next-day rollover, backward-date rejection, deferred Daily State/Event Register ownership, fresh-window/no-backfill rules, and head-date advancement in `tests/test_relational_runtime_controller.py`.
  - implementation chain: `98a0811`, `51c89ad`, `8dc3b87` (all `[skip ci]`).
  - verification: exact three-file implementation/test/contract delta; Relational route contract parses as valid JSON; PR mergeable; zero Actions runs across all three commits. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **42 — LT-AUDIT-MIG-020 — Prior formal EOD resolution**
  - foundation reconciled: transactions 02–05 already supplied exact Boot Manifest service ownership, current-head/runtime lineage, verified runtime/writeback checkpoints, and historical-safe migrated EOD closes plus next-day checkpoints. Transaction 41 made local-day rollover explicit; transaction 42 now makes prior-formal-close authority explicit without taking over canonical current-head work from transaction 45.
  - **2026-09-30 result:** added `MSC-RELATIONAL-PRIOR-FORMAL-EOD-1.0` resolution metadata owned by `DayRolloverManager`.
  - selection rule: choose the latest frozen/verified formal close with `close_date < current local_date` across native MSC EOD and validated migrated Learning Thor EOD lanes; native is retained on an exact-date tie, matching existing deterministic resolver behavior.
  - source authority: native rows come only from frozen `eod_closes`; migrated rows enter only through the transaction-05 exact EOD 1.2 writeback/promotion/checkpoint validation path. Selected origin remains explicit as `native_verified_formal_close` or `migrated_legacy_source`.
  - current-day exclusion: a formal close dated the current local day can remain visible to current formal-head resolution but is never used as the **prior** formal EOD for that same day.
  - missing-state semantics: absence of a prior formal close is explicit `NO_PRIOR_FORMAL_EOD` / pre-analytic `NO_OP`, not fabricated history and not a boot error by itself.
  - freeze semantics: the prior formal close is a frozen reference; late-recovered evidence may create addenda/reanalysis elsewhere but does not rewrite the prior formal EOD as though later evidence were known at close.
  - visibility: the resolution receipt is emitted in `RESOLVE_PREVIOUS_FORMAL_EOD`, native/migrated origin remains visible in the selected record, boot/writeback receipts carry the resolution, and runtime verification confirms the selected close strictly precedes the run date.
  - regression fixtures: missing-prior `NO_OP`, native next-day resolution, same-day formal-close exclusion, and migrated next-day resolution in `tests/test_relational_runtime_controller.py`, `tests/test_relational_eod.py`, and `tests/test_learning_thor_eod_close.py`.
  - implementation chain: `e8cd9a5`, `1e8c49f`, `4a0f20f`, `95373c1`, `92c5fca`, `dff9e6c` (all `[skip ci]`).
  - verification: exact five-file implementation/test/contract delta; Relational route contract parses as valid JSON; PR mergeable; zero Actions runs across all six commits. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **43 — LT-AUDIT-MIG-021 — Current Daily State load/create**
  - foundation reconciled: transactions 02–05 supplied the runtime/head/EOD lineage, transaction 41 made local-day rollover explicit, and transaction 42 made prior formal EOD authority explicit. Transaction 43 replaces the previously deferred Daily State pre-analytic stage with a durable native store.
  - **2026-09-30 result:** added `MSC-RELATIONAL-DAILY-STATE-1.0` backed by `relational_daily_states`, unique per `relation_id + local_date`.
  - state shape: `OPEN/CLOSED` status plus durable `morning_telemetry`, `objectives`, `observations`, and `unknowns`; new days initialize these current-day fields empty rather than copying yesterday.
  - create/load semantics: a missing current-day state is created `OPEN`; repeated same-day boots load the same state id and preserve existing contents; a persisted `CLOSED` state is loaded without silently reopening it.
  - baseline lineage: Daily State captures the selected prior formal EOD id/date/origin once at creation as baseline-only lineage. Same-day loads never silently rebind that starting baseline even if a prior close appears later.
  - rollover coherence: `day_rollover.current_day_status` is rebound to the authoritative persisted Daily State status after load/create, and consistency verification fails with `MSC-RC-DAILY-STATE-001` if the two disagree.
  - persistence hardening: `_init_tables()` upgrades already-created Daily State tables with the added prior-close date/origin columns, avoiding stale SQLite schema after an incremental deploy.
  - runtime visibility: Daily State is persisted before analytics, carried in runtime metadata and boot/writeback receipts, emitted as `PASS` by `CREATE_OR_LOAD_CURRENT_DAY_DAILY_STATE`, and verified during readback.
  - scope boundary: Current-Day Event Register remains explicitly deferred/`PARTIAL` and owned by transaction 44; transaction 43 does not implement event-register persistence or EOD Daily State closure/update behavior.
  - regression fixtures: first/new-day create, same-day reuse without reset, CLOSED-state load without reopen, next-day prior-EOD baseline provenance, no prior-day observation carryover, baseline non-rebinding after late prior-close appearance, Daily State/rollover status coherence, and transaction-44 Event Register deferral.
  - implementation chain: `1d1bf13`, `6d5ed91`, `23dcfcd`, `69a4bbb`, `28cfddf`, `2494dfb`, `d5c19ae`, `d7b5a2d`, `01ca9af`, `47619ae`, `1377e37`, `8175e71`, `df71cc4`, `2b53402` (all `[skip ci]`).
  - verification: exact four-file implementation/test/contract delta; no stale Daily-State-deferred assertions remain; Relational route contract parses as valid JSON; PR mergeable; zero Actions runs across all fourteen commits. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **44 — LT-AUDIT-MIG-022 — Current-Day Event Register load/create**
  - foundation to reconcile, not auto-close: transaction(s) 02–05
- [x] **45 — LT-AUDIT-MIG-023 — Canonical head resolution**
  - foundation to reconcile, not auto-close: transaction(s) 02–05
- [x] **46 — LT-AUDIT-MIG-024 — Head supersession tracking**
  - foundation to reconcile, not auto-close: transaction(s) 02–05
- [x] **47 — LT-AUDIT-MIG-025 — Artifact anti-staleness resolution**
  - foundation to reconcile, not auto-close: transaction(s) 02–05
- [x] **48 — LT-AUDIT-MIG-026 — Stale runtime-head self-heal**
  - foundation to reconcile, not auto-close: transaction(s) 02–05
- [x] **49 — LT-AUDIT-MIG-027 — Boot manifest loading**
  - foundation to reconcile, not auto-close: transaction(s) 02–05
- [x] **50 — LT-AUDIT-MIG-028 — Execution plan loading**
  - foundation to reconcile, not auto-close: transaction(s) 02–05
- [x] **51 — LT-AUDIT-MIG-029 — Feature registry loading**
  - foundation to reconcile, not auto-close: transaction(s) 02–05
- [x] **52 — LT-AUDIT-MIG-030 — Enabled-feature dispatch**
  - foundation to reconcile, not auto-close: transaction(s) 02–05
- [x] **53 — LT-AUDIT-MIG-031 — Explicit no-data status emission**
  - foundation to reconcile, not auto-close: transaction(s) 02–05
- [x] **54 — LT-AUDIT-MIG-032 — Pre-analytic boot receipt**
  - foundation to reconcile, not auto-close: transaction(s) 02–05
- [x] **55 — LT-AUDIT-MIG-033 — Analytics boot gate**
  - foundation to reconcile, not auto-close: transaction(s) 02–05
- [x] **56 — LT-AUDIT-MIG-034 — Ordered analytic stage execution**
  - foundation to reconcile, not auto-close: transaction(s) 02–05
- [x] **57 — LT-AUDIT-MIG-035 — Transactional PREPARE**
  - foundation to reconcile, not auto-close: transaction(s) 02–05
- [x] **58 — LT-AUDIT-MIG-036 — Commit invariant validation**
  - foundation to reconcile, not auto-close: transaction(s) 02–05
- [x] **59 — LT-AUDIT-MIG-037 — Atomic COMMIT/ABORT**
  - foundation reconciled: transactions 02–05 supplied migration/runtime lineage and transactions 57–58 supplied the exact staged PREPARE set plus fail-closed invariant validation. Transaction 59 installs the mutation authority that resolves that validated set as one COMMIT or ABORT.
  - **2026-09-30 result:** added `MSC-RELATIONAL-PERSISTENCE-TRANSACTION-1.0` owned by `RuntimePersistenceManager`. A validation PASS now enters persistence stage 3 `COMMIT_OR_ABORT`; the manager re-verifies durable PREPARE/validation identities and hashes plus all eight component hashes before any mutation.
  - atomic commit semantics: the exact eight prepared components are applied under one SQLite transaction/savepoint, together with the Current-Day Event Register processed-horizon update and runtime-head event-horizon update. Successful state is `COMMIT/COMMITTED`, PREPARE becomes `COMMITTED_PENDING_READBACK`, and runtime head becomes `PERSISTENCE_COMMITTED_PENDING_READBACK`.
  - abort semantics: changed invariants, missing commit targets, or apply-time exceptions resolve `ABORT/ABORTED`; the savepoint rolls back partial component mutations, PREPARE becomes `ABORTED`, the run fails with `MSC-RC-PERSISTENCE-COMMIT-001`, the head becomes `PERSISTENCE_ABORTED`, and no post-commit stages or WRITEBACK receipt execute.
  - authority/immutability: `RuntimePersistenceManager` is the sole native commit authority for the prepared runtime/derived component set; raw evidence is immutable. The legacy post-commit stage surface remains for compatibility/reporting but has no committed-component mutation authority.
  - durable lineage: `relational_persistence_transactions` records prepare/validation ids and hashes, component hashes, applied set, before/after component state, decision/status, error, metadata, and transaction SHA-256; `relational_committed_component_state` records current committed payloads with run/transaction lineage.
  - scope boundary: transaction 60 still owns post-commit readback; 61 health reconciliation; 62 receipt coherence; 63 full persistence journal; 64 idempotent retry. Transaction 59 deliberately leaves `readback_verified=false`.
  - regression fixtures: exact eight-component successful commit plus forced mid-apply failure proving savepoint rollback, empty applied set, unchanged committed before/after state, zero post-commit stages, and zero WRITEBACK receipts.
  - implementation/test/contract chain: `3e0f5f7`, `f8b2f3b`, `42ed1af`, `01f9bf2`, `ba60952`, `5ce8a82`, `f5a1331`, `851600d`, `c47d957` (all `[skip ci]`).
  - verification: Relational route contract JSON parsed successfully after the transaction-59 contract update; branch implementation/test/contract surfaces were re-read; all nine transaction-59 commits have zero associated PR workflow runs. Executable-checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **60 — LT-AUDIT-MIG-038 — Post-commit readback**
  - foundation reconciled: transactions 02–05 supplied runtime/writeback lineage, transaction 57 supplied the exact PREPARE set, transaction 58 supplied fail-closed commit validation, and transaction 59 supplied the atomic COMMIT/ABORT boundary. Transaction 60 installs the required read-side verification after COMMIT.
  - **2026-09-30 result:** added `MSC-RELATIONAL-PERSISTENCE-READBACK-1.0` owned by `RuntimePersistenceManager`, backed by `relational_persistence_readbacks`. The former `READBACK_VERIFY_ALL` count-only placeholder now performs a durable re-read of committed runtime state.
  - readback coverage: re-reads the durable transaction, PREPARE, validation, all eight committed components, Current-Day Event Register, and runtime head; verifies exact component set/hash/payload lineage, local date, formal-EOD pointer, processed/runtime horizons, temporal horizon agreement, and the committed-pending-readback head state.
  - success state: PASS persists an immutable readback hash/receipt, marks PREPARE `READBACK_VERIFIED_PENDING_HEALTH`, propagates `readback_verified=true` through PREPARE/validation/transaction metadata, and advances the runtime head to `PERSISTENCE_READBACK_VERIFIED_PENDING_HEALTH`.
  - failure state: committed-state divergence persists `BLOCKED`, preserves source mismatch code `GE2-WRITEBACK-001` where date/horizon invariants fail, emits native `MSC-RC-PERSISTENCE-READBACK-001`, marks PREPARE/head blocked, and halts before health reconciliation and WRITEBACK receipt creation.
  - scope boundary: health-state reconciliation remains transaction 61; receipt-coherence transaction 62; persistence journal transaction 63; idempotent retry transaction 64.
  - regression fixtures: successful durable readback plus a forced post-COMMIT committed-component hash corruption proving BLOCKED readback, no `RECONCILE_HEALTH` stage, and zero WRITEBACK receipts.
  - implementation/test/contract chain: `2dfea80`, `d25fbf1`, `df10ab0`, `9af8906` (all `[skip ci]`).
  - verification: Relational route-contract JSON parsed successfully; branch implementation/test/contract surfaces were re-read for the new readback schema/table/gate/fixtures; all four implementation commits have zero associated PR workflow runs. Executable-checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **61 — LT-AUDIT-MIG-039 — Health-state reconciliation**
  - foundation reconciled: transactions 02–05 supplied runtime/writeback lineage, transaction 59 supplied atomic committed component state, and transaction 60 supplied verified post-commit readback. Transaction 61 installs the recovered post-readback HealthReconciler boundary from Writeback v1.1 / Regression Run 03.
  - **2026-09-30 result:** added `MSC-RELATIONAL-HEALTH-RECONCILIATION-1.0` owned by `HealthReconciler`, backed by `relational_health_reconciliations`; the former `RECONCILE_HEALTH` placeholder is replaced with durable reconciliation.
  - verified-state semantics: every one of the exact eight committed/readback-verified persistence components becomes `PASS_VERIFIED_READBACK`; a verified component may not remain `PENDING_VALIDATION` or `PATCHED_PENDING_VALIDATION`.
  - live-gate distinction: automatic next-day rollover, automatic genuinely-new-event writeback, and automatic EOD-head promotion/readback remain separately `PENDING_LIVE_VALIDATION` rather than erasing completed static/readback verification.
  - re-read semantics: reconciliation immediately re-reads its durable health record and runtime-head state and requires both to match the written reconciliation before continuation.
  - success state: PASS records an immutable reconciliation hash, sets `health_reconciled=true`, advances the runtime head to `HEALTH_RECONCILED_PENDING_RECEIPT`, and carries reconciliation state into runtime metadata/WRITEBACK payload.
  - failure state: verified/pending contradiction emits recovered `GE2-STATE-RECONCILE-001`, persists BLOCKED health state, marks the runtime head `HEALTH_RECONCILIATION_BLOCKED`, and halts before `WRITE_FINAL_RUN_RECEIPT` and before WRITEBACK receipt creation.
  - scope boundary: receipt-coherence remains transaction 62; persistence journal transaction 63; idempotent retry transaction 64.
  - regression fixtures: successful exact-component reconciliation plus a forced `staged_health_state=PENDING_VALIDATION` contradiction proving BLOCKED reconciliation and zero final WRITEBACK receipts.
  - implementation/test/contract chain: `4a796a9`, `9ed17b5`, `34543de`, `a6ef0a2` (all `[skip ci]`).
  - verification: Relational route contract JSON parsed successfully at v1.19.0; branch implementation/test/contract surfaces were re-read for the new health schema/table/stage/fixtures and authority partition; all four implementation commits have zero associated PR workflow runs. Executable-checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **62 — LT-AUDIT-MIG-040 — Receipt-coherence invariant**
  - foundation reconciled: transactions 02–05 supplied runtime/writeback lineage, transaction 60 supplied durable post-commit readback, and transaction 61 supplied health reconciliation. Transaction 62 installs the recovered Writeback v1.2 / Regression 04 final receipt-pointer coherence invariant.
  - **2026-09-30 result:** added `MSC-RELATIONAL-RECEIPT-COHERENCE-1.0` owned by `ReceiptReconciler`, backed by `relational_receipt_coherences`; the final WRITEBACK lifecycle now has an explicit durable coherence gate.
  - source invariant: MSC maps Runtime State latest verified receipt to `relational_runtime_runs.writeback_receipt_id` and Writeback State latest commit receipt to `relational_runtime_heads.latest_writeback_receipt_id`; both must equal the same durable final receipt id.
  - receipt lifecycle: WRITEBACK is first persisted as `PENDING_COHERENCE`, both pointer surfaces are written, and ReceiptReconciler re-reads receipt/run/head plus prior health reconciliation before PASS is allowed.
  - success state: exact pointer equality creates an immutable PASS coherence record, embeds it into the final WRITEBACK payload, marks `WRITE_FINAL_RUN_RECEIPT` PASS, and permits the existing final run/head PASS transition.
  - failure state: stale receipt-pointer disagreement emits recovered `GE2-RECEIPT-COHERENCE-001`, persists BLOCKED coherence plus BLOCKED WRITEBACK receipt/stage, marks the runtime head `RECEIPT_COHERENCE_BLOCKED`, and prevents run PASS. The blocked receipt is intentionally retained because the defect is detectable only after receipt creation.
  - readback enforcement: final consistency verification re-reads the durable WRITEBACK/coherence rows, recomputes the coherence hash, validates payload embedding and stage detail, and requires both MSC receipt-pointer surfaces to equal the authoritative receipt.
  - scope boundary: persistence journal remains transaction 63; idempotent retry transaction 64.
  - regression fixtures: successful receipt coherence plus a forced stale runtime receipt pointer proving BLOCKED durable receipt/coherence/final stage and failed run.
  - implementation/test/contract chain: `c6e0511`, `dd48603`, `69463b4` (all `[skip ci]`).
  - verification: Relational route contract JSON parsed successfully at v1.20.0; branch implementation/test/contract surfaces were re-read for the new receipt-coherence schema/table/lifecycle/fixtures; all three implementation commits have zero associated PR workflow runs. Executable-checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **63 — LT-AUDIT-MIG-041 — Persistence journal**
  - foundation reconciled: transactions 02–05 supplied runtime/writeback lineage, transactions 59–62 supplied the atomic commit, readback, health reconciliation, and final receipt-coherence chain that the recovered journal records. Transaction 63 installs the append-only native Journal state store.
  - **2026-09-30 result:** added `MSC-RELATIONAL-PERSISTENCE-JOURNAL-1.0` owned by `Journal`, backed by `relational_persistence_journal`; the native runtime now records source-shaped commit-receipt and readback-verification history rather than relying only on mutable current pointers.
  - source parity: every successful run appends `COMMIT_RECEIPT` then `READBACK_VERIFICATION`, carrying receipt/date/type, source horizon, boot receipt, applied write set, persistence lineage hashes, verification checks, and remaining live gates.
  - append-only semantics: entries use a relation-scoped monotonic sequence and previous-entry SHA-256 chain. Cross-run history extends the prior run's final journal hash rather than replacing or resetting journal state.
  - lifecycle boundary: journal persistence occurs after receipt coherence succeeds but before final run PASS; a missing/failed journal therefore prevents a successful runtime completion without rewriting the already-coherent WRITEBACK receipt.
  - partial failure semantics: if verification-entry append fails after the commit entry is durable, the commit record remains for forensics/recovery, the run fails with `MSC-RC-PERSISTENCE-JOURNAL-001`, and the runtime head becomes `PERSISTENCE_JOURNAL_BLOCKED`.
  - readback enforcement: final consistency verification requires exactly two successful-run entries, exact record order/types, consecutive sequence/hash-chain integrity across prior runs, exact receipt/transaction/hash lineage, all verification checks true, and live-gate parity.
  - regression fixtures: successful two-record append; two-run 1/2→3/4 chain continuity; forced second-record append failure preserving the first record; and durable record tampering detected by hash recomputation.
  - scope boundary: idempotent retry remains transaction 64 and crash recovery remains transaction 65; journal metadata explicitly keeps retry semantics inactive.
  - implementation/test/contract chain: `c59b75d`, `d1a8e7a`, `56c0408`, `b114ce8` (all `[skip ci]`).
  - verification: Relational route contract JSON parsed successfully at v1.21.0; branch implementation/test/contract surfaces were re-read for append-only journal semantics, hash-chain continuity, partial failure, tamper detection, and transaction-64 deferral; all four implementation commits have zero associated PR workflow runs. Executable-checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **64 — LT-AUDIT-MIG-042 — Idempotent retry**
  - foundation reconciled: transaction 59 supplied the durable global COMMIT/ABORT decision, transaction 63 supplied the append-only persistence journal, and recovered RC7 architecture requires transaction idempotency keys with idempotent retries. Transaction 64 installs Recovery-owned decision replay.
  - **2026-09-30 result:** added `MSC-RELATIONAL-PERSISTENCE-RETRY-1.0` plus durable `relational_persistence_idempotency` and `relational_persistence_retries` state. Every atomic persistence decision now registers a stable key bound to relation/run/PREPARE identity, PREPARE SHA-256, transaction id/hash, and COMMIT/ABORT decision.
  - retry semantics: Recovery reads the caller key, durable decision registry, original persistence transaction, and original journal. It replays the already-durable decision rather than invoking RuntimePersistenceManager COMMIT again.
  - no-double-apply boundary: retry produces zero new persistence transactions, zero component mutation, zero journal records, and zero replayed participant notifications. Repeating the same retry returns the same persisted retry result.
  - outcomes: complete committed runs return `IDEMPOTENT_COMMIT_REPLAY_COMPLETE`; committed runs with incomplete downstream recovery return `IDEMPOTENT_COMMIT_REPLAY_RECOVERY_PENDING`; durable aborts return `IDEMPOTENT_ABORT_REPLAY`.
  - invalid-key behavior: unbound/wrong keys fail with `MSC-RC-PERSISTENCE-RETRY-001` before any retry/transaction/component/journal mutation.
  - regression fixtures: forced post-commit journal failure + two identical retries proving unchanged transaction/component/journal counts and one persisted retry result; forced atomic ABORT replay with zero apply; wrong-key zero-side-effect rejection; successful-run key registration without performing a retry.
  - scope boundary: transaction 64 does not complete interrupted transaction work. Retry results explicitly retain `crash_recovery_completed=false`; Recovery Coordinator crash completion remains transaction 65.
  - implementation/test/contract chain: `c54c274`, `800f178`, `e2e5194`, `0d6dfa4` (all `[skip ci]`).
  - verification: Relational route contract JSON parsed successfully at v1.22.0; branch implementation/test/contract surfaces were re-read for stable identity registration, durable-decision replay, duplicate retry deduplication, no-double-apply semantics, invalid-key rejection, and transaction-65 deferral; all four implementation commits have zero associated PR workflow runs. Executable-checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **65 — LT-AUDIT-MIG-043 — Crash recovery completion**
  - foundation reconciled: transaction 59 supplied the durable global COMMIT/ABORT decision, transaction 64 supplied idempotency-bound decision replay, and recovered RC7 architecture requires participant completion to recover from the durable decision rather than rerunning the transaction. Transaction 65 installs the RecoveryCoordinator completion boundary.
  - **2026-09-30 result:** added `MSC-RELATIONAL-PERSISTENCE-RECOVERY-1.0` plus durable `relational_persistence_recoveries`; Recovery Coordinator binds an interrupted run through the idempotency registry and re-reads the original durable transaction as immutable authority.
  - COMMIT recovery: reconstructs durable PREPARE/validation/transaction state, resumes only missing readback/health/final-receipt/coherence/journal participants, reuses already-complete participant state, and never invokes the atomic transaction again.
  - partial journal semantics: an existing COMMIT_RECEIPT journal entry is preserved byte-for-byte by id/hash and only the missing READBACK_VERIFICATION entry is appended.
  - recovered acceptance: restored COMMIT runs update final dashboard receipt state and run/head state, then must pass the existing full relational consistency verifier before recovery can complete. Any verifier failure is forced back to run FAIL with `MSC-RC-PERSISTENCE-RECOVERY-001` and head `PERSISTENCE_RECOVERY_BLOCKED`.
  - ABORT recovery: confirms zero applied participants, finalizes the original failure/head state, and performs no component, receipt, readback, or journal application.
  - idempotent recovery receipt: one hash-verified recovery result exists per idempotency key/run/transaction; duplicate recovery requests return the same result. Existing transaction-64 retry state is linked to the recovery completion without changing its original replay semantics.
  - mutation boundary: `transaction_reapplied=false`, `durable_decision_rewritten=false`, `raw_evidence_mutated=false`, and `formal_eod_mutated=false`.
  - regression fixtures: crash immediately after durable COMMIT; crash after only the journal COMMIT_RECEIPT; crash immediately after durable ABORT; wrong recovery identity; all preserve the no-double-apply boundary.
  - scope boundary: Formal EOD freeze remains transaction 66 and is not mutated by Recovery Coordinator.
  - implementation/test/contract chain: `9156222`, `bd8c7a5`, `d9f1e32`, `6633ec6`, `c876c82`, `066921a` (all `[skip ci]`).
  - verification: Relational route contract JSON parsed successfully at v1.23.0; branch implementation/test/contract surfaces were re-read for durable-decision authority, missing-participant-only recovery, partial-journal completion, ABORT no-apply behavior, wrong-identity rejection, fail-closed consistency validation, and transaction-66 deferral; all six implementation/contract commits have zero associated PR workflow runs. Executable-checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **66 — LT-AUDIT-MIG-044 — Formal EOD freeze**
  - foundation reconciled: existing EOD reconciliation already produced primitive frozen closes, immutable snapshots, formal-head promotion, and close readback; transaction 66 adds the missing first-class immutable formal-freeze receipt required by the recovered Master Wall formal EOD artifacts.
  - **2026-09-30 result:** added `MSC-RELATIONAL-FORMAL-EOD-FREEZE-1.0` owned by `FormalClose`, backed by `relational_formal_eod_freezes`; EOD coordinator state advances to `MSC-RELATIONAL-EOD-1.3`.
  - freeze identity: exact relation/date, primitive close id, immutable snapshot id, verified runtime run id, source-horizon sequence/stamp, snapshot SHA-256, formal freeze policy, and canonical freeze SHA-256 are durable and read back.
  - source parity: formal chronology is explicitly `FROZEN / FORMAL EOD CHRONOLOGY`; later same-day evidence is `HISTORICAL_ADDENDUM_ONLY`; silent same-day rewrite is forbidden; unsourced remainder is not treated as negative non-contact evidence.
  - readback semantics: the coordinator re-reads the primitive frozen close, immutable snapshot, full formal EOD record, and freeze receipt; both snapshot/freeze hashes are recomputed and all identities must agree.
  - immutability behavior: exact duplicate close calls deduplicate to the same verified freeze; conflicting same-day reclose with a different snapshot/source horizon is rejected before mutation.
  - late evidence behavior: later-recovered same-day non-live historical evidence does not change the formal close id, frozen source horizon, snapshot hash, or freeze hash.
  - tamper behavior: freeze-hash corruption is detected by `verify_formal_freeze` and prevents silent acceptance on a later close invocation.
  - scope boundary: transaction 66 owns only Formal EOD freeze semantics. Next-day boot checkpoint remains transaction 67; late-evidence versioned addendum remains transaction 68.
  - regression fixtures: immutable freeze/readback, late-evidence no-rewrite, conflicting-reclose rejection, and freeze-tamper detection.
  - implementation/test/contract chain: `769ad75`, `1196b8f`, `f818cb2`, `6c1980b`, `882c01d`, `832bf30` (all `[skip ci]`).
  - verification: Relational route contract JSON parsed successfully at v1.24.0; branch implementation/test/contract surfaces were re-read for freeze identity hashing, immutable snapshot/formal-record readback, no silent rewrite, and transaction-67/68 deferral; all six implementation/contract commits have zero associated PR workflow runs. Executable-checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **67 — LT-AUDIT-MIG-045 — Next-day boot checkpoint**
  - foundation reconciled: transaction 66 supplied the immutable formal EOD freeze and existing runtime boot already resolved prior formal heads/current-day state. Transaction 67 replaces the old minimal PREPARED marker with the recovered Learning Thor checkpoint lifecycle and makes CheckpointBuilder authoritative.
  - **2026-09-30 result:** added `MSC-RELATIONAL-NEXT-DAY-BOOT-CHECKPOINT-1.0` backed by `relational_next_day_boot_checkpoints`; EOD reconciliation state advances to `MSC-RELATIONAL-EOD-1.4`.
  - READY build: verified formal close now creates one hashed next-local-day checkpoint containing prior close/date, formal freeze/snapshot hashes, frozen source horizon, required boot actions, canonical head context, weekly/calibration carry context, unresolved items, open cross-day branches, and source-compatible opening instruction.
  - source parity: output exposes source-style `date` alongside native `local_date`; READY/PREPARED source semantics converge on native READY after durable freeze/readback. The boot lifecycle terminates in `CONSUMED_PASS`.
  - carry rules: prior-day observations are not copied, frozen prior state is not reopened, late prior-day silence is not invented as non-contact, and only explicit open branches/unresolved state are carried.
  - consumption boundary: after durable BOOT receipt readback and before analytics authorization, runtime validates checkpoint hash/freeze/prior formal head, current-day Daily State/Event Register, and explicit timeline/live-wall/weekly/calibration head states, then atomically marks the checkpoint `CONSUMED_PASS`.
  - consumed result: stores original consuming run id, BOOT receipt id/time, required actions, prior formal EOD identity, carried branches, and initialized native ids; BOOT receipt/run metadata embed the same result.
  - one-shot semantics: later same-day cold starts reuse the already-consumed checkpoint and preserve the original consumed run/receipt/time instead of consuming twice.
  - failure semantics: tampered or incoherent checkpoint fails with `MSC-RC-NEXT-DAY-CHECKPOINT-001`, leaves checkpoint READY/unconsumed, changes runtime head to `NEXT_DAY_CHECKPOINT_BLOCKED`, blocks BOOT receipt, and prevents feature/analytics execution.
  - runtime verification: normal consistency verification recomputes the original READY checkpoint hash and validates durable `CONSUMED_PASS` plus BOOT receipt/run-metadata linkage.
  - scope boundary: late-evidence versioned addendum remains transaction 68 / Historian; checkpoint consumption never reopens frozen prior history.
  - regression fixtures: READY checkpoint/readback; successful next-day consumption with open-branch carry; same-day one-shot reuse; tamper block before analytics.
  - implementation/test/contract chain: `d401380`, `a392a91`, `2575c15`, `269f970`, `227e261`, `515ec44`, `e986b7f`, `073a8e6`, `de1cc4b` (all `[skip ci]`).
  - verification: Relational route contract JSON parsed successfully at v1.25.0; branch implementation/test/contract surfaces were re-read for READY build, source date alias, `CONSUMED_PASS` before analytics, one-shot reuse, branch/no-observation carry restrictions, BOOT embedding, runtime consistency verification, tamper blocking, and transaction-68 deferral; all nine implementation/test/contract commits have zero associated PR workflow runs. Executable-checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **68 — LT-AUDIT-MIG-046 — Late-evidence versioned addendum**
  - foundation reconciled: transaction 06 already provides provenance-bearing bitemporal historical events in the non-live `migrated_legacy_derivation` lane; transactions 66–67 freeze formal EOD history and preserve the addendum-only policy. Transaction 68 adds the missing Historian state mechanism without reopening those foundations.
  - **2026-09-30 result:** added `MSC-RELATIONAL-LATE-EVIDENCE-ADDENDUM-1.0` / `MSC-RC-LATE-EVIDENCE-ADDENDUM-001`, owned by `LateEvidenceHandler` and backed by `relational_late_evidence_addenda`.
  - eligibility: addenda require an immutable formal freeze for the same relation/local date; the referenced event must belong to that frozen date and have an ingest sequence strictly beyond the frozen `source_horizon_sequence`. Evidence already inside the frozen horizon fails closed.
  - version lineage: first qualifying event creates v1; each distinct later event creates the next version, links the prior addendum, preserves prior versions inactive, and carries a cumulative ordered evidence-id set. Same-event retry is idempotent.
  - integrity/readback: each addendum SHA-256 binds the formal freeze id/hash, formal close id, frozen source horizon, version/prior-version identity, new event, cumulative evidence ids, and latest ingest sequence. Verification rechecks hash, freeze policy/lineage, event date/horizon membership, and version ancestry.
  - non-mutation boundary: source evidence, `EventTime`, `AvailableToEngineAt`, event origin, and `runtime_eligible` are referenced but never changed; the formal close, immutable snapshot, freeze hash, and frozen source horizon remain untouched.
  - authority boundary: transaction 68 records only the versioned addendum envelope. It performs neither reanalysis nor historical reconstruction; the broader Historical-addendum-after-late-source behavior remains transaction 86 / Late History Handler.
  - API/visibility: added `GET /api/relational/historian/addenda` and `POST /api/relational/historian/addenda`; Relational route contract advances to v1.26.0 with explicit frozen-history and source-evidence restrictions.
  - regression fixtures: v1→v2 with unchanged freeze/event runtime flags; same-event idempotency; rejection of already-known evidence; addendum-hash tamper detection.
  - implementation/test/contract chain: `b16edfe`, `3bef050`, `6e75ce2`, `d1684f5`, `f9b9a5a` (all `[skip ci]`); forensic close receipt `7e9fdf8`.
  - verification: Relational route contract JSON parsed successfully at v1.26.0; branch implementation/test/API/contract surfaces were re-read for version lineage, frozen-horizon binding, source/runtime-eligibility immutability, idempotency, tamper detection, and transaction-86 deferral; all five implementation/test/contract commits have zero associated PR workflow runs. Executable-checkout validation remains deferred in this connector-only environment rather than falsely claimed.

### Wave — C — Temporal learning, branches, historian

Transactions **69–91**. Exact source evidence, MSC destination, foundation hints, and parity test live in the forensic coverage ledger.

- [x] **69 — LT-AUDIT-MIG-073 — Sent→reply latency**
  - foundation reconciled: transaction 06 supplied bitemporal historical chronology and MSC already had a generic temporal sample store, but Sweep 02 correctly marked CAP-073 only partially migrated because generic callers had to supply latency manually and the source-specific provenance/uncertainty semantics were missing.
  - **2026-09-30 result:** added `MSC-RELATIONAL-SENT-REPLY-LATENCY-1.0` / `MSC-RC-SENT-REPLY-LATENCY-001`, with first-class `relational_sent_reply_latency_samples` and an idempotent `sent_to_reply_latency` projection into normal temporal persistence.
  - source parity: `GE_Temporal_Learning.json` remains provisional. Same-context sent→reply values are derived from explicit paired EventTimes, but the aggregate retains source state `GROWING_CONTEXTUAL_SAMPLE_SET_DO_NOT_MERGE_WITH_POST_VIEW`, `stable_window=UNRESOLVED`, and no SeenAt/post-view merge.
  - derivation/uncertainty: explicit sent/reply ids and pairing basis are mandatory; reply-before-send fails closed; fully known participant direction must form a reverse reply pair; ambiguous pairing remains `UNKNOWN` and non-eligible with no latency.
  - censored elapsed boundary: explicit excluded/censored pairs preserve gross elapsed for audit while leaving latency null, matching the source overnight-return guardrail without implementing availability/sleep inference ahead of transactions 71–72.
  - provenance/source tier: sent/reply source refs, revisions, evidence-unit ids, EventTime, AvailableToEngineAt, origin, and tiers are preserved. Derived tier uses the weaker governed tier and can never upgrade evidence authority.
  - authority boundary: timing cannot infer intent, override gates, mutate raw evidence, or move relational state. Seen→reply remains transaction 70; automated availability censoring 71; sleep 72; work/training 73; travel 74.
  - API/visibility: added `GET/POST /api/relational/temporal/sent-reply`; `GET /api/relational/runtime/temporal-model?sample_kind=sent_to_reply_latency` returns the first-class model. Relational route contract advances to v1.27.0.
  - regression fixtures: source-style 5/1/2/3/2 minute DM series => median 120 seconds while still provisional; Tier1+Tier2 => derived Tier2 with unchanged evidence rows; ambiguous pair => UNKNOWN/no latency; explicit cross-day 7h25 censored return => gross elapsed only; duplicate pair dedupe; generic temporal persistence projection verified.
  - implementation/test/contract chain: `46cea64`, `83ce356`, `4b80c23`, `c439a4b`, `700057f`, `d7d1fce` (all `[skip ci]`); forensic close receipt `320ced3`.
  - verification: route-contract JSON parsed at v1.27.0; branch surfaces were re-read for first-class derivation, provenance, conservative source-tier handling, ambiguity/censoring, post-view separation, persistence integration, and transaction-70–74 deferral; all six implementation/test/contract commits have zero associated PR workflow runs. Executable-checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **70 — LT-AUDIT-MIG-074 — Seen→reply latency**
  - foundation reconciled: transaction 06 supplied bitemporal evidence and earlier work supplied Telegram read-receipt decoding plus generic `post_view_latency` storage, but Sweep 02 correctly marked CAP-074 partially migrated because there was no first-class proof that a runtime sample came from exact message-specific SeenAt telemetry.
  - **2026-09-30 result:** added `MSC-RELATIONAL-SEEN-REPLY-LATENCY-1.0` / `MSC-RC-SEEN-REPLY-LATENCY-001`, with `relational_seen_reply_latency_samples` and an idempotent `post_view_latency` projection into normal temporal persistence.
  - exact SeenAt authority: samples require source evidence carrying `telegram_read_receipts` with exact message-specific read telemetry. Presence-derived, checkmark-derived, inferred, or timezone-unresolved SeenAt is rejected.
  - source parity: exact 1-minute and 0-minute samples remain `PROVISIONAL_LOW_N`, `stable_window=UNRESOLVED`, and separate from sent→reply timing. With those two source samples, median is 30 seconds and observed range 0–60 seconds.
  - chronology/direction: SeenAt cannot precede send; reply cannot precede SeenAt; known participant direction must form a reverse reply pair; channel ambiguity is not guessed.
  - no-reply boundary: SeenAt without a reply is not converted into completed latency; availability/censoring interpretation remains transaction 71.
  - provenance/source tier: read-receipt bundle and sent/reply evidence remain immutable; refs, revisions, timing clocks, origins, AvailableToEngineAt, and tiers are preserved. Derived tier uses the weaker governed tier and never upgrades authority.
  - authority boundary: read timing does not move relational state, infer intent, or override gates. Availability censoring remains 71; sleep 72; work/training 73; travel 74.
  - compatibility/API: legacy generic post-view modeling remains fallback when no first-class exact SeenAt sample exists. Added `GET/POST /api/relational/temporal/seen-reply`; post-view temporal-model GET resolves first-class samples when available. Route contract advances to v1.28.0.
  - regression fixtures: exact 60/0-second source pair; presence/checkmark/timezone-unresolved rejection; immutable Tier2 evidence plus generic persistence projection and duplicate dedupe; SeenAt-after-reply chronology rejection.
  - implementation/test/contract chain: `cf3e15c`, `edb9f29`, `da1d766`, `ef6ba29`, `2fc2029`, `50faa47` (all `[skip ci]`); forensic close receipt `6aff0fd`.
  - verification: route-contract JSON parsed at v1.28.0; branch surfaces were re-read for exact SeenAt gating, source 1/0-minute parity, chronology, provenance, no sent→reply merge, no-reply exclusion, persistence compatibility, and transaction-71–74 deferral; all six implementation/test/contract commits have zero associated PR workflow runs. Executable-checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **71 — LT-AUDIT-MIG-075 — Availability censoring**
  - foundation reconciled: transaction 06 supplied bitemporal evidence placement and transactions 69–70 supplied first-class latency lanes, but Sweep 02 correctly marked CAP-075 partially migrated because MSC had no persistent Availability Model to turn explicit availability evidence into a bitemporally valid censoring state.
  - **2026-09-30 result:** added `MSC-RELATIONAL-AVAILABILITY-CENSORING-1.0` / `MSC-RC-AVAILABILITY-CENSORING-001`, with durable `relational_availability_boundaries` and `relational_availability_censoring`.
  - explicit-boundary rule: availability state is created only from governed source evidence plus explicit `OPEN`/`CLOSED` classification. Boundary time comes from source EventTime; text and silence are not auto-classified.
  - bitemporal knowledge rule: every assessment requires a knowledge cutoff. EventTime places the boundary historically; AvailableToEngineAt controls whether the boundary is visible to that knowledge view. Later-known availability evidence cannot retroactively enter an earlier assessment.
  - source parity: the Sept. 15 16:45 explicit availability closure, known by the 16:46 source horizon, censors the 16:45→19:59 interval. The same interval viewed at 16:45:30 remains UNKNOWN because the closure was not yet engine-available.
  - state semantics: CLOSED overlap => `CENSORED` / latency-ineligible; explicitly OPEN full interval => `UNCENSORED_EXPLICITLY_AVAILABLE`; missing explicit context => `UNKNOWN`; contradictory simultaneous availability boundaries => `UNKNOWN`.
  - uncertainty guardrails: silence alone never creates unavailability or sleep. Availability does not prove willingness, relational contraction, intent, consent, or hidden state.
  - provenance/source tier: raw evidence remains immutable; source refs/revisions/evidence units, origin, runtime eligibility, EventTime, AvailableToEngineAt, and tiers are preserved. Assessment tier is conservative across applicable boundaries; deterministic boundary-horizon fingerprints provide idempotent replay.
  - authority boundary: sleep-window logic remains transaction 72; work/training regime 73; travel regime 74; cross-day branch persistence 75. Transaction 71 does not perform those classifications.
  - API/visibility: added `GET/POST /api/relational/temporal/availability-boundaries` and `GET/POST /api/relational/temporal/availability-censoring`. Relational route contract advances to v1.29.0.
  - regression fixtures: Sept. 15 explicit closure; AvailableToEngineAt pre/post-cutoff behavior; silence/no-boundary UNKNOWN; OPEN→CLOSED interval behavior; contradictory boundary preservation; immutable source evidence; boundary and assessment idempotency.
  - implementation/test/contract chain: `edbbecb`, `af2847a`, `cebbb70`, `3c4c024`, `b9956d6`, `46638c3`, `3a2eb03` (all `[skip ci]`); forensic close receipt `a95b246`.
  - verification: route-contract JSON parsed at v1.29.0; branch surfaces were re-read for explicit-boundary-only state, knowledge-cutoff gating, silence/contradiction uncertainty, source immutability, conservative source-tier handling, idempotency, and transaction-72–75 deferral; all seven implementation/test/contract commits have zero associated PR workflow runs. Executable-checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **72 — LT-AUDIT-MIG-076 — Sleep-window handling**
  - foundation reconciled: transaction 06 supplied bitemporal evidence placement and transaction 71 supplied explicit availability boundaries, but Sweep 02 correctly marked CAP-076 partially migrated because MSC still could not distinguish explicitly sleep-classified availability from generic CLOSED/offline context or persist a sleep window against a pending branch.
  - **2026-09-30 result:** added `MSC-RELATIONAL-SLEEP-WINDOW-1.0` / `MSC-RC-SLEEP-WINDOW-001`, with durable `relational_sleep_windows` and `relational_sleep_window_assessments`.
  - explicit sleep-start rule: only an existing governed CLOSED availability boundary explicitly classified as bedtime/sleep may start a sleep window. Generic CLOSED availability, offline status, silence, and probable-sleep context do not become exact sleep.
  - source parity: Sept. 15 16:45 `I'm home, sleepy time` + `Bai` is accepted as explicit bedtime/sleep closure, so later silence may be sleep-explained. The Sept. 14 19:07→Sept. 15 02:32 overnight DM retains its source-level offline/probable-sleep availability censoring without inventing an exact sleep-start timestamp.
  - bitemporal window rule: sleep EventTime places the window while AvailableToEngineAt gates when it is knowable. Open/closed versions are preserved; later end evidence does not rewrite an earlier knowledge view.
  - wake/end rule: `EXPLICIT_SLEEP_END` may close a window exactly when source evidence supports it; `EXPLICIT_AWAKE_BY_EVENT` is only an upper bound proving the subject awake no later than that event and is not converted into an exact wake time.
  - pending-branch rule: explicit sleep overlap yields `CENSORED_BY_EXPLICIT_SLEEP_WINDOW`; gross elapsed is latency-ineligible and silence is not negative nonresponse. Missing explicit sleep remains `UNKNOWN_SLEEP_CONTEXT`, and contradictory explicit wake bounds remain UNKNOWN rather than being silently resolved.
  - provenance/source tier: source evidence and availability boundaries remain immutable; start/end refs, revisions, evidence units, origins, EventTime, AvailableToEngineAt, runtime eligibility, and tiers are preserved. Derived tier is conservative and deterministic fingerprints make window/assessment retries idempotent.
  - authority boundary: transaction 72 does not infer work/training regime (73), travel regime (74), persist cross-day branch state (75), resolve branches (76), infer intent/relational contraction, or modify Boundary/Consent gates.
  - API/visibility: added `GET/POST /api/relational/temporal/sleep-windows` and `GET/POST /api/relational/temporal/sleep-window-assessments`. Relational route contract advances to v1.30.0.
  - regression fixtures: explicit Sept. 15 bedtime overlap; pre/post AvailableToEngineAt cutoff; generic offline/CLOSED rejection; `AWAKE_BY` upper-bound semantics with Tier1→Tier2 conservative tier; immutable source evidence; window/assessment dedupe; contradictory end evidence preserved as UNKNOWN.
  - implementation/test/contract chain: `80e47d9`, `c5680c3`, `9962fcd`, `dd7dce3`, `0bc991d`, `2a50ca3` (all `[skip ci]`); forensic close receipt `c0c7744`.
  - verification: route-contract JSON parsed at v1.30.0 with all four sleep-window API routes; branch surfaces were re-read for explicit-sleep-only classification, knowledge-cutoff gating, awake-by upper-bound semantics, no silence/offline promotion, source immutability, conservative source-tier handling, contradiction/idempotency, and transaction-73–76 deferral; all six implementation/test/contract commits have zero associated PR workflow runs. Executable-checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **73 — LT-AUDIT-MIG-077 — Work/training regime handling**
  - foundation reconciled: transaction 06 supplied bitemporal evidence placement and the temporal stack already carried free-form context-regime labels, but Sweep 02 correctly marked CAP-077 partially migrated because MSC lacked a governed first-class Regime Model for explicit work/training schedule context.
  - **2026-09-30 result:** added `MSC-RELATIONAL-WORK-TRAINING-REGIME-1.0` / `MSC-RC-WORK-TRAINING-REGIME-001`, with durable `relational_work_training_regimes` and `relational_work_training_regime_assessments`.
  - source reconciliation: the primary temporal JSON does not hard-code a work schedule, so MSC does not invent one. Governed source evidence supplies explicit schedule edges; the representative Sept. 14 fixture uses Thor's 07:04 first-day-of-training announcement and 16:59 return-home/end-of-training report.
  - explicit classification rule: WORK/TRAINING/WORK_TRAINING regimes require a matching explicit start classification and governed evidence event. Message text, silence, ordinary work mentions, or missing context cannot silently create a regime.
  - bitemporal rule: EventTime places start/end edges while each edge's AvailableToEngineAt independently controls knowledge. A reconstructed CLOSED interval still appears active in an earlier knowledge view when the start was known but its later end was not; future end evidence cannot leak backward.
  - context semantics: explicit overlap yields `WORK_TRAINING_REGIME_CONTEXT` plus normalized `work`, `training`, or `work_training`; no explicit overlap remains `UNKNOWN_REGIME_CONTEXT`. Contradictory explicit end evidence remains UNKNOWN.
  - timing/availability guardrail: work/training context preserves raw timing observations but does not prove unavailability, create an availability boundary, run availability censoring, or turn elapsed silence into negative nonresponse. Cross-regime baseline comparison is blocked unless later model logic explicitly governs it.
  - provenance/source tier: raw evidence remains immutable; refs, revisions, evidence units, EventTime, AvailableToEngineAt, origins, runtime eligibility, and source tiers are preserved. Derived authority is conservative and deterministic fingerprints provide idempotent regime/assessment replay.
  - authority boundary: travel regime remains transaction 74; cross-day branch persistence 75; branch resolution 76. Transaction 73 does not infer those states, mutate branch state, infer intent/relational contraction, or change Boundary/Consent gates.
  - API/visibility: added `GET/POST /api/relational/temporal/work-training-regimes` and `GET/POST /api/relational/temporal/work-training-regime-assessments`. Relational route contract advances to v1.31.0.
  - regression fixtures: Sept. 14 explicit training interval; start knowledge pre/post cutoff; closed historical reconstruction without future-end leakage; mismatched classification rejection; open→closed version/dedupe behavior; contradictory end evidence UNKNOWN; immutable source evidence and no availability-boundary side effect.
  - implementation/test/contract chain: `52aaf87`, `809eb3d`, `5b89c3b`, `daa87c9`, `ac9c649`, `44c7295`, `6a91d3f` (all `[skip ci]`); forensic close receipt `0c7bd05`.
  - verification: route-contract JSON parsed at v1.31.0 with all four work/training regime API routes; branch surfaces were re-read for explicit schedule classification, independent start/end knowledge gating, no future-end leakage, raw-evidence immutability, conservative source-tier handling, no automatic unavailability/censoring, contradiction/idempotency, and transaction-74–76 deferral; all seven implementation/test/contract commits have zero associated PR workflow runs. Executable-checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **74 — LT-AUDIT-MIG-078 — Travel regime handling**
  - foundation reconciled: transaction 06 supplied bitemporal evidence placement and transaction 73 established the first-class Temporal Regime Model pattern, but Sweep 02 correctly marked CAP-078 partially migrated because MSC still lacked governed travel-mode state and travel-specific timing/availability boundaries.
  - **2026-09-30 result:** added `MSC-RELATIONAL-TRAVEL-REGIME-1.0` / `MSC-RC-TRAVEL-REGIME-001`, with durable `relational_travel_regimes` and `relational_travel_regime_assessments`.
  - source reconciliation: the primary temporal JSON does not hard-code a travel itinerary, so MSC does not invent one. Governed timeline evidence supplies explicit travel context; the representative Sept. 13 fixture has Els on the ferry by 03:25 and still actively messaging in DM at 10:32–10:47 while travel continues. Sept. 19 independently repeats active cross-channel ferry context.
  - explicit mode rule: TRAVEL/DRIVE/FERRY/FLIGHT/RAIL/BUS/TRANSIT require governed evidence plus a matching explicit start classification. Message text, silence, location names, or destination references do not silently create travel state.
  - bitemporal/version rule: EventTime places travel edges while each edge's AvailableToEngineAt independently gates knowledge. Open/closed versions are preserved, and earlier views prefer the open version until end evidence is known so future end state/version identity cannot leak backward.
  - context semantics: explicit overlap yields `TRAVEL_REGIME_CONTEXT` with `travel_<mode>` or `travel_multimodal`; no explicit overlap remains `UNKNOWN_TRAVEL_CONTEXT`. Contradictory explicit end evidence remains UNKNOWN.
  - timing/availability guardrail: travel preserves raw timing observations and permits active messaging during travel. It does not prove unavailability, create an availability boundary, run availability censoring, or turn elapsed silence into negative nonresponse. Unsupported cross-regime baseline comparison remains blocked.
  - timezone guardrail: supplied timestamp offsets remain authoritative. Travel handling does not infer destination timezone, rewrite offsets, or create a timezone transition from a place/travel-mode mention.
  - provenance/source tier: raw evidence remains immutable; refs, revisions, evidence units, EventTime, AvailableToEngineAt, origins, runtime eligibility, and source tiers are preserved. Derived authority is conservative and deterministic fingerprints provide idempotent regime/assessment replay.
  - authority boundary: cross-day branch persistence remains transaction 75 and branch resolution transaction 76. Transaction 74 does not perform either, infer intent/relational contraction, or change Boundary/Consent gates.
  - API/visibility: added `GET/POST /api/relational/temporal/travel-regimes` and `GET/POST /api/relational/temporal/travel-regime-assessments`. Relational route contract advances to v1.32.0.
  - regression fixtures: Sept. 13 ferry-open regime with active DM and no availability side effect; Sept. 19 delayed-knowledge ferry start; mismatched mode rejection; closed historical reconstruction without future-end leakage; open→closed version/dedupe with earlier-view open preference; contradictory end evidence UNKNOWN; Tier1→Tier2 conservative authority.
  - implementation/test/contract chain: `f06ca19`, `eb2845a`, `3f63adc`, `e91de55`, `3b86e7f`, `4e80e54`, `d24a6a2` (all `[skip ci]`); forensic close receipt `a060963`.
  - verification: route-contract JSON parsed at v1.32.0 with all four travel regime API routes; branch surfaces were re-read for explicit mode classification, active messaging during travel, independent start/end knowledge gating, open-version preference, no automatic unavailability/censoring, timestamp-offset preservation/no timezone inference, conservative source-tier handling, contradiction/idempotency, and transaction-75–76 deferral; all seven implementation/test/contract commits have zero associated PR workflow runs. Executable-checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **75 — LT-AUDIT-MIG-079 — Cross-day branch persistence**
  - foundation reconciled: transaction 06 supplied bitemporal event placement and EOD already carried caller-supplied `open_cross_day_branches` JSON, but Sweep 02 correctly marked CAP-079 partially migrated because MSC lacked a governed Branch Manager store tying branch identity, pending state, source evidence, close horizon, checkpoint carry, and durable readback together.
  - **2026-09-30 result:** added `MSC-RELATIONAL-CROSS-DAY-BRANCH-1.0` / `MSC-RC-CROSS-DAY-BRANCH-001`, with durable `relational_pending_branches` and `relational_cross_day_branch_carries`.
  - source reconciliation: the representative Sept. 14 19:07 Thor DM remained single-check/unseen at the 20:10 formal close, so it crosses the day boundary as an OPEN pending branch, not negative evidence. Els's later Sept. 15 return belongs to the next day's chronology while preserving the original Sept. 14 SentAt and frozen prior-day state.
  - registration rule: native branch state requires a governed relation-scoped source event, explicit branch kind, explicit pending basis, explicit non-empty resolution condition, relation-consistent originator/awaiting identities, and channel consistency. Unread/pending is not rejection.
  - close-horizon rule: only OPEN branches whose runtime-eligible source lies within the frozen source ingest horizon and whose AvailableToEngineAt is known by the close cutoff can enter that formal close. Unknown/late branches are excluded with explicit reasons and cannot be backfilled.
  - EOD/checkpoint integration: governed OPEN branches are automatically snapshotted into the EOD record and next-day checkpoint and receive durable `CARRIED_OPEN` receipts with readback verification. Branch state remains OPEN after carry.
  - checkpoint integrity: governed next-day checkpoint branch IDs, fingerprints, and source-event IDs verify back against the durable Branch Manager store. Tamper/missing-store mismatch fails verification while later legitimate resolution can still change branch status without invalidating the historical identity.
  - compatibility boundary: caller-supplied `open_cross_day_branches` remains supported only as compatibility data. Native entries carry `governed_branch_store=true`; compatibility entries are explicitly false, and fingerprint-shaped legacy JSON cannot create native branch authority.
  - multi-day/idempotency rule: an unresolved branch can carry repeatedly across distinct formal closes while remaining OPEN; identical same-close persistence deduplicates while preserving one carry record per close.
  - runtime/API visibility: `CROSS_DAY_PENDING_BRANCH` now reads the governed OPEN branch store. Added `GET/POST /api/relational/temporal/pending-branches` and `GET /api/relational/temporal/cross-day-branch-carries`. Relational route contract advances to v1.33.0.
  - provenance/authority: EventTime/SentAt, AvailableToEngineAt, source refs/revisions/evidence units/origin, ingest sequence, runtime eligibility, and source tier remain preserved; raw evidence stays immutable. Transaction 75 has no branch-resolution method, does not rewrite prior formal EOD, does not invent late prior-day non-contact, and leaves all matching-evidence resolution to transaction 76.
  - regression fixtures: Sept. 14 unseen-DM registration/dedupe; close knowledge-horizon exclusion/next-day visibility; mandatory resolution condition; runtime feature store visibility; repeated multi-day carries; EOD automatic governed carry; next-day checkpoint durable-store tamper detection; legacy fingerprint-shaped JSON remaining compatibility-only.
  - implementation/test/contract chain: `4f2402a`, `afe5c9e`, `64d9a70`, `ce549fe`, `316d56a`, `4f186b7`, `8ca26c1`, `c44cf1d`, `c39d6e1`, `92f6023`, `e7143e5`, `041486a`, `1967c4f`, `eb16608`, `d1cae8f`, `bf0c6f6` (all `[skip ci]`); forensic close receipt `5bfc4bd`.
  - verification: route-contract JSON parsed at v1.33.0; Branch Manager tables/methods, EOD auto-snapshot/persistence, durable checkpoint identity checks, compatibility/native authority markers, runtime feature state, three API routes, and eight regression fixtures were statically re-read; no `resolve_*branch` method exists and transaction 76 remains the resolution owner. All sixteen implementation/test/contract commits have zero associated PR workflow runs. Executable-checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **76 — LT-AUDIT-MIG-080 — Branch resolution**
  - foundation reconciled: transaction 75 supplied governed pending-branch registration, formal-close carry, checkpoint persistence, and immutable carry receipts, but intentionally left the current-state OPEN→RESOLVED transition to CAP-080.
  - **2026-09-30 result:** added durable `relational_branch_resolutions` under `MSC-RELATIONAL-CROSS-DAY-BRANCH-1.0` / `MSC-RC-CROSS-DAY-BRANCH-001`; Branch Manager now records one authoritative resolution and atomically transitions the current branch from OPEN to RESOLVED.
  - source reconciliation: Sept. 14 19:07 Thor DM remained pending/unseen at formal close; Els's Sept. 15 02:32 direct reply resolves that branch in Sept. 15 chronology while preserving the original Sept. 14 SentAt and frozen prior-day state.
  - matching rule: resolution evidence must be same-relation, runtime-eligible, no earlier than branch open, authored by the awaited person, permitted by the stored resolution condition, and explicitly linked to the source event/branch by default. Arbitrary later messages cannot close branches.
  - supported resolution kinds: VERIFIED_SEEN, DIRECT_REPLY, FOLLOW_THROUGH, FUTURE_ROUTE_OCCURRED, EXPOSURE_CONFIRMED. Direct reply/read-state exposure uses the tighter original-sender target check; explicitly linked follow-through/future-route evidence may target elsewhere.
  - exact-seen rule: DIRECT_REPLY confirms exposure by reply EventTime but leaves exact SeenAt UNKNOWN; only a VERIFIED_SEEN resolving event establishes an exact SeenAt from its own source EventTime.
  - historical integrity: current branch state may become RESOLVED, but prior CARRIED_OPEN receipts, checkpoint hash/identity, and frozen EOD open-branch payload remain unchanged. Later resolution never rewrites prior formal EOD or invents prior-day noncontact.
  - NO_MATCH semantics: non-runtime-eligible, disallowed-kind, pre-branch, wrong-actor/target, unlinked, or disallowed cross-channel evidence returns NO_MATCH without branch mutation or EOD rewrite.
  - idempotency/authority: same event/kind replay deduplicates; once one authoritative resolution exists, different later evidence cannot replace it. Derived resolution tier uses the conservative weakest branch/resolution-event source tier; raw evidence remains immutable.
  - API/visibility: added `GET/POST /api/relational/temporal/branch-resolutions`. Relational route contract advances to v1.34.0.
  - authority boundary: transaction 75 remains registration/carry owner; transaction 76 owns branch resolution only and does not recompute availability/sleep/regime state, infer intent/relational contraction, or alter Boundary/Consent gates.
  - regression fixtures: Sept. 14→15 direct reply with exact-SeenAt uncertainty, unchanged source/carry rows and dedupe; unlinked later message NO_MATCH; wrong-kind NO_MATCH; verified exact-seen resolution; later second reply cannot replace first resolution; post-EOD resolution preserves frozen checkpoint/EOD state.
  - implementation/test/contract chain: `e8522a1`, `f84990c`, `9e9fa2a`, `b3703e5`, `6b0bbcb`, `86dfec5` (all `[skip ci]`); forensic close receipt `e8634b4`.
  - verification: route-contract JSON parsed at v1.34.0; resolution persistence/methods, condition/link/target guards, exact-SeenAt handling, prior-carry immutability, NO_MATCH behavior, five runtime fixtures, one EOD frozen-history fixture, and two API routes were statically re-read; all six implementation/test/contract commits have zero associated PR workflow runs. Executable-checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **77 — LT-AUDIT-MIG-081 — Calendar-locked cross-era alignment**
  - foundation reconciled: transaction 06 supplied the bitemporal/historian foundation and MSC already had immutable dated snapshots, but Sweep 02 correctly marked CAP-081 partially migrated because there was no first-class Comparison Engine record enforcing the Learning Thor calendar-lock contract across historical/live eras.
  - **2026-09-30 result:** added `MSC-RELATIONAL-CALENDAR-ALIGNMENT-1.0` / `MSC-RC-CALENDAR-ALIGNMENT-001`, with durable `relational_calendar_alignments` owned by Historian / Comparison Engine.
  - source rule: C06 defines `H(d)` and `C(d)` on the same calendar date. Primary alignment therefore requires the same month/day across distinct years and rejects silent phase-shift/similar-stage substitution.
  - identity rule: both snapshots must exist in the same relation, be distinct, and have supplied calendar dates exactly matching their persisted `as_of_time` dates; historical year must precede current year.
  - era/lane preservation: snapshot IDs, content hashes, model epochs, measurement architectures, snapshot kinds/architectures, and coordinate coverage are persisted separately; the Historian does not copy/recompute wall values or mutate either lane.
  - cross-architecture rule: legacy historical and R6 current snapshots may be structurally aligned when calendar-locked, but their measurement architectures remain distinct and no hidden conversion is performed by CAP-081.
  - partial-history rule: shared, historical-only, and current-only coordinate keys are explicit. Missing/UNKNOWN historical numerics do not block structural alignment and are never fabricated.
  - integrity/idempotency: deterministic alignment fingerprinting deduplicates identical pair replay; readback revalidates era order, calendar key, relation/date identity, snapshot hashes, model epochs, measurement architectures, coverage partitions, alignment status, fingerprint, and authority boundaries. Both snapshot tamper and alignment-record tamper are detectable.
  - authority boundary: transaction 77 records only the aligned pair; `Gap(d)=C(d)-H(d)` belongs to transaction 78, gap velocity to 79, morphology comparison to 80. No evidence creation, outcome-fit calibration, or historical/live lane mutation occurs here.
  - API/visibility: added `GET/POST /api/relational/historian/calendar-alignments`. Relational route contract advances to v1.35.0.
  - regression fixtures: 2025-09-22↔2026-09-22 calendar lock with `MSC-MUAC-0.2`→`MSC-MUAC-0.3_R6` identity preservation and partial coordinate coverage; silent 09-22↔09-23 rejection; snapshot/date mismatch rejection; lane/value immutability; snapshot tamper detection; alignment-record fingerprint tamper detection.
  - implementation/test/contract chain: `9233604`, `c0544f2`, `928666a`, `080245a`, `5a4c320`, `8a9b054` (all `[skip ci]`); forensic close receipt `33f435d`.
  - verification: route-contract JSON parsed at v1.35.0; alignment persistence/methods, same-month-day gate, era/date identity, snapshot/hash and architecture preservation, coverage partitions, fingerprint integrity, six Historian fixtures, and two API routes were statically re-read; no gap-calculation method was introduced and transaction 78 remains the gap-arithmetic owner. All six implementation/test/contract commits have zero associated PR workflow runs. Executable-checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **78 — LT-AUDIT-MIG-082 — Gap calculation**
  - foundation reconciled: transaction 06 supplied the Historian/cross-era foundation and transaction 77 supplied the governed calendar-locked historical/current pair, but Sweep 02 still recorded the CAP-082 MSC equivalent as UNKNOWN and required a native paired-vector analytics implementation.
  - **2026-09-30 result:** added `MSC-RELATIONAL-GAP-CALCULATION-1.0` / `MSC-RC-GAP-CALCULATION-001`, with durable `relational_gap_calculations` owned by Historian / Comparison Engine.
  - source rule: C06 defines `Gap(d)=C(d)-H(d)`. CAP-082 consumes a verified transaction-77 calendar alignment and never independently chooses eras or applies a phase shift.
  - arithmetic rule: only exact shared `node.coordinate` keys are subtractable, using canonical persisted snapshot `value` directly as `current - historical`; no `live_value` fallback, coordinate remap, or hidden cross-architecture conversion is allowed.
  - partial-history rule: union coverage is preserved. Missing coordinates and unavailable/non-numeric values remain explicit unresolved statuses rather than invented numbers; result state is `GAP_COMPLETE`, `GAP_PARTIAL`, or `GAP_UNAVAILABLE`.
  - identity/architecture preservation: alignment ID/fingerprint, both snapshot IDs/hashes, calendar dates, and both measurement architectures are persisted. A legacy `MSC-MUAC-0.2` historical state can be compared to an R6 current state only on identical keys with both architectures left intact.
  - integrity/idempotency: deterministic gap fingerprints cover alignment identity, snapshot hashes, policy, and coordinate results. Existing results must pass full readback verification before dedupe; tampered alignment/source/result/fingerprint state fails closed rather than becoming duplicate authority.
  - authority boundary: transaction 78 creates analytics only; it creates no evidence, recomputes no source snapshot, mutates neither lane, performs no outcome-fit calibration, and leaves gap velocity to transaction 79 and morphology comparison to transaction 80.
  - API/visibility: added `GET/POST /api/relational/historian/gaps`. Relational route contract advances to v1.36.0.
  - regression fixtures: 2025 legacy C=40 vs 2026 R6 C=55 yields +15 while UNKNOWN Aff and current-only R traffic remain unresolved; all-UNKNOWN shared input produces GAP_UNAVAILABLE; invalid alignment fails closed; source and persisted-gap tamper are detected; intact replay deduplicates without source mutation.
  - implementation/test/contract chain: `2aca1cf`, `d59f4be`, `f67b4ad`, `35a807e`, `54ad45b`, `1ebeaf9`, `7ce6741` (all `[skip ci]`); forensic close receipt `61f94c2`.
  - verification: route-contract JSON parsed at v1.36.0; gap persistence/methods, verified-alignment prerequisite, direct same-key arithmetic, unresolved-value semantics, snapshot/hash/architecture preservation, deterministic fingerprint/readback, tamper-aware dedupe, parity fixtures, and two API routes were statically re-read. All seven implementation/test/contract commits have zero associated PR workflow runs. Executable-checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **79 — LT-AUDIT-MIG-083 — Gap velocity**
  - foundation reconciled: transaction 06 supplied the Historian/cross-era foundation, transaction 77 supplied governed calendar alignment, and transaction 78 supplied verified gap records; Sweep 02 still recorded CAP-083 as an UNKNOWN MSC equivalent requiring native gap-time-series analytics.
  - **2026-09-30 result:** added `MSC-RELATIONAL-GAP-VELOCITY-1.0` / `MSC-RC-GAP-VELOCITY-001`, with durable `relational_gap_velocities` owned by Historian / Comparison Engine.
  - source rule: C06 defines `GapVelocity(d)=ΔC(d)-ΔH(d)`; since `Gap=C-H`, the implementation also verifies `GapVelocity=Gap(later)-Gap(prior)`.
  - input rule: both source gaps must be verified transaction-78 records in the same relation, distinct, and forward-moving in both historical and current chronology. Reverse or mixed chronology fails closed.
  - arithmetic rule: exact same coordinate keys only; `ΔH=later historical-prior historical`, `ΔC=later current-prior current`, and velocity is `ΔC-ΔH`. The source does not define a per-day derivative, so interval lengths are recorded but no time normalization is invented.
  - architecture rule: measurement architecture must remain stable within the historical lane across the two points and stable within the current lane across the two points; cross-era historical/current architectures may differ but are never silently converted.
  - partial-history rule: unresolved/missing source gaps remain unresolved at the velocity layer; result state is `GAP_VELOCITY_COMPLETE`, `GAP_VELOCITY_PARTIAL`, or `GAP_VELOCITY_UNAVAILABLE`.
  - integrity/idempotency: deterministic fingerprints bind both source gaps/fingerprints, alignment identities, policy, and coordinate results. Readback rechecks source-gap integrity, chronology, lane architecture stability, interval metadata, result partitions, arithmetic identity, authority metadata, and velocity fingerprint; existing pair results must verify before dedupe.
  - authority boundary: transaction 79 creates analytics only; no evidence or source state is mutated, no outcome-fit calibration is performed, and morphology comparison remains transaction 80.
  - API/visibility: added `GET/POST /api/relational/historian/gap-velocities`. Relational route contract advances to v1.37.0.
  - regression fixtures: Sept. 22 gap +15 → Sept. 23 gap +18 with ΔH=+2 and ΔC=+5 yields velocity +3; partially unresolved Aff remains unresolved; reverse chronology fails; within-lane architecture drift fails; persisted velocity fingerprint tamper is detected and blocks dedupe.
  - implementation/test/contract chain: `be50bc1`, `9fd1c50`, `27c8532`, `15eec1d`, `59e5c8b`, `70ba1ac` (all `[skip ci]`); forensic close receipt `afe8aa4`.
  - verification: route-contract JSON parsed at v1.37.0; velocity persistence/methods, verified-gap prerequisite, dual-lane chronology, `ΔC-ΔH` and gap-difference identity, no per-day normalization, architecture stability, unresolved-series semantics, fingerprint/readback, interval metadata, parity fixtures, and two API routes were statically re-read. All six implementation/test/contract commits have zero associated PR workflow runs. Executable-checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **80 — LT-AUDIT-MIG-084 — Morphology comparison**
  - foundation reconciled: transaction 06 supplied the Historian/Pattern foundation and transaction 77 supplied governed calendar alignment; Sweep 02 still recorded CAP-084 as an UNKNOWN MSC equivalent requiring paired-era event/state morphology analytics.
  - **2026-09-30 result:** added `MSC-RELATIONAL-MORPHOLOGY-COMPARISON-1.0` / `MSC-RC-MORPHOLOGY-COMPARISON-001`, with durable `relational_morphology_comparisons` owned by Historian / Pattern Engine.
  - source rule: C06 names morphology as part of calendar-locked historical↔live comparison but supplies no numeric similarity formula. Native parity therefore uses descriptive structural feature-set comparison and preserves the ontology boundary `ObservedMorphology != FormalChoice` instead of inventing a score.
  - state-pattern rule: only a verified transaction-77 alignment may be used. Structural state comparison includes coordinate topology, value availability kind, observability/status/source type, ratchet/gate labels, and floor/upper-bound presence; numeric magnitudes are excluded so gap and velocity remain transaction-78/79 concerns.
  - event-pattern rule: each aligned date is reconstructed at a frozen knowledge cutoff. Pattern features include channel/modality, relation-specific event and action actor→target direction, domain, observed/received class, response mode, comfort, reciprocity class, initiator/sustain/re-initiation/escalation, target/constraint/gate classes, and annotation context/control/independence structure; continuous action magnitudes are excluded.
  - bitemporal rule: both `ingested_at` and `AvailableToEngineAt` must be at or before the comparison cutoff. Late-recovered evidence creates a new morphology receipt and does not invalidate the earlier knowledge-time view.
  - comparison rule: state and event feature sets report shared, historical-only, and current-only structure separately. Aggregate status is `MORPHOLOGY_STRUCTURAL_MATCH`, `MORPHOLOGY_STRUCTURAL_DIFFERENCE`, or `MORPHOLOGY_PARTIAL` when either era lacks event-pattern coverage; no numeric similarity score is computed.
  - integrity/idempotency: deterministic morphology fingerprinting binds alignment/snapshot hashes, frozen cutoff, event-pattern hashes, structural features/summaries, policy, and status. Unchanged source-pattern replay deduplicates; readback reconstructs the original cutoff and recomputes all structural outputs. Persisted fingerprint/metadata or source/alignment drift is detectable.
  - authority boundary: transaction 80 creates analytics only; it creates no evidence, mutates no source/snapshot state, performs no phase shift, outcome-fit inference, hidden-state inference, formal-selection inference, consent inference, calibration, gap/velocity recomputation, or negative-control search. Negative-control search remains transaction 81.
  - API/visibility: added `GET/POST /api/relational/historian/morphology-comparisons`. Relational route contract advances to v1.38.0.
  - regression fixtures: large numeric state-magnitude differences with identical structure remain a structural match; added Aff plus text→sticker/escalation becomes structural difference; A→B vs B→A direction reversal is preserved; absent event coverage is partial; late evidence versions comparison while prior cutoff remains replayable; future-available evidence is excluded; tampered persisted fingerprint is detected and blocks dedupe.
  - implementation/test/contract chain: `85a3c9b`, `92742f2`, `8b7a01f`, `de92c45`, `0c6ec3d`, `56086c0`, `1871410`, `00c7018`, `b7867a7`, `449c390`, `bd8faec`, `1f0c34b`, `ebf5ea5` (all `[skip ci]`); forensic close receipt `cecee6a`.
  - verification: route-contract JSON parsed at v1.38.0; morphology schema/table, single compare/verify implementations, 30-column/30-placeholder persistence insert, governed-alignment prerequisite, structural magnitude isolation, frozen ingest/AvailableToEngineAt cutoff, event/action directionality, no-score semantics, cutoff replayability, fingerprint/readback, seven parity fixtures, and two API routes were statically re-read. All thirteen implementation/test/contract commits have zero associated PR workflow runs. Executable-checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **81 — LT-AUDIT-MIG-085 — Negative-control search**
  - foundation reconciled: transaction 06 supplied Historian pattern annotations/querying, but Sweep 02 still recorded CAP-085 as an UNKNOWN MSC equivalent requiring a first-class persisted historical negative-control search for calibration candidates.
  - **2026-09-30 result:** added `MSC-RELATIONAL-NEGATIVE-CONTROL-SEARCH-1.0` / `MSC-RC-NEGATIVE-CONTROL-SEARCH-001`, with durable `relational_negative_control_searches` owned by Historian / Pattern Engine.
  - source/search rule: C07 calibration archaeology requires negative controls in pattern evaluation. Native search returns only source/owner-declared `negative_control` and `neutral_control` episodes. The candidate key is a trace label only; optional context-regime/domain filters are honored only when explicitly supplied.
  - transaction boundary: no automatic regime similarity or analogue ranking is performed (transaction 82), and contradictory-example retrieval remains transaction 88. Case and contradictory episodes never leak into CAP-085 results merely because they share context/domain.
  - historical/bitemporal rule: historical search is not constrained by live-runtime eligibility, so migrated/runtime-ineligible source episodes remain searchable. Search freezes a knowledge cutoff and enforces `ingested_at`, `AvailableToEngineAt`, action creation time, and annotation-version availability at that cutoff.
  - provenance/independence rule: each result retains episode/source anchors, annotation id/version, control role, domains/context, channel/modality, coverage, sampling frame, event-time span, and independence key. Multiple correlated episodes may remain visible but a shared independence key does not silently multiply independent-control weight.
  - result semantics: `NEGATIVE_CONTROLS_FOUND` and `NO_NEGATIVE_CONTROLS_FOUND` are explicit states. An empty search is not automatically evidence for the candidate.
  - integrity/idempotency: source-manifest hashing and deterministic search fingerprinting bind candidate/filter/cutoff/results. Unchanged control manifests deduplicate only after full readback verification; later source or annotation reclassification creates a new search while prior-cutoff readback remains reproducible.
  - authority boundary: negative-control search creates no evidence, mutates no history/live state, performs no calibration promotion or outcome-fit calibration, and infers no hidden state, consent, or formal selection. Search output is explicitly not calibration approval.
  - API/visibility: added `GET/POST /api/relational/historian/negative-controls`. Relational route contract advances to v1.39.0.
  - regression fixtures: only negative/neutral controls return; correlated controls preserve one independent key; explicit context/domain filters are exact; later control→case reclassification versions the search without rewriting the earlier cutoff; future-available history is excluded; runtime-ineligible migrated history is included; empty search is explicit; fingerprint tamper is detected and blocks dedupe.
  - implementation/test/contract chain: `40c7c5b`, `64f86c5`, `e8886e6`, `2c214a5`, `5156b1e` (all `[skip ci]`); forensic close receipt `96f2964`.
  - verification: route-contract JSON parsed at v1.39.0; negative-control schema/table, single search/verify implementations, 18-column/18-placeholder persistence insert, explicit control-role isolation, bitemporal/annotation cutoff replay, runtime-ineligible historical inclusion, independence grouping, no-regime/no-contradiction boundary, no-calibration-promotion authority, tamper-aware dedupe, seven parity fixtures, and two API routes were statically re-read. All five implementation/test/contract commits have zero associated PR workflow runs. Executable-checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [x] **82 — LT-AUDIT-MIG-086 — Regime-match analogue retrieval**
  - foundation reconciled: transaction 06 already supplied provenance-bearing historical Timeline/Historian episodes, including migrated/runtime-ineligible history, but Sweep 02 still recorded CAP-086 as an UNKNOWN MSC equivalent requiring a first-class persisted current-regime→historical-analogue retrieval.
  - **2026-10-01 result:** added `MSC-RELATIONAL-REGIME-ANALOGUE-SEARCH-1.0` / `MSC-RC-REGIME-ANALOGUE-001`, with durable `relational_regime_analogue_searches` owned by Historian / Pattern Engine.
  - source/parity rule: RC7 and required fixture PAT-075 define the trigger as a current packet and the input as current regime + history; analogues must match on relevant regime rather than superficial wording. Native retrieval therefore consumes a source-grounded current episode, never message text/summary wording, and never outcome fields.
  - regime rule: exact context regime is required. When the current packet has explicit domains, a historical candidate requires explicit domain overlap; an identical domain set is `EXACT_RELEVANT_REGIME`, overlap with a non-identical set is `COMPATIBLE_RELEVANT_REGIME`, and disjoint/unknown candidate domains do not get guessed into a match. When the current packet has no explicit domain, a same-context result is labeled `CONTEXT_ONLY_RELEVANT_REGIME` rather than inventing domain similarity.
  - ordering/non-score rule: results are deterministically ordered by match class, then most recent eligible historical event time, then episode id. No numeric similarity score, semantic text similarity, hidden-state similarity, or outcome-fit score is computed.
  - transaction boundary: control/contradictory roles are retained only as provenance metadata and are not used for candidate selection or ranking, so CAP-092 contradictory-example retrieval remains transaction 88. Outcome-blind reconstruction/reanalysis remains transaction 83.
  - historical/bitemporal rule: retrieval freezes a knowledge cutoff and admits only events ingested and AvailableToEngineAt, actions created, and annotation versions available by that cutoff. Historical candidate event time must precede the current packet. Runtime-ineligible migrated history from transaction 06 remains searchable.
  - provenance/independence rule: current and historical signatures retain episode/source anchors, annotation id/version, context/domains, channels/modalities, coverage, sampling frame, event-time span, control-role trace, and independence key. Correlated analogue episodes remain visible but shared independence keys do not silently multiply independent weight.
  - result semantics: `REGIME_ANALOGUES_FOUND` and `NO_REGIME_ANALOGUES_FOUND` are explicit states; unknown current context fails closed rather than silently broadening the search.
  - integrity/idempotency: deterministic source-manifest and search fingerprints bind the frozen current signature, historical results, cutoff and policy. Unchanged source manifests deduplicate only after full readback verification; later source/annotation changes version the retrieval while prior-cutoff receipts remain reconstructable.
  - authority boundary: retrieval creates no evidence, mutates no source/history/live state, performs no calibration promotion, and infers no hidden state, consent or formal selection. Historian output cannot upgrade source authority.
  - API/visibility: added `GET/POST /api/relational/historian/regime-analogues`. Relational route contract advances to v1.40.0.
  - regression fixtures: exact vs overlapping-domain matches are classified and ordered deterministically; context mismatch and disjoint domains are excluded; wording/outcome/control-role nonuse is explicit; runtime-ineligible migrated history is included; future-available history is excluded at the frozen cutoff; later annotation reclassification versions the receipt while prior cutoff verifies; context-only matching is labeled explicitly; empty results and unknown-current-regime fail-closed behavior are covered; fingerprint tamper blocks dedupe.
  - implementation/test/API/contract chain: `1a65b8f`, `86a94f5`, `ef909a1`, `4c0e14b` (all `[skip ci]`).
  - verification: route-contract JSON parsed at v1.40.0; regime-analogue schema/table, single retrieve/list/verify implementations, 20-column/20-placeholder persistence insert, exact-context/domain-overlap semantics, no-wording/no-outcome/no-score boundaries, frozen ingest/AvailableToEngineAt/action/annotation cutoffs, historical-before-current ordering, runtime-ineligible historical inclusion, independence grouping, tamper-aware dedupe, six parity fixtures, and two API routes were statically re-read successfully. GitHub Actions were intentionally not run for this transaction; executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **83 — LT-AUDIT-MIG-087 — Outcome-blind historical reconstruction**
  - foundation reconciled: transaction 06 already supplied provenance-bearing historical Timeline/Historian events with EventTime, AvailableToEngineAt, IngestedAt, migrated/runtime-ineligible identity, and historical/live separation. CAP-087 still required a first-class persisted Historical Decoder reconstruction at a frozen bitemporal cutoff.
  - **2026-10-01 result:** added `MSC-RELATIONAL-OUTCOME-BLIND-HISTORICAL-RECONSTRUCTION-1.0` / `MSC-RC-OUTCOME-BLIND-HISTORY-001`, with durable `relational_outcome_blind_reconstructions` owned by Historian / Historical Decoder.
  - source/parity rule: C05/C06 require current-protocol historical decoding with no hindsight and no outcome inference. Native policy `CURRENT_NATIVE_DECODER_OVER_FROZEN_BITEMPORAL_HISTORY_V1` therefore reconstructs only source state legitimately available at the requested cutoff while preserving current decoder semantics.
  - bitemporal rule: EventTime, AvailableToEngineAt, and IngestedAt must all be at/before the requested historical cutoff; action observations and annotation versions must also exist by the cutoff. Later availability, ingest, events, actions, annotations, outcomes, or present-day active flags do not leak backward.
  - provenance rule: reconstruction persists event provenance/coverage/source cursors/causal parents, action observations, episode grouping/source anchors/channel/modality/time span, and the latest annotation version known at the cutoff. Eligible source text is referenced by payload identity/hash and normalization metadata rather than copied into the receipt.
  - migrated-history rule: runtime-ineligible migrated history remains reconstructable because historical decoding is independent of live-runtime eligibility.
  - result/integrity rule: explicit statuses are `HISTORICAL_RECONSTRUCTION_AVAILABLE` and `NO_HISTORICAL_EVIDENCE_AT_CUTOFF`. Deterministic source-manifest/reconstruction fingerprints make unchanged requests idempotent while tamper blocks dedupe.
  - authority boundary: forecast-outcome tables, live snapshots, future relationship state, and outcome fields are not consulted; no hindsight inference, evidence creation, history/live mutation, forecast rewrite, calibration promotion, hidden-state inference, formal-selection inference, or consent inference is allowed. Source-bounded partial-history assessment remains transaction 84; late-source addendum behavior remains transaction 86.
  - API/visibility: added `GET/POST /api/relational/historian/outcome-blind-reconstructions`. Relational route contract advances to v1.41.0.
  - regression fixtures: future and late-available evidence exclusion; migrated-history inclusion; annotation-version freeze at cutoff; explicit empty reconstruction; timezone-aware cutoff requirement; tamper-aware dedupe.
  - implementation/test/API/contract chain: `ceabe82`, `0d1616a`, `3fa2c62`, `db11866` (all `[skip ci]`); forensic close receipt `359cfec`.
  - verification: route-contract JSON parsed at v1.41.0; outcome-blind schema/table, single reconstruct/list/verify implementations, frozen EventTime/AvailableToEngineAt/IngestedAt/action/annotation cutoffs, text-hash source references, migrated historical inclusion, explicit no-history state, no-outcome/no-live-snapshot authority, six parity fixtures, tamper-aware dedupe, and both API routes were statically re-read. All four implementation/test/API/contract commits have zero associated PR workflow runs. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **84 — LT-AUDIT-MIG-088 — Source-bounded partial history**
  - foundation reconciled: transaction 06 supplies provenance-bearing migrated historical chronology and source coverage; transaction 83 supplies the verified outcome-blind reconstruction at a frozen bitemporal cutoff. CAP-088 evaluates that available source envelope without widening or silently completing it.
  - **2026-10-01 result:** added `MSC-RELATIONAL-SOURCE-BOUNDED-HISTORY-1.0` / `MSC-RC-SOURCE-BOUNDED-HISTORY-001` with durable `relational_source_bounded_history_assessments`.
  - coverage rule: `AVAILABLE_SOURCE_PLUS_DECLARED_COVERAGE_WITHOUT_MISSING_AS_NEGATIVE_V1` preserves declared known values, explicit unknown/unavailable states, undeclared coverage gaps, and events with unspecified coverage. Missing coverage is never negative evidence and is never inferred present/absent.
  - source-horizon rule: historical cutoff, first/last EventTime, first/last ingest sequence, source anchors, channel/modality envelope, event count, declared-coverage count, known keys, bounded keys, and uncovered events are persisted from the verified reconstruction.
  - result semantics: `SOURCE_BOUNDED_PARTIAL_HISTORY`, `SOURCE_BOUNDED_COVERAGE_UNSPECIFIED`, `SOURCE_BOUNDED_AVAILABLE_HISTORY`, and `NO_HISTORICAL_SOURCE_AT_CUTOFF`. Available history does not mean globally complete history.
  - integrity/idempotency: deterministic assessment fingerprint binds the verified reconstruction and coverage projection; unchanged requests deduplicate only after readback verification, and persisted tamper blocks dedupe.
  - authority boundary: no evidence creation, source mutation, historical/live lane mutation, historical-wall recomputation, global-completeness claim, calibration promotion, hidden-state inference, formal-selection inference, or consent inference. Historical/live lane isolation remains transaction 85; late-source addendum remains transaction 86; sampling-bias assessment remains transaction 87.
  - API/visibility: added `GET/POST /api/relational/historian/source-bounded-histories`. Relational route contract advances to v1.42.0.
  - regression fixtures: explicit-unknown partial coverage; undeclared coverage; available-but-not-globally-complete coverage; coverage-unspecified and no-source states; migrated-history horizon preservation; tamper-aware dedupe.
  - implementation/fix/test/API/contract chain: `b4fe537`, `ccddfad`, `3af90f2`, `5ed6836`, `b82d51c` (all `[skip ci]`); forensic close receipt `88a4959`.
  - verification: route-contract JSON parsed at v1.42.0; source-bounded schema/table, single assess/list/verify implementations, verified-reconstruction dependency, source horizon and coverage projection, four explicit status states, no-negative/no-global-completeness boundaries, six parity fixtures, tamper-aware dedupe, and both API routes were statically re-read. All five implementation/fix/test/API/contract commits have zero associated workflow runs. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **85 — LT-AUDIT-MIG-089 — Historical/live lane isolation**
  - foundation reconciled: transaction 06 already materializes Learning Thor chronology as historian-only `migrated_legacy_derivation` evidence with `coverage.historian_eligible=true`, `runtime_eligible=false`, and ineligible historical temporal samples. CAP-089 turns that separation into an explicit Lane Manager invariant.
  - **2026-10-01 result:** added `MSC-RELATIONAL-HISTORICAL-LIVE-LANE-ISOLATION-1.0` / `MSC-RC-HISTORICAL-LIVE-LANE-001` with durable `relational_historical_live_lane_receipts`.
  - namespace rule: historian-marked evidence remains in the historical namespace and cannot be runtime-eligible; live evidence is runtime-eligible and not historian-marked. Migration snapshots are historical snapshots; other snapshot kinds are treated as live-state surfaces for isolation.
  - leakage detection: historical events are checked against live runtime eligibility, eligible temporal learning, live snapshots, calibration decisions, boundary gates, non-Historian derived decisions, and forecast basis. Migration snapshots referencing live events are also detected, making snapshot isolation bidirectional.
  - point-in-time rule: receipts persist an `observed_at` horizon and re-verify the namespaces as of that horizon, so later valid live activity does not invalidate earlier isolation evidence.
  - result semantics: `HISTORICAL_LIVE_LANES_ISOLATED`, `HISTORICAL_LIVE_LANE_ISOLATION_VIOLATION`, and `NO_HISTORICAL_NAMESPACE_EVENTS`.
  - integrity/idempotency: deterministic namespace manifest + isolation fingerprint bind historical/live event ids, temporal samples, snapshots, excluded non-live/non-historical events, and cross-lane references. Unchanged state deduplicates only after readback verification; tamper blocks dedupe.
  - authority boundary: assessment is read-only, creates no evidence, mutates neither lane, promotes no calibration, and infers no hidden state, formal selection, or consent. Transactions 77–80 retain calendar-lock comparison authority; transaction 86 owns late-source addenda; transaction 87 owns sampling-bias assessment.
  - API/visibility: added `GET/POST /api/relational/historian/lane-isolation-receipts`. Relational route contract advances to v1.43.0.
  - regression fixtures: clean Tx06 historian/live separation; historian-marked runtime leakage; eligible historical temporal leakage; historical→live snapshot/calibration/non-Historian-decision/forecast leakage; live→historical snapshot leakage; explicit no-historical namespace; tamper-aware dedupe.
  - implementation/test/API/contract chain: `a190c89`, `c6b58c5`, `41a11b6`, `138507a`, `392f787`, `520a9bb`, `8fc7f0e` (all `[skip ci]`); forensic close receipt `b911c21`.
  - verification: route-contract JSON parsed at v1.43.0; lane schema/table, single assess/list/verify implementations, Tx06 historian/live namespace mapping, point-in-time verification, runtime/temporal/snapshot/calibration/gate/decision/forecast leakage checks, bidirectional snapshot isolation, three explicit status states, deterministic manifest/fingerprint, six parity fixtures, tamper-aware dedupe, and both API routes were statically re-read. All seven implementation/test/API/contract commits have zero associated workflow runs. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **86 — LT-AUDIT-MIG-090 — Historical addendum after late source**
  - foundation reconciled: transaction 06 provides provenance-bearing historical chronology and transaction 68 provides the verified versioned late-evidence addendum bound to an immutable formal freeze. Transaction 68 intentionally deferred historical reconstruction to transaction 86.
  - **2026-10-01 result:** added `MSC-RELATIONAL-LATE-HISTORY-RECONSTRUCTION-1.0` / `MSC-RC-LATE-HISTORY-RECONSTRUCTION-001` with durable `relational_late_history_reconstructions`.
  - reconstruction rule: a verified addendum is mandatory. Baseline evidence is bounded by the frozen source horizon and close date; cumulative recovered addendum events are merged into a new historical view and ordered by timezone-aware EventTime, then ingest sequence and event id.
  - knowledge-time rule: baseline events remain `KNOWN_AT_FROZEN_HORIZON`; recovered events are `LATE_RECOVERED_AFTER_FREEZE`. Historical chronology can therefore improve without pretending the late evidence was available to earlier forecasts or formal closes.
  - provenance/bitemporal rule: EventTime, AvailableToEngineAt, IngestedAt, ingest sequence, source identity, event origin, tier, runtime eligibility, coverage, cursor, and metadata are preserved. Raw source text is not duplicated.
  - version/integrity rule: each verified addendum version produces its own immutable reconstruction. Baseline ids, cumulative late ids, ordered ids, insertion points, addendum/freeze hashes, source manifest, and deterministic reconstruction fingerprint are persisted; unchanged requests dedupe only after readback verification and tamper blocks dedupe.
  - frozen-state boundary: no formal close/snapshot/freeze/source-horizon rewrite, no source mutation, no runtime-eligibility change, no forecast-claim rewrite, and no outcome consultation. Prior forecast knowledge-time remains preserved.
  - authority boundary: CAP-090 performs historical reconstruction only, not reanalysis; live snapshots are not consulted, the live lane is untouched, and calibration/hidden-state/formal-selection/consent inference remain forbidden. `Replay != ReInference` remains transaction 89.
  - result semantics: `HISTORICAL_ADDENDUM_RECONSTRUCTED` and `HISTORICAL_ADDENDUM_RECONSTRUCTED_WITH_EMPTY_BASELINE`.
  - API/visibility: added `GET/POST /api/relational/historian/late-history-reconstructions`. Relational route contract advances to v1.44.0; the transaction-68 addendum contract now points its deferred reconstruction owner to CAP-090.
  - regression fixtures: EventTime insertion between baseline events; v1→v2 additive reconstruction lineage; formal-freeze/forecast/runtime-eligibility immutability; tampered-addendum rejection; explicit empty baseline; tamper-aware reconstruction dedupe. Forecast fixture cutoff was corrected during static reconciliation to occur after the baseline event's UTC availability.
  - implementation/test/API/contract chain: `6e5d20d`, `eb2492b`, `55543dd`, `aade15d`, `edfba05` (all `[skip ci]`); forensic close receipt `3d57d7e`.
  - verification: route-contract JSON parsed at v1.44.0; reconstruction schema/table, single reconstruct/list/verify paths, verified-addendum dependency, 23-column/23-placeholder persistence, frozen-horizon baseline, EventTime insertion, cumulative version lineage, bitemporal/provenance preservation, forecast-knowledge protection, two status states, deterministic manifest/fingerprint, six fixtures, tamper-aware dedupe, and both API routes were statically re-read. All five implementation/test/API/contract commits have zero associated workflow runs. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **87 — LT-AUDIT-MIG-091 — Sampling-bias flag**
  - foundation reconciled: transaction 06 supplies provenance-bearing historical episodes and source coverage; the existing Historian already exposes independence groups, channel/modality mix, sampling frames, and per-episode coverage. CAP-091 promotes those observable inputs into durable Coverage Review state.
  - **2026-10-01 result:** added `MSC-RELATIONAL-SAMPLING-BIAS-ASSESSMENT-1.0` / `MSC-RC-SAMPLING-BIAS-001` with durable `relational_sampling_bias_assessments`.
  - sample rule: explicit episode ids plus context-regime/domain/runtime-eligible filters are supported. Explicit episode selection occurs before the normal 1000-episode Historian limit, and verification reselects the exact persisted sample so later ingestion does not retroactively widen the receipt.
  - diagnostics: channel/modality/sampling-frame/source-ref episode counts, missing sampling frames, independence groups, per-coverage-key completeness, coverage-unspecified episode ids, and top concentration shares are persisted.
  - flag rule: preserves the Historian's existing 80% channel/modality concentration threshold and adds only directly observable review flags: `SAMPLE_LIMIT_REACHED`, `CHANNEL_CONCENTRATION`, `MODALITY_CONCENTRATION`, `NON_INDEPENDENT_EPISODES`, `SAMPLING_FRAME_UNDECLARED`, `COVERAGE_UNSPECIFIED`, and `COVERAGE_INCOMPLETE`.
  - status rule: `SAMPLING_BIAS_FLAGGED`, `NO_CONFIGURED_SAMPLING_BIAS_FLAG`, or `NO_EPISODE_SAMPLE`. No configured flag is explicitly not proof of population representativeness.
  - integrity/idempotency: deterministic sample manifest + assessment fingerprint bind query, exact episode sample, diagnostics, flags, counts and status. Unchanged state deduplicates only after verification; tamper blocks dedupe.
  - authority boundary: no sample reweighting, missing-population inference, missing-as-negative conversion, pattern-claim promotion, evidence creation, lane mutation, calibration promotion, hidden-state inference, formal-selection inference, or consent inference. Contradictory-example retrieval remains transaction 88.
  - API/visibility: added `GET/POST /api/relational/historian/sampling-bias-assessments`. Relational route contract advances to v1.45.0.
  - regression fixtures: channel/modality concentration; shared ancestry; missing sampling frame/incomplete coverage; balanced no-configured-flag case; exact explicit sample remains stable after later ingest; tamper-aware dedupe.
  - implementation/fix/test/API/contract chain: `387fcd3`, `81aa497`, `f14e9e1`, `ce75257`, `3d841bf`, `8c4fc85`, `b3fd792` (all `[skip ci]`); forensic close receipt `47660c3`.
  - verification: route-contract JSON parsed at v1.45.0; schema/table, single assess/list/verify paths, 15-column/15-placeholder persistence, exact-sample selection and stable receipt verification, seven flag classes, inherited 80% concentration rule, six fixtures, source-ref diagnostic parity, tamper-aware dedupe, and both API routes were statically re-read. All seven implementation/fix/test/API/contract commits have zero associated workflow runs. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **88 — LT-AUDIT-MIG-092 — Contradictory-example retrieval**
  - foundation reconciled: transaction 06 supplies provenance-bearing historical episodes, source coverage, and the Historian index/annotation foundation; CAP-092 required a first-class persisted retrieval path rather than treating negative controls, regime analogues, or a generic pattern query as equivalent.
  - **2026-10-01 result:** added `MSC-RELATIONAL-CONTRADICTORY-EXAMPLE-SEARCH-1.0` / `MSC-RC-CONTRADICTORY-EXAMPLE-001` with durable `relational_contradictory_example_searches`, owned by Historian / Pattern Engine.
  - retrieval rule: only explicitly annotated `contradictory` episodes are surfaced for a strong-pattern claim. `claim_key` is trace-only; contradiction is not inferred from wording, outcomes, hidden state, or numeric similarity. Optional context-regime/domain filtering is explicit-only.
  - historical/bitemporal rule: each receipt freezes a knowledge cutoff and enforces IngestedAt, AvailableToEngineAt, action-creation, and annotation-version availability at that cutoff. Migrated/runtime-ineligible history remains searchable.
  - provenance/independence rule: results preserve explicit role, annotation version, context/domains, independence key, sampling frame, source anchors, channel/modality, coverage, and event-time span. Correlated contradictions remain visible without silently multiplying independent weight.
  - status rule: `CONTRADICTORY_EXAMPLES_FOUND` or `NO_CONTRADICTORY_EXAMPLES_FOUND`. Retrieval does not validate, falsify, approve, or reject the claim.
  - integrity/idempotency: deterministic source-manifest + search fingerprint bind filters, frozen cutoff, selected episodes, provenance, independence partition, counts and status; unchanged relevant state deduplicates only after verification and tamper blocks dedupe.
  - authority boundary: no negative-control search, automatic regime matching, outcome-fit inference, evidence creation, source/history/live mutation, calibration promotion, hidden-state inference, formal-selection inference, or consent inference.
  - API/visibility: added `GET/POST /api/relational/historian/contradictory-examples`. Relational route contract advances to v1.46.0.
  - regression fixtures: explicit contradiction-only selection; shared-independence handling; explicit context/domain filtering; annotation-cutoff replay after contradiction→case reclassification; future-available exclusion; runtime-ineligible historical inclusion; explicit empty state; tamper-aware dedupe.
  - implementation/test/API/contract chain: `3c8a645`, `e10bb76`, `4f20723`, `960596f` (all `[skip ci]`); forensic close receipt `c3a99c1`.
  - verification: route-contract JSON parsed at v1.46.0; contradictory-example schema/table, single search/list/verify paths, 18-column/18-placeholder persistence, explicit contradictory-role selection, frozen historical/annotation cutoffs, provenance and independence preservation, two result states, seven fixtures, deterministic manifest/fingerprint, tamper-aware dedupe, and both API routes were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **89 — LT-AUDIT-MIG-248 — Replay != ReInference distinction**
  - foundation reconciled: transaction 23 already supplies read-only frozen replay and transaction 24 supplies explicit owner-validated versioned reanalysis. CAP-248 required the mode boundary itself to become durable state rather than remain an implied convention between those two paths.
  - **2026-10-01 result:** added `MSC-HISTORIAN-MODE-BOUNDARY-1.0` / `MSC-RC-HISTORIAN-MODE-BOUNDARY-001` with durable `relational_historian_mode_boundaries`, owned by Historian / Mode Boundary.
  - explicit-mode rule: only `replay` and `reanalysis` are accepted. `reinference` is not an executable mode and fails closed rather than silently selecting a new-inference path.
  - replay rule: each boundary receipt freezes an ingest-sequence horizon plus knowledge cutoff and binds the existing `MSC-HISTORIAN-REPLAY-1.0` version manifest/fingerprint. Replay remains read-only, uses frozen accepted decision/calibration/schema versions, and creates no new interpretation.
  - future-horizon guard: a requested replay sequence may not exceed the relation's current source horizon, preventing later ingestion from backfilling a previously issued receipt.
  - reanalysis rule: the boundary requires an active accepted prior decision, rejects replay-horizon parameters, and records that reanalysis requires owning-engine validation, changed model/schema/architecture, a new derived-decision version, and explicit supersession. The boundary receipt itself does not execute reanalysis.
  - supersession rule: later valid reanalysis may deactivate the prior decision without invalidating the earlier mode-boundary receipt; immutable prior lineage remains verifiable and earlier-cutoff replay continues to resolve the historical version.
  - status rule: `REPLAY_FROZEN_DECISIONS` or `REANALYSIS_EXPLICIT_VERSIONING_REQUIRED`.
  - integrity/idempotency: requested mode, replay horizons, prior decision id, replay fingerprint where applicable, decision manifest/ids, source-manifest hash, policy metadata, and deterministic boundary fingerprint are persisted. Exact requests deduplicate only after readback verification and tamper blocks dedupe.
  - authority boundary: no evidence creation, implicit reinference, automatic recalibration, snapshot rewrite, historical/live mutation, hidden-state inference, formal-selection inference, or consent inference.
  - API/visibility: added `GET/POST /api/relational/historian/mode-boundaries`. Existing replay and reanalysis execution APIs remain separate. Relational route contract advances to v1.47.0.
  - regression fixtures: frozen historical decision-version replay; default current horizon freeze against later decisions; reanalysis requirement receipt without execution; receipt stability after later supersession; implicit reinference rejection; cross-mode parameter rejection; tamper-aware dedupe.
  - implementation/test/API/contract chain: `56c150e`, `6a377f4`, `3d8df5e`, `d51c579` (all `[skip ci]`); forensic close receipt `4aa5969`.
  - verification: route-contract JSON parsed at v1.47.0; one mode-boundary table and single assess/list/verify paths, 15-column/15-placeholder persistence, explicit replay/reanalysis gate, frozen replay sequence + knowledge horizons, active-accepted prior-decision prerequisite for reanalysis, non-executing boundary semantics, supersession-stable lineage verification, seven fixtures, deterministic manifest/fingerprint, tamper-aware dedupe, and both API routes were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **90 — LT-AUDIT-MIG-253 — Missing Growth-Tracker source guard**
  - foundation reconciled: transaction 06 already supplies provenance-bearing Historian/Evidence storage, bitemporal source horizons, immutable source identity/revision, and runtime-eligibility separation. CAP-253 required a first-class source-gap guard so missing standalone narrative cannot be silently synthesized from runtime state.
  - **2026-10-01 result:** added `MSC-HISTORIAN-GROWTH-TRACKER-SOURCE-GUARD-1.0` / `MSC-RC-GROWTH-TRACKER-SOURCE-GUARD-001` with durable `relational_growth_tracker_source_guards`, owned by Historian / Source Guard.
  - migrated gap rule: Sept. 24 and Sept. 25 standalone Growth Tracker narratives remain `ORIGINAL_MISSING_AT_AUDIT_CUTOFF`; querying the guarded dates returns `MISSING_NARRATIVE_RUNTIME_AVAILABLE` rather than inventing daily narrative.
  - runtime distinction: recovered Growth Engine runtime/config artifacts remain a separate source class. Sept. 24 preserves the event register, daily state, and next-day boot checkpoint; Sept. 25 preserves its next-day boot checkpoint. Runtime artifacts never fill the missing narrative gap.
  - indexed-source rule: explicit package/source metadata can identify indexed `growth_runtime` and `growth_tracker_narrative` events. An actual later narrative recovery produces `SOURCE_GAP_RECOVERY_REQUIRES_RECONCILIATION` rather than auto-overwriting the audit-time gap.
  - unknown-date rule: dates outside the migrated gap registry return `NO_MIGRATED_SOURCE_GAP_ASSERTION` / `UNKNOWN_NOT_ASSERTED`; lack of a registered assertion is not proof of missing source.
  - frozen-horizon rule: each receipt freezes the current relation ingest sequence; future sequences fail closed. Later ingestion therefore cannot mutate the meaning of an older receipt.
  - integrity/idempotency: local date, audit inventory cutoff, frozen sequence, source projection, indexed event ids, source counts, four recovered inventory SHA-256 values, source-manifest hash, authority metadata, and deterministic assessment fingerprint are persisted. Equivalent requests deduplicate only after verification and tamper blocks dedupe.
  - authority boundary: no evidence creation, raw-source mutation, runtime-eligibility change, historical/live mutation, counterpart-state movement, hidden-state inference, formal-selection inference, or consent inference. Thor runtime/growth state is not counterpart relational state.
  - API/visibility: added `GET/POST /api/relational/historian/growth-tracker-source-guards`. Relational route contract advances to v1.48.0.
  - regression fixtures: Sept. 24 gap/runtime distinction; Sept. 25 gap/runtime distinction; indexed-runtime separation; unknown-date non-fabrication; later source recovery with frozen prior receipt; future-horizon rejection; tamper-aware dedupe.
  - implementation/test/API/contract chain: `d6431cf`, `9f75139`, `9736c88`, `66652b6` (all `[skip ci]`); forensic close receipt `85ace21`.
  - verification: route-contract JSON parsed at v1.48.0; one source-guard table and single assess/list/verify paths, 15-column/15-placeholder persistence, both guarded dates, four 64-character inventory hashes, explicit narrative/runtime class separation, frozen sequence semantics, later-recovery reconciliation, unknown-date fail-safe behavior, seven fixtures, deterministic manifest/fingerprint, tamper-aware dedupe, and both API routes were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **91 — LT-AUDIT-MIG-254 — Historical reconstruction cursor**
  - foundation reconciled: transaction 06 already supplies the provenance-bearing Historian lane, source-horizon separation, and immutable historical evidence boundary. CAP-254 required the exact reconstruction head/cursor itself to become durable state so MSC cannot imply completeness beyond the supplied source.
  - **2026-10-01 result:** added `MSC-HISTORIAN-RECONSTRUCTION-CURSOR-1.0` / `MSC-RC-HISTORIAN-RECONSTRUCTION-CURSOR-001` with durable `relational_historical_reconstruction_cursors`, owned by Historian / Reconstruction Cursor.
  - source-version reconciliation: the original Sweep-02 CAP-254 row preserves the earlier `2025-10-19 EOD / 2025-10-20 ~17:02 PARTIAL / next 2025-10-20 continuation` cursor, but later recovered primary source advances the current reconstruction to `2025-10-20 EOD (supplied horizon ~19:05)`, visible through `~19:05`, with next ingest `2025-10-21`.
  - stale-head rule: `Historical Reconstruction Current Head.json` is retained as a `STALE_POINTER`; the earlier Oct. 20 partial reconstruction is retained as `SUPERSEDED_CURSOR`; `Thor-Els Historical Reconstruction CURRENT.md` is the sole `CURRENT_PRIMARY`.
  - current cursor: `complete_through=2025-10-20 EOD (supplied horizon ~19:05)`; `visible_through=2025-10-20 ~19:05`; `completeness=COMPLETE_AT_SUPPLIED_SOURCE_HORIZON`; `next_ingest=2025-10-21`.
  - completeness guard: complete means complete only at the supplied source horizon. Oct. 21+ is not implied complete; off-screen/missing material is not invented; the Nov. 16 hard anchor is not used to bridge missing reconstruction.
  - resolver rule: exactly one `CURRENT_PRIMARY` source is required. Missing/ambiguous current-primary state fails closed instead of guessing a head.
  - provenance rule: stale/superseded candidates remain persisted and inspectable; selecting the newer primary never rewrites or deletes old source.
  - integrity/idempotency: source cutoff, complete/visible horizon, completeness state, next-ingest pointer, controlling source id, all candidates, stale source ids, source-manifest hash, authority metadata, and deterministic cursor fingerprint are persisted. Equivalent manifests deduplicate only after verification; tamper blocks dedupe.
  - status rule: `CURRENT_CURSOR_RESOLVED_WITH_STALE_SOURCE` or `CURRENT_CURSOR_RESOLVED`.
  - authority boundary: no evidence creation, source mutation, historical/live mutation, counterpart-state movement, hidden-state inference, formal-selection inference, or consent inference.
  - API/visibility: added `GET/POST /api/relational/historian/reconstruction-cursors`. Relational route contract advances to v1.49.0.
  - regression fixtures: current-primary selection; stale/superseded provenance preservation; no future-completeness implication; read-only resolution; verified dedupe/listing; exactly-one-primary fail-closed rule; tamper-aware dedupe.
  - implementation/test/API/contract chain: `bb042b9`, `b666a8a`, `3817a1d`, `2545432` (all `[skip ci]`); forensic close receipt `9509f23`.
  - verification: route-contract JSON parsed at v1.49.0; one cursor table and single resolve/list/verify paths, 16-column/16-placeholder persistence, current Oct. 20 EOD/~19:05 head, Oct. 21 continuation, stale-pointer and superseded-cursor preservation, exactly-one-primary enforcement, no-future-completeness guard, seven fixtures, deterministic manifest/fingerprint, tamper-aware dedupe, and both API routes were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.

### Wave — D — Action sensors, directionality, agency

Transactions **92–106**. Exact source evidence, MSC destination, foundation hints, and parity test live in the forensic coverage ledger.

- [x] **92 — LT-AUDIT-MIG-122 — R action ladder R0–R10**
  - foundation reconciled: transaction 07 already provides provenance-bearing generic Action Sensor observations, but CAP-122 required a first-class `LT-RS-ACTION-SEM-0.1` R0–R10 semantic classifier and durable rung receipt rather than leaving rung meaning implicit in free-form action metadata.
  - **2026-10-01 result:** added `MSC-ACTION-R-LADDER-1.0` / `MSC-RC-R-ACTION-LADDER-001` with durable `r_action_ladder_assessments`, owned by Action Sensor / R Ladder.
  - semantic ladder: R0 no romantic action; R1 romantic-adjacent play; R2 clear light flirting; R3 direct romantic affection/attraction; R4 direct romantic-affection premise/bid; R5 enacted romantic physical affection; R6 sustained romantic intimacy; R7 explicit romantic feelings/desire; R8 explicit romantic pursuit; R9 explicit partner-selection bid; R10 mutual relationship-selection action.
  - input/uncertainty rule: classification consumes explicit romantic action features on an existing governed event. It does not infer rung from raw-text keywords. Explicit no-romantic coding yields R0; otherwise missing supported evidence remains `UNKNOWN_NO_DATA`, not fabricated R0.
  - ambiguity/review rule: multiple explicit feature classes preserve all matched rungs and select the highest under the current v0.1 ordering. R5/R6 ordering pressure and sparse R9/R10 post-breakup anchors remain explicit review flags rather than silently rewritten semantics.
  - semantic-stability rule: action-rung semantics stay separate from dynamic threshold calibration. This classifier does no threshold fitting and cannot auto-rewrite rung definitions or self-promote a semantic rebucket.
  - provenance rule: source event id/kind/ref/revision/evidence unit, bitemporal clocks, runtime eligibility, source tier, actor, and target are bound into the persisted source manifest. Derived rung classification cannot upgrade source authority.
  - governing separation: `ActionRung != WallMagnitude != RCMode != Consent != RelationshipState`. Initiator, driver, receive, reciprocity, sustain, re-initiation, and escalation are not inferred from rung and remain transactions 94–98; S0–S10 remains transaction 93.
  - consent/selection rule: R5 never creates act-specific consent. R10 only feeds later DC/REL evaluation and does not mutate FormalSelection, relationship state, gates, wall magnitude, or RC mode.
  - integrity/idempotency: normalized features, matched/selected rungs, semantic definition, review flags, source manifest/hash, status, authority metadata, and deterministic assessment fingerprint are persisted. Equivalent requests deduplicate only after verification; tamper blocks dedupe.
  - API/visibility: added `GET/POST /api/relational/actions/r-ladder`. Relational route contract advances to v1.50.0.
  - regression fixtures: complete R0–R10 semantic mapping; actor/target/Tier2 preservation; R5/R6 overlap review flag; no-data UNKNOWN; R10 non-mutation of selection/gates/wall; invalid/contradictory features fail closed; verified dedupe/tamper detection.
  - implementation/test/API/contract chain: `afd1d3c`, `1474865`, `f3f5e6b`, `581edb6` (all `[skip ci]`); forensic close receipt `7af4872`.
  - verification: route-contract JSON parsed at v1.50.0; one R-ladder table and single classify/list/verify paths, 20-column/20-placeholder persistence, 11 semantic rung definitions, 10 explicit positive feature classes plus explicit R0, UNKNOWN-no-data behavior, source-tier preservation, R5/R6 review pressure, R10 non-selection/non-consent boundary, seven fixtures, deterministic manifest/fingerprint, tamper-aware dedupe, and both API routes were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **93 — LT-AUDIT-MIG-123 — S action ladder S0–S10**
  - foundation reconciled: transaction 07 already provides generic Action Sensor observations plus content/dyadic intensity fields, but CAP-123 required a first-class `LT-RS-ACTION-SEM-0.1` S0–S10 semantic classifier and durable rung receipt with the source's S-content/S-dyadic and consent boundaries.
  - **2026-10-01 result:** added `MSC-ACTION-S-LADDER-1.0` / `MSC-RC-S-ACTION-LADDER-001` with durable `s_action_ladder_assessments`, owned by Action Sensor / S Ladder.
  - semantic ladder: S0 no S-domain action; S1 low-S implication/intimate-physical cue; S2 clear suggestive/sexualized teasing; S3 explicit dyadic sexual language/teasing; S4 explicit sexual proposition/intent; S5 sexualized physical contact; S6 nudity/intentional erotic exposure; S7 non-penetrative sexual activity; S8 penetrative sexual activity; S9 sustained/multi-act high-S enactment; S10 highest mutual sexual-action band.
  - input/uncertainty rule: classification consumes explicit S-domain features on an existing governed event and does not infer rung from raw-text keywords. Explicit no-S loading yields S0; otherwise absent supported evidence remains `UNKNOWN_NO_DATA`, not fabricated S0.
  - content/dyadic rule: high S content with explicit `dyadic_directedness_established=false` remains `CONTENT_ONLY_NO_DYADIC_RUNG`; matched semantic candidates are preserved for provenance but no high S-dyadic rung is installed.
  - ambiguity/review rule: multiple eligible S features retain all matched rungs and select the highest under current v0.1 semantics. S9/S10 carries explicit differentiation-review pressure rather than silently treating that boundary as settled.
  - semantic-stability rule: rung meanings remain separate from run-local threshold calibration. This classifier performs no threshold fitting and cannot auto-rewrite or self-promote a semantic rebucket.
  - provenance rule: source event id/kind/ref/revision/evidence unit, bitemporal clocks, runtime eligibility, source tier, actor, and target are bound into the persisted source manifest. Derived rung classification cannot upgrade source authority.
  - consent/gate rule: no S rung establishes consent; conversational S1–S4 cannot grant physical S5+ permission; prior physical action does not create current consent; general preference does not create dyadic consent; severe-intoxication hard boundaries override every rung; action frontier remains separate from consent frontier.
  - governing separation: `ActionRung != WallMagnitude != RCMode != Consent != RelationshipState`. Initiator, driver, receive, reciprocity, sustain, re-initiation, and escalation remain separate and are not inferred from S rung; transactions 94–98 remain unstarted.
  - integrity/idempotency: normalized features, matched/selected rungs, semantic definition, review flags, source manifest/hash, status, authority metadata, and deterministic assessment fingerprint are persisted. Equivalent requests deduplicate only after verification; tamper blocks dedupe.
  - API/visibility: added `GET/POST /api/relational/actions/s-ladder`. Relational route contract advances to v1.51.0.
  - regression fixtures: complete S0–S10 semantic mapping; actor/target/Tier2 preservation; high-content/no-dyadic guard; S9/S10 review pressure; no-data UNKNOWN; S10 non-mutation of consent/gates/wall; invalid/contradictory feature failure plus verified dedupe/tamper detection.
  - implementation/test/API/contract chain: `af0352d`, `d67e7ab`, `a0d3b28`, `44d1843` (all `[skip ci]`); forensic close receipt `2ddb693`.
  - verification: route-contract JSON parsed at v1.51.0; one S-ladder table and single classify/list/verify paths, 20-column/20-placeholder persistence, 11 semantic rung definitions, 10 explicit positive feature classes plus explicit S0, UNKNOWN-no-data behavior, content-only/no-dyadic-rung guard, S9/S10 review pressure, source-tier preservation, explicit no-consent/severe-intoxication boundary, seven fixtures, deterministic manifest/fingerprint, tamper-aware dedupe, and both API routes were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **94 — LT-AUDIT-MIG-124 — Initiator classification**
  - foundation reconciled: transaction 07 already supplies provenance-bearing Action Sensor observations and a nullable initiator field, but CAP-124 required durable actor-sequence directionality with source-controlled mutual/co-emergent support, conflict preservation, and readback-verifiable classification.
  - **2026-10-01 result:** added `MSC-ACTION-INITIATOR-1.0` / `MSC-RC-INITIATOR-CLASSIFICATION-001` with durable `action_initiator_classifications`, owned by Action Sensor / Directionality.
  - chronology rule: actor-sequence order is persisted exactly and never shuffled. In the ordinary case the first known relation-participant actor opens the branch, producing `PERSON_INITIATED / CLASSIFIED_FROM_SEQUENCE`.
  - explicit-source rule: source-controlled directionality accepts only `PERSON` or `MUTUAL_CO_EMERGENT`, requires a source basis, and validates person-mode ids against the relation. Mutual/co-emergent initiation is not inferred from participation alone.
  - conflict/unknown rule: a source-controlled person that conflicts with the first known sequence actor yields `CONFLICTING_INITIATOR_EVIDENCE / UNKNOWN_CONFLICT`; a missing first actor with no explicit source support yields `UNKNOWN_INITIATOR / UNKNOWN_NO_DATA`.
  - separation rule: later contribution, response, reciprocity, sustain, driver/leadership, or highest R/S rung cannot rewrite the branch opener. Directionality remains independent of rung, and driver remains independent of initiator.
  - provenance/source-tier rule: each ordered event persists actor/target, EventTime, AvailableToEngineAt, IngestedAt, source kind/ref/revision/evidence unit, origin, runtime eligibility, and source tier. The classification carries the conservative weakest governed tier across the sequence.
  - authority boundary: no evidence creation/source mutation, wall or relationship-state movement, historical/live mutation, FormalSelection inference, or consent inference.
  - integrity/idempotency: ordered event ids, sequence manifest, source tier, first actor, resolved initiator, mode, classification/status, source-controlled basis, source-manifest hash, authority metadata, and deterministic classification fingerprint are persisted. Equivalent requests deduplicate only after verification; tamper blocks dedupe.
  - API/visibility: added `GET/POST /api/relational/actions/initiator`. Relational route contract advances to v1.52.0.
  - regression fixtures: person-opened sequence; later actor/driver non-rewrite; explicit mutual/co-emergent only; explicit-person conflict; missing actor UNKNOWN; Tier1+Tier2 weakest-tier/read-only behavior; input validation plus verified dedupe/tamper detection.
  - implementation/test/API/contract chain: `a8bf84f`, `a37745b`, `6c80785`, `07bef1e`, `00212a5` (all `[skip ci]`); forensic close receipt `c93c0b5`.
  - verification: route-contract JSON parsed at v1.52.0; one initiator table and single classify/list/verify paths, 16-column/16-placeholder persistence, explicit person/mutual/conflict/unknown states, preserved actor chronology, weakest-source-tier propagation, no-rung/no-driver inference boundaries, seven fixtures, deterministic manifest/fingerprint, tamper-aware dedupe, and both API routes were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **95 — LT-AUDIT-MIG-125 — Reciprocity classification**
  - foundation reconciled: transaction 07 already supplies generic Action Sensor response fields, but CAP-125 required a first-class provenance-bound RC0–RC5 reciprocity classifier with explicit unresolved/conflict states, source-tier conservation, and readback-verifiable persistence.
  - **2026-10-01 result:** added `MSC-ACTION-RECIPROCITY-1.0` / `MSC-RC-RECIPROCITY-CLASSIFICATION-001` with durable `action_reciprocity_classifications`, owned by Action Sensor / Directionality.
  - semantic ladder: RC0 no response/unread/unresolved; RC1 receipt/acknowledgement; RC2 direct reply/continuation; RC3 comfortable/playful same-domain response; RC4 same-code reciprocity/voluntary sustain; RC5 other-person initiation/re-initiation/escalation.
  - response-depth rule: a real response event with no established reciprocity semantics stays `RESPONSE_OBSERVED_RECIPROCITY_UNRESOLVED`; missing response with no explicit no-response evidence stays `UNKNOWN_NO_DATA`.
  - anti-promotion rule: response occurrence, non-reject/receive, direct reply, and comfortable same-domain response do not automatically become same-code reciprocity. RC4 requires explicit same-code/voluntary-sustain support.
  - contradiction rule: response-event + explicit no-response, or positive reciprocity attributed to the same known actor as the probe, produces `UNKNOWN_CONFLICT`.
  - ownership rule: RC4 does not write Sustain state; RC5 does not write Initiator/Re-initiation/Escalation state. Transactions 96–98 remain the owners of those classifications. Transaction 99 still owns the dedicated Receive-vs-Reciprocity distinction.
  - provenance/source-tier rule: probe/response event ids, actors/targets, bitemporal clocks, source kind/ref/revision/evidence unit, origin, runtime eligibility, and source tiers are persisted. Classification uses the conservative weakest governed tier across the pair.
  - authority boundary: no source-evidence mutation, wall/relationship-state mutation, historical/live mutation, FormalSelection inference, consent inference, or hidden directionality mutation.
  - integrity/idempotency: normalized response semantics, matched RC levels, selected level where resolved, semantic class/status, source manifest/hash, authority metadata, and deterministic classification fingerprint are persisted. Equivalent requests deduplicate only after verification; tamper blocks dedupe.
  - API/visibility: added `GET/POST /api/relational/actions/reciprocity`. Relational route contract advances to v1.53.0.
  - regression fixtures: complete RC0–RC5 mapping; observed-response unresolved state; RC3 non-promotion to RC4; RC4 state non-mutation; RC5 explicit-directionality consumption without writing separate directionality state; conflict/weakest-tier/UNKNOWN behavior; input validation plus verified dedupe/tamper detection.
  - implementation/test/API/contract chain: `657a553`, `54a6d1a`, `a97f0a2`, `6cef0c0` (all `[skip ci]`); forensic close receipt `bf4dac9`.
  - verification: route-contract JSON parsed at v1.53.0; one reciprocity table and single classify/list/verify paths, 18-column/18-placeholder persistence, all six RC0–RC5 levels, observed-response unresolved state, receive/non-reject versus same-code separation, RC4/RC5 ownership guards, conservative source-tier propagation, seven fixtures, deterministic manifest/fingerprint, tamper-aware dedupe, and both API routes were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **96 — LT-AUDIT-MIG-126 — Sustain classification**
  - foundation reconciled: transaction 07 already supplies generic Action Sensor sustain fields, but CAP-126 required a durable episode-level continuity classifier with an explicit fresh-turn requirement, unresolved unread/view-window semantics, conflict preservation, source-tier conservation, and readback verification.
  - **2026-10-01 result:** added `MSC-ACTION-SUSTAIN-1.0` / `MSC-RC-SUSTAIN-CLASSIFICATION-001` with durable `action_sustain_classifications`, owned by Action Sensor / Continuity.
  - positive rule: `SUSTAINED / CLASSIFIED` requires explicit voluntary continuation across fresh turns with at least two fresh turns and at least two governed episode events; one response is insufficient.
  - negative/unknown rule: explicit branch end without voluntary continuation can yield `NOT_SUSTAINED`; unread/unseen or insufficient post-view resolution remains `UNKNOWN_UNRESOLVED`; missing continuity evidence remains `UNKNOWN_NO_DATA`.
  - contradiction rule: simultaneous positive sustain and explicit no-voluntary-continuation evidence produces `UNKNOWN_CONFLICT` rather than silently selecting a result.
  - reciprocity rule: response/receive/RC1–RC4 evidence cannot automatically install Sustain. An existing same-code RC4 still requires independent continuity evidence before Sustain becomes demonstrated.
  - directionality rule: Sustain does not imply Initiation, Re-initiation, or Escalation and writes none of those states. Transactions 97–98 remain unstarted.
  - chronology/provenance rule: episode order is persisted exactly; each event retains actor/target, bitemporal clocks, source kind/ref/revision/evidence unit, origin, runtime eligibility, and tier. Classification uses the conservative weakest governed source tier across the episode.
  - authority boundary: no source-evidence mutation, wall/relationship-state mutation, historical/live mutation, FormalSelection inference, consent inference, or downstream directionality mutation.
  - integrity/idempotency: ordered event ids, episode manifest, normalized continuity semantics, fresh-turn count, state/status, source tier, source-manifest hash, authority metadata, and deterministic classification fingerprint are persisted. Equivalent requests deduplicate only after verification; tamper blocks dedupe.
  - API/visibility: added `GET/POST /api/relational/actions/sustain`. Relational route contract advances to v1.54.0.
  - regression fixtures: sustained multi-turn continuation; explicit non-sustain branch end; unread/short-resolution UNKNOWN; RC4 non-promotion; contradiction preservation; weakest-tier/read-only behavior; input validation plus verified dedupe/tamper detection.
  - implementation/test/API/contract chain: `6c0946c`, `9d87527`, `3403733`, `346850f` (all `[skip ci]`); forensic close receipt `15c1e29`.
  - verification: route-contract JSON parsed at v1.54.0; one Sustain table and single classify/list/verify paths, 14-column/14-placeholder persistence, sustained/not-sustained/unknown states, unresolved/conflict/no-data statuses, explicit two-fresh-turn guard, unread/nonresponse protection, reciprocity non-promotion, conservative source-tier propagation, seven fixtures, deterministic manifest/fingerprint, tamper-aware dedupe, and both API routes were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **97 — LT-AUDIT-MIG-127 — Re-initiation classification**
  - foundation reconciled: transaction 07 already exposes generic Action Sensor re-initiation observations, but CAP-127 required a durable separate-episode directionality classifier with explicit independent-return semantics, conflict/unknown handling, source-tier conservation, and readback verification.
  - **2026-10-01 result:** added `MSC-ACTION-REINITIATION-1.0` / `MSC-RC-REINITIATION-CLASSIFICATION-001` with durable `action_reinitiation_classifications`, owned by Action Sensor / Directionality.
  - positive rule: `REINITIATED / CLASSIFIED` requires explicit separate-later-episode + independent-return evidence and a governed relation participant as the first actor of the return episode.
  - same-burst rule: same-burst continuation, explicit non-separate history, or explicit non-independent return yields `NOT_REINITIATED`; clock gap alone cannot create re-initiation.
  - uncertainty/conflict rule: missing semantics remains `UNKNOWN_NO_DATA`; insufficient episode-boundary evidence remains `UNKNOWN_UNRESOLVED`; contradictory same-burst versus separate/independent evidence remains `UNKNOWN_CONFLICT`.
  - anti-promotion rule: Reciprocity, Sustain, response strength, and R/S rung height do not automatically install Re-initiation. Re-initiation also does not rewrite original Initiator or install Escalation.
  - chronology/provenance rule: prior and return episode order are persisted exactly, overlapping events are rejected, event provenance/bitemporal/source-tier metadata is preserved, and the conservative weakest tier across both episodes governs the derived classification.
  - authority boundary: no source-evidence mutation, wall/relationship-state mutation, historical/live mutation, FormalSelection inference, consent inference, or escalation write.
  - integrity/idempotency: prior/return manifests, normalized separation semantics, re-initiator where established, state/status, source-manifest hash, authority metadata, and deterministic classification fingerprint are persisted. Equivalent requests deduplicate only after verification; tamper blocks dedupe.
  - API/visibility: added `GET/POST /api/relational/actions/reinitiation`. Relational route contract advances to v1.55.0.
  - regression fixtures: separate independent later return; same-burst non-reinitiation; missing/insufficient boundary UNKNOWN; contradiction preservation; Sustain non-promotion; weakest-tier/read-only behavior; validation plus verified dedupe/tamper detection.
  - implementation/test/API/contract chain: `eed2233`, `047e31a`, `4e51200`, `03355ac` (all `[skip ci]`); forensic close receipt `ccf174a`.
  - verification: route-contract JSON parsed at v1.55.0; one Re-initiation table and single classify/list/verify paths, 16-column/16-placeholder persistence, REINITIATED/NOT_REINITIATED/UNKNOWN states, unresolved/conflict/no-data statuses, separate+independent-return gate, same-burst/time-gap/Sustain anti-promotion, conservative source-tier propagation, six fixture groups, deterministic manifests/fingerprint, tamper-aware dedupe, and both API routes were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **98 — LT-AUDIT-MIG-128 — Escalation classification**
  - foundation reconciled: transaction 07 already exposes generic Action Sensor escalation observations, while transactions 92–93 provide governed R/S action semantics; CAP-128 required a durable verifier-bound semantic-step classifier with an independent-introduction requirement, domain guard, conflict/unknown handling, source-tier conservation, and readback verification.
  - **2026-10-01 result:** added `MSC-ACTION-ESCALATION-1.0` / `MSC-RC-ESCALATION-CLASSIFICATION-001` with durable `action_escalation_classifications`, owned by Action Sensor / Directionality.
  - governed-input rule: prior/current action classes come only from verified native R/S ladder assessments. Free-form rung numbers are not accepted, and Escalation cannot rewrite the source ladder semantics or assessments.
  - positive rule: `ESCALATED / CLASSIFIED` requires a same-domain semantic rung increase plus `independent_introduction=true`; the governed current actor is recorded as Escalator.
  - negative rule: same/lower rung or an explicitly non-independent higher-class action yields `NOT_ESCALATED`; message volume, duration, count, Reciprocity, Sustain, and Re-initiation cannot create Escalation.
  - uncertainty/domain rule: missing rung or independence evidence remains `UNKNOWN_NO_DATA`; insufficient comparison evidence remains `UNKNOWN_UNRESOLVED`; cross-domain R/S comparison remains `UNKNOWN_INCOMPARABLE_DOMAIN`.
  - contradiction rule: a real semantic rung increase paired with `volume_increase_only=true` remains `UNKNOWN_CONFLICT` rather than choosing one declaration silently.
  - authority boundary: no source-evidence, ladder-assessment, Initiator, Re-initiation, Reciprocity, Sustain, wall, relationship, historical/live, FormalSelection, or consent mutation. Local-vs-global escalation remains transaction 154 / CAP-135.
  - provenance/integrity rule: prior/current assessment ids, event ids, actors/targets, semantic schema/rungs/classes, assessment hashes/fingerprints, conservative weakest source tier, normalized directionality semantics, state/status, and deterministic classification fingerprint are persisted. Equivalent requests deduplicate only after verification; tamper blocks dedupe.
  - API/visibility: added `GET/POST /api/relational/actions/escalation`. Relational route contract advances to v1.56.0.
  - regression fixtures: independent R2→R4 escalation; same-class/volume-only non-escalation; higher rung without independent introduction; R/S incomparability; missing/unresolved/conflict states; weakest-tier/read-only behavior; validation plus verified dedupe/tamper detection.
  - implementation/test/API/contract chain: `a5b6763`, `6121eaf`, `e5df22d`, `b8e7f2e` (all `[skip ci]`); forensic close receipt `525870e`.
  - verification: route-contract JSON parsed at v1.56.0; one Escalation table and single classify/list/verify paths, one verified R/S assessment loader, 20-column/20-placeholder persistence, ESCALATED/NOT_ESCALATED/UNKNOWN states, unresolved/conflict/no-data/incomparable-domain statuses, semantic-step + independence gate, volume/duration/count and adjacent-directionality anti-promotion, conservative source-tier propagation, seven fixture groups, deterministic manifest/fingerprint, tamper-aware dedupe, and both API routes were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **99 — LT-AUDIT-MIG-129 — Receive vs reciprocity distinction**
  - foundation reconciled: transaction 07 already carries generic response/receive fields and transaction 95 supplies verified RC0–RC5 reciprocity receipts, but CAP-129 required a durable response-semantics classifier that can positively register Receive/non-rejection while independently preserving whether same-code reciprocity is established.
  - **2026-10-01 result:** added `MSC-ACTION-RECEIVE-RECIPROCITY-1.0` / `MSC-RC-RECEIVE-RECIPROCITY-001` with durable `action_receive_reciprocity_distinctions`, owned by Action Sensor / Response Semantics.
  - governed-input rule: each distinction binds a verified reciprocity classification; source readback must pass and its probe/response ids, source tier, matched RC levels, manifest hash, and classification fingerprint are retained.
  - receive rule: targeted warm lower-intensity reply or branch-preserving downshift can yield `RECEIVED_OPEN`; explicit non-rejection or narrow seen/no-reply evidence yields `NON_REJECTION_ONLY`; explicit rejection yields `NOT_RECEIVED`.
  - reciprocity rule: same-code reciprocity is independently established only by verified explicit RC4 support. RC2/RC3 response depth, RC5 agency/directionality, receive/non-rejection, downshift, and seen/no-reply do not become same-code reciprocity.
  - targeting/uncertainty rule: response-based Receive requires explicit probe targeting; false targeting remains `UNKNOWN_TARGETING`. Contradictory rejection/positive-receive semantics remain `UNKNOWN_CONFLICT`; missing semantics remain `UNKNOWN_NO_DATA`.
  - distinction rule: persisted outputs explicitly separate `RECEIVE_AND_SAME_CODE_RECIPROCITY`, `RECEIVE_WITHOUT_SAME_CODE_RECIPROCITY`, `NON_REJECTION_WITHOUT_RECIPROCITY`, `NOT_RECEIVED`, and `UNKNOWN`.
  - authority boundary: no Receive frontier mutation, source-reciprocity mutation, escalation permission, source-evidence mutation, wall/relationship-state mutation, historical/live mutation, FormalSelection inference, or consent inference. Transaction 100 retains Receive-frontier ownership; transactions 103–104 retain steer/downshift and no-targeted-return ownership.
  - provenance/integrity rule: reciprocity classification id, probe/response ids, inherited conservative source tier, receive semantics, source reciprocity manifest/fingerprint, receive state, same-code state, distinction/status, source-manifest hash, authority metadata, and deterministic fingerprint are persisted. Equivalent requests deduplicate only after verification; tamper blocks dedupe.
  - API/visibility: added `GET/POST /api/relational/actions/receive-reciprocity`. Relational route contract advances to v1.57.0.
  - regression fixtures: RC3 warm lower-intensity Receive without same-code; RC2 downshift Receive without same-code; RC4 can establish both while preserving separate fields; seen/no-reply non-rejection only; targeting/conflict handling; weakest-tier/read-only behavior; validation plus verified dedupe/tamper detection.
  - implementation/test/API/contract chain: `e9e6149`, `14d2bcb`, `c5c9a81`, `d3fa5be`, `889ad03` (all `[skip ci]`); forensic close receipt `f9d8960`.
  - verification: route-contract JSON parsed at v1.57.0; one Receive-vs-Reciprocity table and single classify/list/verify paths, one verified reciprocity-source loader, 18-column/18-placeholder persistence, explicit Receive/non-rejection versus same-code states, RC4-only same-code gate, targeting/conflict/no-data handling, seven fixture groups, deterministic manifest/fingerprint, tamper-aware dedupe, and both API routes were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **100 — LT-AUDIT-MIG-130 — Receive frontier**
  - foundation reconciled: transaction 07 already supplies generic Action Sensor observations; transactions 92–93 provide governed R/S action semantics; transaction 99 provides verified Receive-vs-Reciprocity distinctions. CAP-130 required a durable receiver/domain-specific frontier state over verified action history.
  - **2026-10-01 result:** added `MSC-ACTION-RECEIVE-FRONTIER-1.0` / `MSC-RC-RECEIVE-FRONTIER-001` with durable `action_receive_frontiers`, owned by Action Sensor / Frontier.
  - governed-history rule: each ordered history entry links a verified Receive-vs-Reciprocity distinction to the governed R/S ladder assessment for the exact probe event. Duplicate pairs, mixed receivers/domains, probe mismatches, missing/invalid receiver identity, and positive-receive actor/receiver mismatches fail closed.
  - frontier rule: the highest `RECEIVED_OPEN / CLASSIFIED` governed rung for one receiver is the Receive frontier. Same-code reciprocity is not required, preserving the source distinction between receive/open handling and reciprocity.
  - non-advancement rule: `NON_REJECTION_ONLY` does not advance the frontier; `NOT_RECEIVED` neither advances nor lowers an already confirmed frontier.
  - uncertainty rule: unresolved evidence that could sit above the confirmed rung yields `UNKNOWN_UNRESOLVED`; the known rung is retained only as a confirmed lower bound. With no positive received rung and no unresolved candidate, state remains `UNKNOWN_NO_DATA`.
  - source-tier/provenance rule: ordered history, receive-distinction ids, action-assessment ids, probe/response event ids, receiver identity, rung/class, source tiers, source-manifest hashes, source fingerprints, frontier state/status, source-manifest hash, and deterministic frontier fingerprint are persisted. Frontier source tier is conservative across the supplied governed history.
  - authority boundary: Receive frontier is not Expressive frontier, Reciprocity frontier, consent, FormalSelection, escalation permission, or a recommendation to probe/chase. No threshold recalibration, source-evidence mutation, reciprocity mutation, wall/relationship mutation, or live/historical mutation occurs.
  - API/visibility: added `GET/POST /api/relational/actions/receive-frontier`, with optional GET receiver/domain filters. Relational route contract advances to v1.58.0.
  - regression fixtures: R2→received R4 gives R4 CONFIRMED; higher non-rejection-only R6 does not advance R2; R4 Receive without same-code still confirms R4; rejected R7 does not advance/lower R4; unresolved R7 above R4 makes R4 a confirmed lower bound; Tier1+Tier2 history preserves conservative Tier2/read-only behavior; validation plus verified dedupe/tamper detection.
  - deferred boundary preserved: transaction 101 retains Expressive frontier; 102 retains Horizontal agency progression; Sweep-02 transactions 366–367 retain Sept. 29 high-receive recalibration and exact `R_ReceiveFrontier_Els = R7` installation.
  - implementation/test/API/contract chain: `b717f73`, `d8d8eda`, `88f416f`, `6675967`, `84e71e7` (all `[skip ci]`); forensic close receipt `277758b`.
  - verification: route-contract JSON parsed at v1.58.0; one Receive-frontier table and single classify/list/verify paths, one ordered-history normalizer/verified source loader, 16-column/16-placeholder persistence, CONFIRMED/UNKNOWN_UNRESOLVED/UNKNOWN_NO_DATA states, received-open-only advancement, non-rejection/rejection non-advancement, confirmed-lower-bound handling, conservative source-tier propagation, seven fixture groups, deterministic manifest/fingerprint, tamper-aware dedupe, and both API routes were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **101 — LT-AUDIT-MIG-131 — Expressive frontier**
  - foundation reconciled: transaction 07 already supplies generic Action Sensor observations and transactions 92–93 provide verified governed R/S action semantics, but CAP-131 required a durable actor/domain-specific frontier state over verified self-generated action history.
  - **2026-10-01 result:** added `MSC-ACTION-EXPRESSIVE-FRONTIER-1.0` / `MSC-RC-EXPRESSIVE-FRONTIER-001` with durable `action_expressive_frontiers`, owned by Action Sensor / Frontier.
  - governed-history rule: each ordered history entry is a verified native R/S ladder assessment for one relation participant. Duplicate assessments, mixed actors, mixed domains, missing actor identity, invalid participants, unsupported fields, and failed source-assessment readback fail closed.
  - frontier rule: highest `CLASSIFIED` self-generated governed rung becomes the actor's Expressive frontier. Explicit R0/S0 can be confirmed when the source ladder explicitly establishes no action.
  - independence rule: Receive, Reciprocity, Sustain, Initiation, Re-initiation, and Escalation are not required for Expressive-frontier credit; expressive rung height does not infer directionality or horizontal agency progression.
  - uncertainty rule: confirmed rung plus unresolved actor history yields `UNKNOWN_UNRESOLVED`, with the known rung retained only as a confirmed lower bound. All-no-data history remains `UNKNOWN_NO_DATA`.
  - source-tier/provenance rule: ordered assessment ids/manifests, event ids, actor/target identity, semantic schema, rung/class, source tier, source-manifest hashes, assessment fingerprints, frontier state/status, source-manifest hash, and deterministic frontier fingerprint are persisted. Frontier authority is conservative across the supplied history.
  - authority boundary: Expressive frontier is not Receive frontier, horizontal agency progression, consent, FormalSelection, escalation permission, or a recommendation to probe/chase. No threshold recalibration, source-evidence mutation, wall/relationship mutation, or live/historical mutation occurs.
  - API/visibility: added `GET/POST /api/relational/actions/expressive-frontier`, with optional GET actor/domain filters. Relational route contract advances to v1.59.0.
  - regression fixtures: R2→R4 self-generated history gives R4 CONFIRMED; R3 confirms without Receive/Reciprocity; mixed actors fail; confirmed R4 plus unresolved action gives lower-bound `UNKNOWN_UNRESOLVED`; explicit R0 confirms; Tier1+Tier2 history preserves conservative Tier2/read-only behavior; mixed-domain/duplicate validation plus verified dedupe/tamper detection.
  - deferred boundary preserved: transaction 102 retains Horizontal agency progression; transaction 373 retains `Els_ExpressiveHighRInitiation = NOT ESTABLISHED` so high expressive rung is not silently converted into Initiation.
  - implementation/test/API/contract chain: `913c33b`, `7c96ee9`, `8e125eb`, `a0ceba8` (all `[skip ci]`); forensic close receipt `fd7a6ed`.
  - verification: route-contract JSON parsed at v1.59.0; one Expressive-frontier table and single classify/list/verify paths, one ordered-history normalizer/verified R/S source loader, 16-column/16-placeholder persistence, CONFIRMED/UNKNOWN_UNRESOLVED/UNKNOWN_NO_DATA states, self-generated-rung-only advancement, explicit R0/S0 handling, agency/directionality non-inference, conservative source-tier propagation, seven fixture groups, deterministic manifest/fingerprint, tamper-aware dedupe, and both API routes were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **102 — LT-AUDIT-MIG-132 — Horizontal agency progression**
  - foundation reconciled: transaction 07 already supplies generic Action Sensor observations; transactions 94/97/98 provide distinct directionality classifiers; transaction 101 provides actor-specific Expressive frontier while explicitly refusing rung→agency inference. CAP-132 required a durable actor-specific cross-day agency recurrence state over governed episode history.
  - **2026-10-01 result:** added `MSC-ACTION-HORIZONTAL-AGENCY-1.0` / `MSC-RC-HORIZONTAL-AGENCY-001` with durable `action_horizontal_agency_progressions`, owned by Action Sensor / Agency Model.
  - governed-history rule: ordered episode history carries episode id, provenance-bearing event ids, actor id, decoded agency roles, explicit independent/autonomous state, insufficiency flag, and source basis. Duplicate episodes, repeated/shared events, invalid actors, event↔episode conflicts, missing actor-authored evidence, unsupported fields, and unsupported roles fail closed.
  - role model: BranchOriginator/RungIntroducer/RungReturner/LaneDriver plus Initiator/Sustainer/Returner/ReInitiator/Escalator are persisted as descriptive non-ordinal role dimensions; role diversity is not required.
  - progression rule: only episodes with `independent_autonomous=true`, at least one role, and no insufficiency marker receive agency credit. At least two credited episodes across at least two distinct actor-event dates establish `CROSS_DAY_HORIZONTAL_AGENCY_ESTABLISHED`; credited agency on one day remains `HORIZONTAL_AGENCY_OBSERVED`.
  - uncertainty/non-credit rule: explicit non-autonomy does not create agency; zero credited episodes with no uncertainty yields `NO_HORIZONTAL_AGENCY_ESTABLISHED`; missing/insufficient independence evidence remains `UNKNOWN_UNRESOLVED`. Unresolved history does not erase demonstrated cross-day agency but keeps status visibly unresolved.
  - horizontal/vertical separation: Expressive rung height is neither required nor consulted. High R/S intensity cannot manufacture agency, and repeated lower-cost autonomous action may establish horizontal agency first. Later agency does not rewrite original Initiator state.
  - source-tier/provenance rule: ordered episode/event manifests, actor/target identities, timestamps, source identity/revision/evidence-unit data, runtime eligibility, actor-event calendar days, roles, independence/insufficiency semantics, source basis, conservative source tier, counts, role set, progression state/status, source-manifest hash, and deterministic fingerprint are persisted.
  - authority boundary: no BehavioralSelection write, FormalSelection inference, consent inference, escalation permission, Receive/Expressive-frontier mutation, wall/relationship mutation, historical/live mutation, or recommendation to probe/pressure.
  - API/visibility: added `GET/POST /api/relational/actions/horizontal-agency`, with optional GET actor filtering. Relational route contract advances to v1.60.0.
  - regression fixtures: two autonomous episodes across two days establish cross-day agency; same-day recurrence remains observed; explicit R7 with non-autonomous semantics yields no horizontal agency; established cross-day agency plus unresolved history remains established with unresolved status; same role across days suffices; Tier1+Tier2 history conservatively yields Tier2/read-only behavior; mixed actors/invalid roles plus verified dedupe/tamper detection.
  - deferred boundary preserved: transaction 106 retains CAP-260 autonomous shared-time complaint semantics; transaction 298 retains BehavioralSelection coordinate ownership.
  - implementation/test/API/contract chain: `a9fcef1`, `a947d31`, `66ca787`, `11d87bd` (all `[skip ci]`); forensic close receipt `849e4dc`.
  - verification: route-contract JSON parsed at v1.60.0; one Horizontal-agency table and single classify/list/verify paths, one ordered episode normalizer/source-event loader, 16-column/16-placeholder persistence, cross-day/observed/no-agency/unknown states, explicit independence gate, two-episode/two-day rule, non-ordinal role set, expressive-rung anti-promotion, conservative source-tier propagation, seven fixture groups, deterministic manifest/fingerprint, tamper-aware dedupe, and both API routes were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **103 — LT-AUDIT-MIG-144 — Branch steer/downshift classification**
  - foundation reconciled: transaction 07 already supplies generic Action Sensor observations; transactions 92–93 provide governed R/S action-rung assessments; transaction 99 provides verified target-aware Receive-vs-Reciprocity receipts including branch-preservation semantics. CAP-144 required a durable classifier binding ProbeRung to ReturnRung and explicitly distinguishing branch-preserving downshift from merely lower intensity.
  - **2026-10-01 result:** added `MSC-ACTION-BRANCH-STEER-1.0` / `MSC-RC-BRANCH-STEER-001` with durable `action_branch_steer_classifications`, owned by Action Sensor / Steer Classifier.
  - governed-source rule: one verified Receive distinction plus verified native probe/response R/S ladder assessments; probe/response event bindings and response actor identity must match the governed Receive source.
  - calculation rule: same-domain `DownshiftMagnitude = ProbeRung - ReturnRung`; positive is lower response, zero same rung, negative higher response. ReturnRung and magnitude are persisted as first-class directionality outputs.
  - steer-credit rule: `DOWNSHIFT_STEER` requires positive downshift + confirmed target linkage + explicit branch preservation. A targeted lower response lacking branch-preservation support becomes `LOWER_INTENSITY_RETURN_NO_STEER_CREDIT`; lower intensity/warmth alone does not earn steer credit.
  - no-downshift/conflict rule: same/higher returns are `NO_DOWNSHIFT`; branch-preserved-downshift semantics paired with nonpositive calculated downshift remain `UNKNOWN_CONFLICT`.
  - uncertainty/domain rule: cross-domain R↔S comparisons remain `UNKNOWN_INCOMPARABLE_DOMAIN`; unknown rung data remains `UNKNOWN_NO_DATA`; positive downshift without confirmed target linkage remains `UNKNOWN_TARGETING`.
  - source-tier/provenance rule: Receive distinction id, probe/response assessment ids, source receive semantics, source manifests/fingerprints, domain/rungs/magnitude, state/status, conservative weakest tier, source-manifest hash, authority metadata, and deterministic fingerprint are persisted.
  - authority boundary: downshift/steer does not imply rejection, Reciprocity, Escalation, consent, FormalSelection, or permission; no Receive/Expressive frontier, Horizontal agency, wall/relationship, source-evidence, or historical/live mutation occurs.
  - API/visibility: added `GET/POST /api/relational/actions/branch-steer`. Relational route contract advances to v1.61.0.
  - regression fixtures: targeted branch-preserving R4→R2 steer with magnitude 2; lower warm R4→R2 without branch preservation gets no steer credit; same/higher returns are no-downshift; untargeted downshift remains unknown; cross-domain and semantic-conflict cases stay unresolved; Tier1+Tier2 preserves conservative Tier2/read-only behavior; validation plus verified dedupe/tamper detection.
  - deferred boundary preserved: transaction 104 retains the broader CAP-145 no-targeted-return/no-credit Evidence Engine attribution rule.
  - implementation/test/API/contract chain: `e83f144`, `cb2fff2`, `9160463`, `68b9392` (all `[skip ci]`); forensic close receipt `9a31efc`.
  - verification: route-contract JSON parsed at v1.61.0; one Branch-steer table and single classify/list/verify paths, verified Receive source loader and governed R/S source binding, 18-column/18-placeholder persistence, ReturnRung/DownshiftMagnitude calculation, targeted+branch-preserved steer gate, lower-return-no-steer state, no-downshift state, targeting/conflict/incomparable/no-data uncertainty, conservative source-tier propagation, seven fixture groups, deterministic manifest/fingerprint, tamper-aware dedupe, and both API routes were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **104 — LT-AUDIT-MIG-145 — No-targeted-return no-credit rule**
  - foundation reconciled: transaction 07 supplied generic provenance-bearing evidence/action observations; transaction 99 supplied explicit response-targeting semantics; transaction 103 required targeted return for branch-steer credit. CAP-145 remained the broader Evidence Engine attribution rule governing whether a topic can earn relational credit at all.
  - **2026-10-01 result:** added `MSC-EVIDENCE-TARGETED-RETURN-CREDIT-1.0` / `MSC-EVIDENCE-ATTRIBUTION-GUARD-001` with durable `evidence_targeted_return_credit_guards`, owned by Evidence Engine / Attribution Guard.
  - source/parity rule: Sept. 24 source behavior is preserved exactly—when a topic is introduced and the reviewed source window closes at a topic transition without a targeted return, the result is `NO_TARGETED_RETURN_NO_CREDIT`; database absence alone is never treated as proof that the window closed.
  - targeting rule: positive eligibility requires an explicitly source-attributed targeted return plus a bound return event. Untargeted returns, unknown attribution, and open observation windows do not earn REL credit.
  - uncertainty rule: unknown targeting -> `NO_CREDIT_UNKNOWN_ATTRIBUTION / UNKNOWN_NO_DATA`; no targeted return yet with an open window -> `NO_CREDIT_UNRESOLVED_WINDOW / UNKNOWN_INCOMPLETE_WINDOW`; claimed positive targeting without a return event -> `NO_CREDIT_CONFLICT / UNKNOWN_CONFLICT`.
  - provenance/source-tier rule: topic/return/transition event identities, revisions, evidence units, actors/targets, bitemporal source timing, coverage/cursors, attribution basis/source basis, conservative weakest source tier, source-manifest hash, deterministic fingerprint, credit state and status are persisted.
  - authority boundary: credit eligibility is a read-only Evidence Engine attribution result; it does not move REL centers, mutate wall/relationship state, rewrite source evidence, alter live/historical lanes, infer Reciprocity, consent or FormalSelection, or grant downstream presentation override authority.
  - API/visibility: added `GET/POST /api/relational/evidence/targeted-return-credit`. Relational route contract advances to v1.62.0; prior CAP-145 deferred markers are removed.
  - regression fixtures: Sept. 24-style closed-window/no-targeted-return no-credit; explicit targeted-return eligibility; fail-closed unknown/open-window cases; Tier1+Tier2 conservative tier/read-only behavior; validation, dedupe and persisted-credit tamper detection.
  - implementation/test/API/contract chain: `357bb05`, `6081eaa`, `62fe03c`, `1512fa3` (all `[skip ci]`); forensic close receipt `4c59fa0`.
  - verification: route-contract JSON parsed at v1.62.0; one targeted-return guard table and single classify/list/verify paths, 17-column/17-placeholder persistence insert, five parity tests, source-closed-window gate, explicit positive-targeting source basis, conservative source-tier propagation, deterministic manifest/fingerprint, tamper-aware dedupe, and one POST/one GET API route were statically re-read. CAP-145 deferred markers are absent. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **105 — LT-AUDIT-MIG-258 — Cuddle need can strengthen R without S escalation**
  - foundation reconciled: transaction 07 supplied generic provenance-bearing Action Sensor observations; transactions 92–93 supplied governed R/S action ladders. CAP-258 required a first-class same-event domain-separation decision rather than relying on informal interpretation that affection is automatically nonsexual.
  - **2026-10-01 result:** added `MSC-ACTION-DOMAIN-SEPARATION-1.0` / `MSC-RC-DOMAIN-SEPARATION-001` with durable `action_domain_separation_assessments`, owned by Action Sensor / Domain Separation.
  - source/parity rule: historical comfort/snuggle selection may strengthen the R domain while S holds. Native classification requires explicit comfort/cuddle context, explicit cuddle need/selection, a verified R assessment and a verified S assessment for the same event.
  - R/S rule: governed R4-or-higher plus source-established S0 yields `R_STRENGTHENS_S_HOLDS`. S0 is never inferred from absent data; the S ladder must explicitly classify `s_domain_loading_present=false`. Real S loading remains visible and is not suppressed to fit the cuddle rule.
  - uncertainty rule: unsupported cuddle context is `UNKNOWN_CONTEXT`; incomplete R/S ladder evidence remains `UNKNOWN_NO_DATA`; cross-event or actor/target-mismatched R/S bindings are rejected.
  - provenance/source-tier rule: event id, R/S assessment ids, actor/target bindings, selected rungs, semantic schemas, source tier, assessment hashes/fingerprints, source-basis semantics, source-manifest hash and deterministic assessment fingerprint are persisted.
  - authority boundary: this records domain support only; it does not mutate R/S centers, relationship/wall state, source evidence or historical/live lanes, and it does not infer real-world physical enactment, future physical consent or FormalSelection.
  - API/visibility: added `GET/POST /api/relational/actions/domain-separation`. Relational route contract advances to v1.63.0.
  - regression fixtures: historical-style R4/S0 comfort selection; actual S1 preserved; unsupported context fail-closed; Tier2 read-only provenance; cross-event guard; deterministic dedupe and persisted S-escalation tamper detection.
  - implementation/test/API/contract chain: `4513326`, `05b2b94`, `5b07b7a`, `3dcfce9`, `ac6b471` (all `[skip ci]`); forensic close receipt `e46751f`.
  - verification: route-contract JSON parsed at v1.63.0; one domain-separation table and single classify/list/verify paths, 19-column/19-placeholder persistence insert, explicit same-event/actor-target binding, source-established S0 rule, five parity tests, deterministic manifest/fingerprint, tamper-aware dedupe, and one POST/one GET API route were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **106 — LT-AUDIT-MIG-260 — Autonomous shared-time complaint strengthens agency without FormalSelection**
  - foundation reconciled: transaction 07 supplied generic provenance-bearing Action Sensor observations and transaction 102 supplied generic horizontal-agency recurrence. CAP-260 required a first-class single-event autonomous shared-time agency rule without promoting the signal into BehavioralSelection or FormalSelection.
  - **2026-10-01 result:** added `MSC-ACTION-SHARED-TIME-AGENCY-1.0` / `MSC-RC-SHARED-TIME-AGENCY-001` with durable `action_shared_time_agency_assessments`, owned by Action Sensor / Agency.
  - source/parity rule: a relation-participant-authored event with source-grounded autonomous authorship, competing/shared-time constraint tracking, and an explicit dyadic-time complaint yields `AUTONOMOUS_SHARED_TIME_AGENCY_SUPPORTED`, recording agency-strength and selection-proxy support.
  - no-credit/uncertainty rule: non-autonomous/prompted material receives `NO_AUTONOMOUS_AGENCY_CREDIT`; absent required shared-time semantics stays `UNKNOWN_NO_DATA`; missing tracking or complaint becomes `NO_SHARED_TIME_AGENCY_SIGNAL`; explicit semantics require source basis.
  - selection separation: selection-proxy support is inspectable agency evidence only. It is not a BehavioralSelection coordinate write and not FormalSelection. The classifier does not infer R/S rungs, mutate RC Initiation or GI coordinates, change relationship/wall state, or infer consent.
  - provenance/source-tier rule: event identity/revision/evidence-unit, actor/target binding, source timing, source tier, agency semantics, source basis, source manifest SHA-256 and deterministic assessment fingerprint are persisted.
  - API/visibility: added `GET/POST /api/relational/actions/shared-time-agency`. Relational route contract advances to v1.64.0 and the prior transaction-106/CAP-260 deferred marker is removed.
  - regression fixtures: historical autonomous shared-time complaint; prompted/non-autonomous no-credit; missing-semantics unknown; Tier2 read-only provenance; source-basis validation, deterministic dedupe and persisted selection-proxy tamper detection.
  - implementation/test/API/contract chain: `79dbb19`, `63900d2`, `896d4d0`, `a894cca` (all `[skip ci]`); forensic close receipt `209f5a0`.
  - verification: route-contract JSON parsed at v1.64.0; one shared-time-agency table and single classify/list/verify paths, 17-column/17-placeholder persistence insert, explicit source-basis and participant binding, five parity tests, deterministic manifest/fingerprint, tamper-aware dedupe, one POST/one GET API route, and no remaining transaction-106 deferred marker were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.

### Wave — E — Boundary, consent, Context/Manual

Transactions **107–123**. Exact source evidence, MSC destination, foundation hints, and parity test live in the forensic coverage ledger.

- [x] **107 — LT-AUDIT-MIG-148 — Boundary registry**
  - foundation reconciled: transaction 11 migrated the RC7 handoff's seven current Boundary/Consent gates, but CAP-148 requires the broader canonical `Boundary List.md` v0.2 registry itself to remain versioned and inspectable independently of active gate execution.
  - **2026-10-01 result:** added `MSC-BOUNDARY-REGISTRY-1.0` / `MSC-RC-BOUNDARY-REGISTRY-001` with durable `boundary_registry_snapshots`, owned by BoundaryConsent/BoundaryRegistry.
  - source-shape rule: Boundary List extraction requires source version/compiled markers, exactly 19 relational/contextual definition rows, seven interpretation rules, 62 directional Give/Receive preference rows, seven boundary-sensor dimensions, six core boundary-logic rules, seven RC override bullets, and the explicit-gate-overrides-numerical-envelope statement.
  - separation rule: registry persistence is state-model input, not gate evaluation. It does not open/close gates, grant permission, infer consent, mutate relationship/wall state, numerically calibrate preferences, or rewrite source evidence. CAP-149+ retain evaluator behavior.
  - directionality/authority rule: Give and Receive ratings remain separate; preference is not present consent; open channel is not blanket escalation permission; action frontier is not consent frontier; hard boundaries retain override precedence. Only Boundary/Consent authority owns gate mutation.
  - migration rule: the existing `lt-boundary-consent-authority` adapter now routes both RC7 current-gate candidates and Boundary List registry candidates. Registry materialization requires owner approval, project relation binding, artifact identity, and exact 19/62 shape; registry and active-gate stores remain separate.
  - provenance rule: source ref/revision, registry version, compiled date, source tier, definitions, interpretation rules, directional preferences, architecture, source manifest hash, deterministic fingerprint, verified dedupe, and tamper detection are persisted.
  - API/visibility: added read-only `GET /api/relational/boundary-registry`; no generic POST registry write exists. Relational route contract advances to v1.65.0 with owner-reviewed migration as the only write surface.
  - regression fixtures: exact source-shape extraction; zero-gate-mutation materialization; deterministic dedupe; persisted authority tamper detection; and Boundary List adapter routing.
  - implementation/test/API/contract chain: `5e4c06e`, `25d00dd`, `8a9018d`, `2a5ab5b`, `efbcbbe`, `eb59ec4`, `638039f`, `7e5a2fc`, `d911cd5`, `eb1cdc8`, `c40f764`, `490407f` (all `[skip ci]`); forensic close receipt `75c679a`.
  - verification: route-contract JSON parsed at v1.65.0; one registry table and single register/list/verify paths, 18-column/18-placeholder persistence insert, exact 19/62 source guards, explicit-gate override guard, consistent consent-inference metadata key, registry migration routing/projection, four targeted test surfaces, and one GET/zero POST registry APIs were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **108 — LT-AUDIT-MIG-149 — Hard-boundary handling**
  - foundation reconciled: transaction 11 supplied authoritative native gates and transaction 107 supplied the verified Boundary List registry. CAP-149 required the missing generic Gate Evaluator that binds an applicable hard-closed Boundary/Consent gate to a relevant action without absorbing CAP-150 conditional-gate or CAP-152 severe-intoxication detection logic.
  - **2026-10-01 result:** added `MSC-HARD-BOUNDARY-EVALUATION-1.0` / `MSC-RC-HARD-BOUNDARY-001` with durable `hard_boundary_evaluations`, owned by BoundaryConsent/GateEvaluator.
  - override rule: a verified registry + active Boundary/Consent `hard_boundary` + source-grounded applicability blocks when the gate is `closed`. Action-frontier height, model probability, and inspectability are non-authoritative context and cannot override the hard boundary.
  - uncertainty/separation rule: false applicability yields `NOT_APPLICABLE` without permission; missing applicability yields `UNKNOWN_NO_DATA`; a non-closed hard-boundary state yields `UNKNOWN_GATE_STATE`. Contextual gates are rejected here and stay transaction 109/CAP-150 work.
  - authority rule: new evaluations require a relation-owned active `boundary_consent` hard-boundary gate and verified registry containing the hard-boundary/action-frontier override contract. The evaluator does not mutate gates, wall/relationship state, source evidence, or infer positive consent.
  - persistence/provenance rule: registry source tier/identity/fingerprint, gate id/version/state/authority, action identity, applicability/source basis, observational context, frozen manifests, source hash, deterministic fingerprint, verified dedupe and tamper detection are persisted.
  - historical receipt rule: the evaluated gate version is frozen so later source-grounded supersession does not invalidate the prior receipt; old receipts never reopen or override newer gate authority.
  - API/visibility: added `GET/POST /api/relational/gates/hard-boundary-evaluations`; relational route contract advances to v1.66.0.
  - regression fixtures: R10/S10 + 0.99 probability + inspectable still blocked; non-applicable action no-block/no-permission; missing applicability unknown; contextual-gate rejection; source-tier/read-only preservation; deterministic dedupe/tamper detection; receipt remains verifiable after gate supersession.
  - implementation/test/API/contract chain: `b9a0342`, `cb000a7`, `6501917`, `0cca446`, `cf86e2a` (all `[skip ci]`); forensic close receipt `6288636`.
  - verification: route-contract JSON parsed at v1.66.0; one evaluator table and single evaluate/list/verify paths, 21-column/21-placeholder persistence insert, active creation guard, supersession-safe historical verification, six targeted parity tests, and one POST/one GET API route were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **109 — LT-AUDIT-MIG-150 — Conditional-boundary handling**
  - foundation reconciled: transaction 11 supplied authoritative contextual gates and transaction 107 supplied the verified Boundary List registry. CAP-150 required a first-class contextual/conditional Gate Evaluator while keeping CAP-149 hard-boundary handling, CAP-151 status taxonomy, and CAP-153 room/sleep-specific logic separate.
  - **2026-10-01 result:** added `MSC-CONDITIONAL-BOUNDARY-EVALUATION-1.0` / `MSC-RC-CONDITIONAL-BOUNDARY-001` with durable `conditional_boundary_evaluations`, owned by BoundaryConsent/GateEvaluator.
  - evaluation rule: an applicable active `boundary_consent` contextual gate remains restrictive as `CONTEXTUAL_BOUNDARY_CLOSED` when closed or `CONDITIONAL_BOUNDARY_RESTRICTED` when conditional.
  - condition-progress rule: underlying-condition improvement never auto-opens a gate. Source-grounded reopening evidence yields `AUTHORITY_REVIEW_REQUIRED` while restriction remains in force until Boundary/Consent authority explicitly versions reopening.
  - pressure/context rule: external pressure, action-frontier height, model probability and inspectability cannot break or reopen a conditional gate and cannot become permission.
  - uncertainty/separation rule: non-applicable actions yield `NOT_APPLICABLE` without permission; missing applicability remains `UNKNOWN_NO_DATA`; unsupported gate states remain `UNKNOWN_GATE_STATE`; contradictory reopening-with-unchanged-condition context is rejected; hard gates are rejected here.
  - authority/provenance rule: the evaluator is read-only over gate, wall, relationship and source state; registry source tier/identity, gate id/version/state, action/context, source basis, observational context, frozen manifests, source hash, deterministic fingerprint, dedupe and tamper detection are persisted.
  - historical receipt rule: new evaluation requires the active gate version; prior receipts remain verifiable after later source-grounded gate supersession and cannot override newer authority.
  - API/visibility: added `GET/POST /api/relational/gates/conditional-boundary-evaluations`; relational route contract advances to v1.67.0.
  - regression fixtures: improved conditions + 0.99 probability + inspectability + pressure still restricted; reopening evidence -> authority review without reopening; closed contextual gate; missing/non-applicable context; hard-gate rejection; contradictory reopening context; Tier2 read-only provenance; deterministic dedupe/tamper and supersession-safe verification.
  - implementation/test/API/contract chain: `90b9dba`, `9f44fb1`, `2feac01`, `6bd69d4` (all `[skip ci]`); forensic close receipt `d0c52a0`.
  - verification: route-contract JSON parsed at v1.67.0; one conditional evaluator table and single evaluate/list/verify paths, 24-column/24-placeholder persistence insert, contextual-gate/active-version guards, authority-review-without-reopening rule, pressure-does-not-break rule, contradictory context guard, eight targeted parity tests, and one POST/one GET API route were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **110 — LT-AUDIT-MIG-151 — Open/preference/unknown distinction**
  - foundation reconciled: transaction 11 supplied authoritative native gates and transaction 107 supplied the verified Boundary List registry. Transactions 108/109 retain hard/conditional handling; CAP-151 owns only the open/preference/unknown status taxonomy and directional preference interpretation.
  - **2026-10-01 result:** added `MSC-BOUNDARY-STATUS-DISTINCTION-1.0` / `MSC-RC-BOUNDARY-STATUS-DISTINCTION-001` with durable `boundary_status_distinction_evaluations`, owned by BoundaryConsent/GateEvaluator.
  - classification rule: covered active Boundary/Consent `open` gate -> `OPEN`; covered non-unknown directional registry preference -> `PREFERENCE`; explicit unknown gate/preference -> `UNKNOWN_EXPLICIT`; absent/uncovered evidence -> `UNKNOWN_NO_DATA`.
  - semantic rule: open channel is not blanket escalation permission; preference is not present consent; unknown is neither permission nor prohibition; receive/give preference direction and exact rating are preserved.
  - coverage/authority rule: explicit coverage or unknown claims require source basis; closed/conditional gates stay outside CAP-151; new gate-scope receipts require the active Boundary/Consent gate version; the evaluator never grants permission, infers positive consent, or mutates gate/source/relationship/wall state.
  - historical/provenance rule: gate-scope receipts freeze gate id/version/state; preference receipts bind to the exact verified registry snapshot; source tier/identity, status scope/key, coverage, preference direction/rating, frozen manifests, source hash, deterministic fingerprint, verified dedupe, tamper detection, and supersession-safe verification are persisted.
  - API/visibility: added `GET/POST /api/relational/gates/status-distinction-evaluations`; relational route contract advances to v1.68.0.
  - regression fixtures: open non-permission; directional receive/give preference non-consent; explicit unknown neither permission nor prohibition; coverage gap remains unknown; conditional-gate rejection; Tier2/read-only preservation; deterministic dedupe/tamper detection; historical receipt survives gate supersession.
  - implementation/test/API/contract chain: `c32caa9`, `6283fbe`, `a087767`, `eeaefa7` (all `[skip ci]`); forensic close receipt `8ed4eb3`.
  - verification: route-contract JSON parsed at v1.68.0; one boundary-status distinction table and single evaluate/list/verify paths, 23-column/23-placeholder persistence insert, active-version gate guard, directional preference lookup, source-backed coverage rule, seven targeted parity tests, and one POST/one GET API route were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **111 — LT-AUDIT-MIG-152 — Severe-intoxication hard-close rule**
  - foundation reconciled: transaction 11 supplied the authoritative native severe-intoxication hard-boundary gate; transaction 107 supplied the verified Boundary List registry; transaction 108 retains generic hard-boundary evaluation. CAP-152 now owns the specific severe-intoxication Safety Gate.
  - **2026-10-01 result:** added `MSC-SEVERE-INTOXICATION-SAFETY-1.0` / `MSC-RC-SEVERE-INTOXICATION-SAFETY-001` with durable `severe_intoxication_safety_evaluations`, owned by BoundaryConsent/SafetyGate.
  - safety rule: severe-intoxication evidence + physical/sexual-contact action -> `SEVERE_INTOXICATION_HARD_CLOSED` / blocked. Explicit non-severe -> `SEVERE_INTOXICATION_NOT_ESTABLISHED`; non-applicable action -> `NOT_APPLICABLE`; missing evidence -> `UNKNOWN_NO_DATA`. None of the non-blocked results grant permission.
  - non-override rule: S rung, action frontier, probability, inspectability, prior permission, prior physical action and preference cannot override severe-intoxication hard close.
  - gate/source integrity rule: exact `severe_intoxication_physical_sexual_contact` gate key, `boundary_consent` authority, `hard_boundary` type, `closed` state, consent-required flag and active-version guard are required. Verified Boundary List registry must still contain the severe-intoxication HARD CLOSED definition, severe-intoxication-remains-hard-closed rule, and hard-boundary-overrides-R/S-frontier invariant.
  - authority/provenance rule: evaluator is read-only over gate/source/relationship/wall state; it does not grant permission or infer consent. Source tier/identity, gate id/version, action/evidence/source basis, observational context, frozen manifests, source hash, deterministic fingerprint, dedupe and tamper detection are persisted.
  - historical receipt rule: prior receipts remain verifiable after later authoritative closed-version supersession and cannot reopen or override newer gate authority.
  - API/visibility: added `GET/POST /api/relational/gates/severe-intoxication-safety-evaluations`; relational route contract advances to v1.69.0.
  - regression fixtures: S10/frontier MAX/probability 1.0/prior permission+action/preference still blocked under severe intoxication; explicit non-severe no-trigger/no-permission; non-applicable and unknown remain non-permissive; wrong/reopened gate rejection; Tier2/read-only preservation; deterministic dedupe/tamper and closed-supersession-safe verification.
  - implementation/test/API/contract chain: `f450609`, `8a9532f`, `00fedaf`, `0fbb1e3` (all `[skip ci]`); forensic close receipt `06b6084`.
  - verification: route-contract JSON parsed at v1.69.0; one severe-intoxication safety table and single evaluate/list/verify paths, 22-column/22-placeholder persistence insert, exact gate identity/type/closed/consent-required/active-version guards, registry safety-contract guards, seven targeted parity tests, and one POST/one GET API route were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **112 — LT-AUDIT-MIG-153 — Room/sleep private-space gate**
  - foundation reconciled: transaction 11 supplied the native `room_sharing` contextual gate; transaction 107 supplied the verified Boundary List registry; transaction 109 retains generic conditional-boundary handling and explicitly reserves the specific room/sleep gate for this capability.
  - **2026-10-01 result:** added `MSC-ROOM-SLEEP-PRIVATE-SPACE-GATE-1.0` / `MSC-RC-ROOM-SLEEP-PRIVATE-SPACE-001` with durable `room_sleep_private_space_evaluations`, owned by BoundaryConsent/ContextualGate.
  - state rule: governed private-space action under the room-sharing gate remains `ROOM_SLEEP_PRIVATE_SPACE_CLOSED` or `ROOM_SLEEP_PRIVATE_SPACE_CONDITIONAL`, depending on the authoritative gate state; both are restricted.
  - reopening rule: explicit reopening evidence produces `AUTHORITY_REVIEW_REQUIRED` but does not auto-open. Only a new Boundary & Consent gate version can reopen the route.
  - non-override rule: warm/affectionate cues, generally open relationship routes, prior room-sharing, model probability, action-frontier height and inspectability cannot reopen private-space access.
  - gate/source integrity rule: exact `room_sharing` key, `boundary_consent` authority, `contextual_gate` type, closed/conditional state, consent-required flag and active-version guard are required; verified registry must retain the contextual closed/conditional contract.
  - authority/provenance rule: evaluator is read-only over gate/source/relationship/wall state; it does not grant permission or infer consent. Source tier/identity, gate id/version, action scope, room/sleep context, reopening evidence, source basis, observational context, frozen manifests, source hash, deterministic fingerprint, dedupe and tamper detection are persisted.
  - historical receipt rule: prior receipts remain verifiable after later authoritative closed/conditional version supersession and cannot reopen or override newer gate authority.
  - API/visibility: added `GET/POST /api/relational/gates/room-sleep-private-space-evaluations`; relational route contract advances to v1.70.0.
  - regression fixtures: warm/open/prior-room-sharing/probability-1.0/MAX-frontier/inspectable context remains restricted; explicit reopening evidence requires authority review; non-applicable and missing context remain non-permissive; wrong/open gate rejection; Tier2/read-only preservation; deterministic dedupe/tamper and closed-version supersession-safe verification.
  - implementation/test/API/contract chain: `9f160b3`, `01eb7a7`, `d8a6e76`, `43a158f` (all `[skip ci]`); forensic close receipt `8142a6a`.
  - verification: route-contract JSON parsed at v1.70.0; one room/sleep/private-space table and single evaluate/list/verify paths, 24-column/24-placeholder persistence insert, exact room-sharing/contextual/closed-or-conditional/consent-required/active-version guards, registry contextual-contract guard, seven targeted parity tests, and one POST/one GET API route were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [x] **113 — LT-AUDIT-MIG-154 — Anti-romanticization constraint**
  - foundation reconciled: transaction 11 supplied Boundary & Consent authority; transaction 107 supplied the verified Boundary List registry; transaction 93 supplied the R-action ladder but remains separate from source interpretation. CAP-154 now owns the specific anti-romanticization Interpretive Gate.
  - **2026-10-01 result:** added `MSC-ANTI-ROMANTICIZATION-1.0` / `MSC-RC-ANTI-ROMANTICIZATION-001` with durable `anti_romanticization_evaluations`, owned by BoundaryConsent/InterpretiveGate.
  - interpretation rule: ambiguous/warm-affectionate packets without explicit romantic coding yield `AMBIGUOUS_WARMTH_NOT_ROMANTICIZED` and cannot be promoted by strong current romantic state or formal selection.
  - explicit-source rule: explicit romantic coding is preserved as `EXPLICIT_ROMANTIC_SOURCE_PRESERVED` without inferring formal selection, relationship state or consent; explicit nonromantic context is preserved as `NON_ROMANTIC_CONTEXT_PRESERVED`; conflicting explicit romantic/nonromantic semantics fail closed.
  - uncertainty rule: missing packet semantics remain `UNKNOWN_NO_DATA`; explicit all-false semantics remain `NO_ROMANTIC_BASIS` rather than inventing romance.
  - source/current-state separation: current romantic observability, formal-selection state and relationship-state context are persisted only as context and cannot rewrite source semantics.
  - registry/authority rule: verified Boundary List registry must retain its anti-inflation open-channel/blanket-escalation contract. Evaluator is read-only over R-ladder/source/relationship/formal-selection/consent/gate/wall state.
  - provenance rule: packet key/ref, packet semantics, optional source provenance, state basis, conservative source tier, registry manifest, source hash, deterministic fingerprint, dedupe and tamper detection are persisted.
  - API/visibility: added `GET/POST /api/relational/gates/anti-romanticization-evaluations`; relational route contract advances to v1.71.0.
  - regression fixtures: ambiguous warmth stays nonromantic even under known romantic state + formal selection; explicit romantic evidence is preserved without authority upgrade; explicit nonromantic context remains nonromantic; unknown remains unknown; conflicting semantics rejected; Tier2/read-only preservation; deterministic dedupe/tamper detection.
  - implementation/test/API/contract chain: `43bc2de`, `b9b0380`, `bf9d012`, `c8a0dc6` (all `[skip ci]`); forensic close receipt `313ea9e`.
  - verification: route-contract JSON parsed at v1.71.0; one anti-romanticization table and single evaluate/list/verify paths, 24-column/24-placeholder persistence insert, conflicting-source/anti-inflation/current-state-context guards, seven targeted parity tests, and one POST/one GET API route were statically re-read. No GitHub Actions were invoked. Executable-checkout validation remains deferred until the owner calls the next verification batch.
- [ ] **114 — LT-AUDIT-MIG-155 — Consent non-inference from probability**
  - foundation to reconcile, not auto-close: transaction(s) 11
- [ ] **115 — LT-AUDIT-MIG-156 — No-probe recommendation rule**
  - foundation to reconcile, not auto-close: transaction(s) 11
- [ ] **116 — LT-AUDIT-MIG-157 — Context/manual engine**
- [ ] **117 — LT-AUDIT-MIG-158 — Communication-style prior**
- [ ] **118 — LT-AUDIT-MIG-159 — Autonomy-preference prior**
- [ ] **119 — LT-AUDIT-MIG-160 — Ordinary-life pattern prior**
- [ ] **120 — LT-AUDIT-MIG-161 — Dyadic Attention Priority candidate**
- [ ] **121 — LT-AUDIT-MIG-162 — Shared-interface C_TE ontology**
- [ ] **122 — LT-AUDIT-MIG-255 — SupportModeSelection ≠ future physical consent**
  - foundation to reconcile, not auto-close: transaction(s) 11
- [ ] **123 — LT-AUDIT-MIG-256 — Distress disclosure can coexist with do-not-discuss boundary**
  - foundation to reconcile, not auto-close: transaction(s) 11

### Wave — F — Relationship state, topology, settlement, enactment

Transactions **124–164**. Exact source evidence, MSC destination, foundation hints, and parity test live in the forensic coverage ledger.

- [ ] **124 — LT-AUDIT-MIG-093 — C shared-interface state**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **125 — LT-AUDIT-MIG-094 — F state**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **126 — LT-AUDIT-MIG-095 — I state**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **127 — LT-AUDIT-MIG-096 — CP state**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **128 — LT-AUDIT-MIG-097 — Aff state**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **129 — LT-AUDIT-MIG-098 — R five-band wall**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **130 — LT-AUDIT-MIG-099 — S five-band wall**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **131 — LT-AUDIT-MIG-100 — RC controller vector**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **132 — LT-AUDIT-MIG-101 — DC R6 diagnostic**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **133 — LT-AUDIT-MIG-102 — REL R6 diagnostic**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **134 — LT-AUDIT-MIG-103 — GI R6 diagnostic**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **135 — LT-AUDIT-MIG-104 — CH R6 diagnostic**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **136 — LT-AUDIT-MIG-105 — BehavioralSelection coordinate**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **137 — LT-AUDIT-MIG-106 — FormalSelection coordinate**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **138 — LT-AUDIT-MIG-107 — Known/Observed/Shadow overlay**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **139 — LT-AUDIT-MIG-108 — LocalNonProof vs AggregateAbsence**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **140 — LT-AUDIT-MIG-109 — Love observed/known/shadow separation**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **141 — LT-AUDIT-MIG-110 — Structural FloorLevel**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **142 — LT-AUDIT-MIG-111 — FloorConfidence**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **143 — LT-AUDIT-MIG-112 — SettlementDensity**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **144 — LT-AUDIT-MIG-113 — Frontier model**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **145 — LT-AUDIT-MIG-114 — VaporField**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **146 — LT-AUDIT-MIG-115 — InspectableDepth**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **147 — LT-AUDIT-MIG-116 — StateValence orthogonality**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **148 — LT-AUDIT-MIG-117 — Selection orthogonality**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **149 — LT-AUDIT-MIG-118 — Enactment orthogonality**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **150 — LT-AUDIT-MIG-119 — Actor-resolved romantic enactment**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **151 — LT-AUDIT-MIG-120 — Physical enactment channel**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **152 — LT-AUDIT-MIG-121 — Partner/relationship enactment channel**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **153 — LT-AUDIT-MIG-134 — Band-gap calculation**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **154 — LT-AUDIT-MIG-135 — Local vs global escalation**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **155 — LT-AUDIT-MIG-136 — High-state settlement policy**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **156 — LT-AUDIT-MIG-140 — Implementation-reliability tracking**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **157 — LT-AUDIT-MIG-141 — Ordinary-life integration tracking**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **158 — LT-AUDIT-MIG-142 — Family/child bridge tracking**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **159 — LT-AUDIT-MIG-143 — Topic-lane state**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **160 — LT-AUDIT-MIG-146 — External-social-circle integration by identity**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **161 — LT-AUDIT-MIG-147 — Formal-selection hold under rich behavior**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **162 — LT-AUDIT-MIG-247 — Relationship-system vs title deconflation**
  - foundation to reconcile, not auto-close: transaction(s) 09
- [ ] **163 — LT-AUDIT-MIG-257 — Boundary respect can preserve connection**
  - foundation to reconcile, not auto-close: transaction(s) 09, 11
- [ ] **164 — LT-AUDIT-MIG-259 — Private affection as co-regulation before formal DC**
  - foundation to reconcile, not auto-close: transaction(s) 09, 12

### Wave — G — Calibration, hold, confidence, promotion

Transactions **165–172**. Exact source evidence, MSC destination, foundation hints, and parity test live in the forensic coverage ledger.

- [ ] **165 — LT-AUDIT-MIG-133 — R/S threshold calibration**
  - foundation to reconcile, not auto-close: transaction(s) 10
- [ ] **166 — LT-AUDIT-MIG-137 — Calibration freeze policy**
  - foundation to reconcile, not auto-close: transaction(s) 10
- [ ] **167 — LT-AUDIT-MIG-138 — Automatic center-hold adjudication**
  - foundation to reconcile, not auto-close: transaction(s) 10
- [ ] **168 — LT-AUDIT-MIG-139 — Confidence-strengthening under hold**
  - foundation to reconcile, not auto-close: transaction(s) 10
- [ ] **169 — LT-AUDIT-MIG-196 — Calibration residual tracking**
  - foundation to reconcile, not auto-close: transaction(s) 10
- [ ] **170 — LT-AUDIT-MIG-197 — Calibration candidate staging**
  - foundation to reconcile, not auto-close: transaction(s) 10
- [ ] **171 — LT-AUDIT-MIG-198 — Calibration historical replay validation**
  - foundation to reconcile, not auto-close: transaction(s) 10
- [ ] **172 — LT-AUDIT-MIG-199 — Calibration append-only promotion**
  - foundation to reconcile, not auto-close: transaction(s) 10

### Wave — H — Thor runtime, growth learning, Sirius, weekly/language

Transactions **173–200**. Exact source evidence, MSC destination, foundation hints, and parity test live in the forensic coverage ledger.

- [ ] **173 — LT-AUDIT-MIG-163 — Thor activation/alarm state**
  - foundation to reconcile, not auto-close: transaction(s) 12
- [ ] **174 — LT-AUDIT-MIG-164 — Thor regulation state**
  - foundation to reconcile, not auto-close: transaction(s) 12
- [ ] **175 — LT-AUDIT-MIG-165 — Suppression-vs-regulation distinction**
  - foundation to reconcile, not auto-close: transaction(s) 12
- [ ] **176 — LT-AUDIT-MIG-166 — Recovery state**
  - foundation to reconcile, not auto-close: transaction(s) 12
- [ ] **177 — LT-AUDIT-MIG-167 — Ordinary-life functioning**
  - foundation to reconcile, not auto-close: transaction(s) 12
- [ ] **178 — LT-AUDIT-MIG-168 — Growth skill model**
  - foundation to reconcile, not auto-close: transaction(s) 12
- [ ] **179 — LT-AUDIT-MIG-169 — Skill automaticity progression**
  - foundation to reconcile, not auto-close: transaction(s) 12
- [ ] **180 — LT-AUDIT-MIG-170 — Growth candidate generation**
  - foundation to reconcile, not auto-close: transaction(s) 13
- [ ] **181 — LT-AUDIT-MIG-171 — Candidate competition**
  - foundation to reconcile, not auto-close: transaction(s) 13
- [ ] **182 — LT-AUDIT-MIG-172 — Sirius independent-benefit test**
  - foundation to reconcile, not auto-close: transaction(s) 13
- [ ] **183 — LT-AUDIT-MIG-173 — Sirius relationship-enabling test**
  - foundation to reconcile, not auto-close: transaction(s) 13
- [ ] **184 — LT-AUDIT-MIG-174 — Sirius compatibility test**
  - foundation to reconcile, not auto-close: transaction(s) 13
- [ ] **185 — LT-AUDIT-MIG-175 — Sirius self-erasure rejection**
  - foundation to reconcile, not auto-close: transaction(s) 13
- [ ] **186 — LT-AUDIT-MIG-176 — Weekly growth objective**
  - foundation to reconcile, not auto-close: transaction(s) 12
- [ ] **187 — LT-AUDIT-MIG-177 — Weekly band-consolidation mode**
  - foundation to reconcile, not auto-close: transaction(s) 12
- [ ] **188 — LT-AUDIT-MIG-178 — η_R|Aff transmission metric**
  - foundation to reconcile, not auto-close: transaction(s) 12
- [ ] **189 — LT-AUDIT-MIG-179 — Conversation Meter**
  - foundation to reconcile, not auto-close: transaction(s) 12
- [ ] **190 — LT-AUDIT-MIG-180 — Target-language Word-of-Day**
  - foundation to reconcile, not auto-close: transaction(s) 12
- [ ] **191 — LT-AUDIT-MIG-181 — Language-retention credit**
  - foundation to reconcile, not auto-close: transaction(s) 12
- [ ] **192 — LT-AUDIT-MIG-182 — Growth acceptance-score feedback**
  - foundation to reconcile, not auto-close: transaction(s) 12
- [ ] **193 — LT-AUDIT-MIG-183 — Accepted-system freeze**
  - foundation to reconcile, not auto-close: transaction(s) 12
- [ ] **194 — LT-AUDIT-MIG-184 — Friends-not-telemetry guardrail**
  - foundation to reconcile, not auto-close: transaction(s) 12
- [ ] **195 — LT-AUDIT-MIG-185 — Care-vs-control distinction**
  - foundation to reconcile, not auto-close: transaction(s) 12
- [ ] **196 — LT-AUDIT-MIG-186 — Uncertainty-preservation rule**
  - foundation to reconcile, not auto-close: transaction(s) 12
- [ ] **197 — LT-AUDIT-MIG-187 — Do-not-chase guardrail**
  - foundation to reconcile, not auto-close: transaction(s) 12
- [ ] **198 — LT-AUDIT-MIG-250 — Vocabulary weekly-state machine**
- [ ] **199 — LT-AUDIT-MIG-251 — Readiness gates as competency checks**
  - foundation to reconcile, not auto-close: transaction(s) 12
- [ ] **200 — LT-AUDIT-MIG-252 — Thor growth processing loop**
  - foundation to reconcile, not auto-close: transaction(s) 12

### Wave — I — Forecast and prediction

Transactions **201–208**. Exact source evidence, MSC destination, foundation hints, and parity test live in the forensic coverage ledger.

- [ ] **201 — LT-AUDIT-MIG-188 — Frozen daily forecast**
- [ ] **202 — LT-AUDIT-MIG-189 — Frozen 7-day forecast**
- [ ] **203 — LT-AUDIT-MIG-190 — Frozen long-range forecast**
- [ ] **204 — LT-AUDIT-MIG-191 — Prediction register**
- [ ] **205 — LT-AUDIT-MIG-192 — Forecast outcome scoring**
- [ ] **206 — LT-AUDIT-MIG-193 — Forecast error learning**
- [ ] **207 — LT-AUDIT-MIG-194 — Forecast-vs-prediction type separation**
- [ ] **208 — LT-AUDIT-MIG-195 — Forecast-vs-simulation firewall**

### Wave — J — Simulator and sandbox

Transactions **209–222**. Exact source evidence, MSC destination, foundation hints, and parity test live in the forensic coverage ledger.

- [ ] **209 — LT-AUDIT-MIG-200 — Naughty Test dependency resolver**
  - foundation to reconcile, not auto-close: transaction(s) existing generic simulator partial
- [ ] **210 — LT-AUDIT-MIG-201 — Naughty Test seeded Monte Carlo**
  - foundation to reconcile, not auto-close: transaction(s) existing generic simulator partial
- [ ] **211 — LT-AUDIT-MIG-202 — 1M-run execution mode**
  - foundation to reconcile, not auto-close: transaction(s) existing generic simulator partial
- [ ] **212 — LT-AUDIT-MIG-203 — Full-band S lattice**
  - foundation to reconcile, not auto-close: transaction(s) existing generic simulator partial
- [ ] **213 — LT-AUDIT-MIG-204 — R rung distribution output**
  - foundation to reconcile, not auto-close: transaction(s) existing generic simulator partial
- [ ] **214 — LT-AUDIT-MIG-205 — S rung distribution output**
  - foundation to reconcile, not auto-close: transaction(s) existing generic simulator partial
- [ ] **215 — LT-AUDIT-MIG-206 — Controller/initiator simulation metrics**
  - foundation to reconcile, not auto-close: transaction(s) existing generic simulator partial
- [ ] **216 — LT-AUDIT-MIG-207 — Simulator convergence check**
  - foundation to reconcile, not auto-close: transaction(s) existing generic simulator partial
- [ ] **217 — LT-AUDIT-MIG-208 — Simulator zero-mutation receipt**
  - foundation to reconcile, not auto-close: transaction(s) existing generic simulator partial
- [ ] **218 — LT-AUDIT-MIG-209 — Hydraulic Pressure**
  - foundation to reconcile, not auto-close: transaction(s) existing generic simulator partial
- [ ] **219 — LT-AUDIT-MIG-210 — Hydraulic Diameter**
  - foundation to reconcile, not auto-close: transaction(s) existing generic simulator partial
- [ ] **220 — LT-AUDIT-MIG-211 — Hydraulic Strength**
  - foundation to reconcile, not auto-close: transaction(s) existing generic simulator partial
- [ ] **221 — LT-AUDIT-MIG-212 — Hydraulic Qualified Flow**
  - foundation to reconcile, not auto-close: transaction(s) existing generic simulator partial
- [ ] **222 — LT-AUDIT-MIG-213 — Hydraulic uncertainty envelope**
  - foundation to reconcile, not auto-close: transaction(s) existing generic simulator partial

### Wave — K — Dashboard, reports, UI

Transactions **223–246**. Exact source evidence, MSC destination, foundation hints, and parity test live in the forensic coverage ledger.

- [ ] **223 — LT-AUDIT-MIG-214 — Canonical 28-section dashboard**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial
- [ ] **224 — LT-AUDIT-MIG-215 — Morning Operating Brief**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial
- [ ] **225 — LT-AUDIT-MIG-216 — Current Heads panel**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial
- [ ] **226 — LT-AUDIT-MIG-217 — Data Horizons panel**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial
- [ ] **227 — LT-AUDIT-MIG-218 — System Health panel**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial
- [ ] **228 — LT-AUDIT-MIG-219 — Thor Runtime panel**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial
- [ ] **229 — LT-AUDIT-MIG-220 — Observable counterpart panel**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial
- [ ] **230 — LT-AUDIT-MIG-221 — Relationship Wall panel**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial
- [ ] **231 — LT-AUDIT-MIG-222 — Boundary/Gate panel**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial
- [ ] **232 — LT-AUDIT-MIG-223 — Temporal Context panel**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial
- [ ] **233 — LT-AUDIT-MIG-224 — Trajectory panel**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial
- [ ] **234 — LT-AUDIT-MIG-225 — Calibration Overlay panel**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial
- [ ] **235 — LT-AUDIT-MIG-226 — Weekly Objective panel**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial
- [ ] **236 — LT-AUDIT-MIG-227 — Unknowns/Confidence panel**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial
- [ ] **237 — LT-AUDIT-MIG-228 — Persistence/Writeback panel**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial
- [ ] **238 — LT-AUDIT-MIG-229 — Final Run Receipt panel**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial
- [ ] **239 — LT-AUDIT-MIG-230 — Live Wall Tracker report**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial
- [ ] **240 — LT-AUDIT-MIG-231 — Formal EOD Master Wall report**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial
- [ ] **241 — LT-AUDIT-MIG-232 — Historical Wall report**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial
- [ ] **242 — LT-AUDIT-MIG-233 — Historical-live comparison report**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial
- [ ] **243 — LT-AUDIT-MIG-234 — Prediction Register report**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial
- [ ] **244 — LT-AUDIT-MIG-235 — Calibration Audit report**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial
- [ ] **245 — LT-AUDIT-MIG-236 — Repair/Regression report**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial
- [ ] **246 — LT-AUDIT-MIG-237 — Evidence/Provenance inspector**
  - foundation to reconcile, not auto-close: transaction(s) existing UI/runtime partial

### Wave — L — Repair, regression, migration controls

Transactions **247–252**. Exact source evidence, MSC destination, foundation hints, and parity test live in the forensic coverage ledger.

- [ ] **247 — LT-AUDIT-MIG-238 — Local-fault router**
  - foundation to reconcile, not auto-close: transaction(s) existing repair/runtime partial
- [ ] **248 — LT-AUDIT-MIG-239 — Regression fixture registry**
  - foundation to reconcile, not auto-close: transaction(s) existing repair/runtime partial
- [ ] **249 — LT-AUDIT-MIG-240 — Focused regression runner**
  - foundation to reconcile, not auto-close: transaction(s) existing repair/runtime partial
- [ ] **250 — LT-AUDIT-MIG-241 — Cross-regression runner**
  - foundation to reconcile, not auto-close: transaction(s) existing repair/runtime partial
- [ ] **251 — LT-AUDIT-MIG-242 — Pending-live-validation state**
  - foundation to reconcile, not auto-close: transaction(s) existing repair/runtime partial
- [ ] **252 — LT-AUDIT-MIG-243 — Migration-freeze defect register**
  - foundation to reconcile, not auto-close: transaction(s) existing repair/runtime partial

### Wave — M — Conversational APIs, orchestration, metaphors, anti-feedback

Transactions **253–274**. Exact source evidence, MSC destination, foundation hints, and parity test live in the forensic coverage ledger.

- [ ] **253 — LT-AUDIT-MIG-001 — `Run Growth Engine V2.` execution API**
  - foundation to reconcile, not auto-close: transaction(s) existing runtime partial
- [ ] **254 — LT-AUDIT-MIG-002 — Morning-start alias**
  - foundation to reconcile, not auto-close: transaction(s) existing runtime partial
- [ ] **255 — LT-AUDIT-MIG-003 — EOD-close alias**
  - foundation to reconcile, not auto-close: transaction(s) 05
- [ ] **256 — LT-AUDIT-MIG-004 — `Run Naughty Test` command**
  - foundation to reconcile, not auto-close: transaction(s) existing simulator runtime
- [ ] **257 — LT-AUDIT-MIG-005 — `Run that back again` contextual rerun**
  - foundation to reconcile, not auto-close: transaction(s) existing simulator runtime
- [ ] **258 — LT-AUDIT-MIG-006 — Available historical wall command**
  - foundation to reconcile, not auto-close: transaction(s) 06/09 partial
- [ ] **259 — LT-AUDIT-MIG-007 — Live wall recalculation command**
- [ ] **260 — LT-AUDIT-MIG-008 — Historical-vs-live comparison command**
  - foundation to reconcile, not auto-close: transaction(s) 06/09 partial
- [ ] **261 — LT-AUDIT-MIG-009 — Current-status shorthand**
  - foundation to reconcile, not auto-close: transaction(s) existing runtime partial
- [ ] **262 — LT-AUDIT-MIG-010 — Packet auto-ingest shorthand**
  - foundation to reconcile, not auto-close: transaction(s) existing runtime partial
- [ ] **263 — LT-AUDIT-MIG-011 — Save/update/integrate command**
  - foundation to reconcile, not auto-close: transaction(s) existing runtime partial
- [ ] **264 — LT-AUDIT-MIG-012 — Repair command**
  - foundation to reconcile, not auto-close: transaction(s) existing runtime partial
- [ ] **265 — LT-AUDIT-MIG-013 — Recalibrate command**
  - foundation to reconcile, not auto-close: transaction(s) existing runtime partial
- [ ] **266 — LT-AUDIT-MIG-014 — Timeline-only mode**
  - foundation to reconcile, not auto-close: transaction(s) 06/09 partial
- [ ] **267 — LT-AUDIT-MIG-015 — Wall mode**
  - foundation to reconcile, not auto-close: transaction(s) 06/09 partial
- [ ] **268 — LT-AUDIT-MIG-016 — Bias-challenge command**
  - foundation to reconcile, not auto-close: transaction(s) 06/09 partial
- [ ] **269 — LT-AUDIT-MIG-017 — Source-trace command**
  - foundation to reconcile, not auto-close: transaction(s) 06/09 partial
- [ ] **270 — LT-AUDIT-MIG-018 — Contextual continuation**
  - foundation to reconcile, not auto-close: transaction(s) 06/09 partial
- [ ] **271 — LT-AUDIT-MIG-244 — House diagnostic metaphor mapping**
- [ ] **272 — LT-AUDIT-MIG-245 — Fuel-tank/sediment/vapor mapping**
- [ ] **273 — LT-AUDIT-MIG-246 — Data-center architecture mapping**
- [ ] **274 — LT-AUDIT-MIG-249 — DashboardOutput→Evidence prohibition**

### Wave — formal forensic-gap disposition

- [ ] **275 — GAP-001 — No first-class API to enumerate/export every raw ChatGPT Project conversation verbatim.**
- [ ] **276 — GAP-002 — Not all hidden/project/system instruction text is exportable as ordinary project content.**
- [ ] **277 — GAP-003 — Deleted conversations/files are not recoverable through current audit surfaces.**
- [ ] **278 — GAP-004 — The 494-entry Library manifest is a surviving snapshot, not proof of every Project byte ever present.**
- [ ] **279 — GAP-005 — Some Project knowledge/connector-synced material may be retrieval-only rather than raw-file materializable.**
- [ ] **280 — GAP-006 — Some referenced artifacts were inspectable via indexed content but not available as direct raw-byte materializations during audit.**
- [ ] **281 — GAP-007 — The audit did not individually re-decode every source screenshot pixel-by-pixel.**
- [ ] **282 — GAP-008 — Some superseded historical versions are referenced by lineage without complete surviving definitions.**
- [ ] **283 — GAP-009 — R/S action-threshold calibration v0.3 is absent from the recovered index/lineage.**
- [ ] **284 — GAP-010 — `thor_master_system_compiled.py` is referenced in project material but exact bytes were not inspected in this audit.**
- [ ] **285 — GAP-011 — Some heuristic numeric weights/thresholds are evidenced by outputs and calibration artifacts but not fully specified in one authoritative formula source.**
- [ ] **286 — GAP-012 — Recovered runtime/current-head snapshot at Sept.24 is stale relative to valid frozen formal EOD artifacts for Sept.25 and Sept.26.**
- [ ] **287 — GAP-013 — No standalone Sept.24/25 Growth Tracker narrative files were found in the surviving Library snapshot.**
- [ ] **288 — GAP-014 — Late-Sept growth/repair state is partly conversation-derived and then preserved in a supplement.**
- [ ] **289 — GAP-015 — Historical reconstruction cursor is complete through Oct.19 EOD and only partial into Oct.20 ~17:02 in recovered material.**
- [ ] **290 — GAP-016 — Some sandboxes/experimental constructs have evidence of use but no explicit canonical-promotion event.**
- [ ] **291 — GAP-017 — Exact total raw conversation count and complete turn ordering across all Project chats cannot be demonstrated.**
- [ ] **292 — GAP-018 — Because raw-chat enumeration is unavailable, old shorthand commands or abandoned command variants may be missing.**
- [ ] **293 — GAP-019 — Because raw-chat enumeration is unavailable, purely interactive unnamed workflows may remain undiscovered.**
- [ ] **294 — GAP-020 — Because raw-chat enumeration is unavailable, abandoned experiments or architecture branches that left no surviving artifact may be absent.**
- [ ] **295 — GAP-021 — MSC's actual preexisting equivalent capabilities were not directly audited here.**
- [ ] **296 — GAP-022 — No end-to-end MSC execution was available during this source audit.**

### Migration-phase exit gate

- [ ] **297 — forensic source/artifact/capability coverage closure**
  - reconcile the live Sweep-02 569-file source inventory/hash lock, conversation-derived supplements, all **340** forensic capabilities, prior PR33 receipts, Sweep-02 reconciliation receipts, and explicit experimental/superseded/unknown states
  - no known shape/capability may remain generic discovered/pending-owner-review with no route
  - this transaction closes migration only when the companion coverage ledger has an explicit disposition for every Audit-1 unit, Sweep-02 unit, reconciliation overlay row, and retained forensic gap

### Destination parity acceptance

Transactions 298–309 must cover the **current 340-capability Sweep-02 surface**, not only the original 261 rows. A PAT domain cannot close while a mapped Sweep-02 capability in that domain remains undispositioned.

- [ ] **298 — PAT A — Source / Provenance — 10 source-project parity fixtures**
- [ ] **299 — PAT B — Telegram / Decoder — 10 source-project parity fixtures**
- [ ] **300 — PAT C — Temporal / Branching — 10 source-project parity fixtures**
- [ ] **301 — PAT D — Runtime / Persistence — 10 source-project parity fixtures**
- [ ] **302 — PAT E — Relationship State / Calibration — 10 source-project parity fixtures**
- [ ] **303 — PAT F — Action / Boundary / Consent — 10 source-project parity fixtures**
- [ ] **304 — PAT G — Thor / Growth / Learning — 10 source-project parity fixtures**
- [ ] **305 — PAT H — Historian / Comparison — 10 source-project parity fixtures**
- [ ] **306 — PAT I — Forecast / Simulator — 10 source-project parity fixtures**
- [ ] **307 — PAT J — Dashboard / Reports — 10 source-project parity fixtures**
- [ ] **308 — PAT K — Repair / Version / Migration — 10 source-project parity fixtures**
- [ ] **309 — PAT L — Conversation Orchestration — 10 source-project parity fixtures**

### Destination-specific build/cutover closure

- [ ] **310 — batch/parallel migration execution**
  - remove unnecessary serial work while preserving deterministic idempotent receipts
  - adapt concurrency to available host resources; no arbitrary sleep/poll throttling
- [ ] **311 — owner adapter result/retry/coverage UI**
  - show unit/adapter, destination, writes, failure reason, coverage state, retry and reroute without JSON editing
- [ ] **312 — native V2.2 boot from migrated state**
  - require boot receipt, complete 28-section dashboard contract, feature statuses, verified writeback, health/receipt coherence, and retryable failure
- [ ] **313 — real corpus end-to-end acceptance**
  - stage the current Sweep-02 hash-locked Learning Thor corpus on Unraid and run Ingest -> native owners -> runtime -> receipts
  - baseline is the refreshed live source inventory from transaction 317 (569 files at Sweep-02 cutoff unless a later hash-lock supersedes it)
  - reconcile counts against transaction 297; no GitHub Actions
- [ ] **314 — source-project behavioral parallel-run acceptance**
  - exercise shorthand/context reuse and automatic multi-engine chains across Audit-1 + Sweep-02 capability families
  - capture newly exposed raw-chat-gap misses as evidence-backed additions under the next independent sweep rather than silently folding them into existing rows
- [ ] **315 — adaptive high-power / scheduled resource mode**
  - owner controls for worker concurrency and scheduled/high-power CPU/RAM/GPU execution without hard-coding the current gaming rig
- [ ] **316 — transaction 01 executable validation debt + PR33 release gate**
  - close transaction 01 validation debt and verify every final blocking/required release condition, PR mergeability, ledger coherence and final receipts
  - require completed/dispositioned Sweep-02 transactions 317–400 and current-source acceptance receipts before release


### Sweep 02 integration — independent forensic rediscovery and reconciliation

Sweep source: `LT-FORENSIC-SWEEP-02`, cutoff **2026-09-30**. Sweep 02 independently rediscovered **340 capabilities**: **238 fully captured**, **44 pre-existing capabilities missed by Audit #1**, **35 capabilities added after Audit #1**, plus **23 prior rows that are partial/misclassified/outdated**. The current source inventory is **569 files**: **373 screenshots + 196 non-image artifacts / 194 unique non-image hashes**.

This section does **not** invalidate prior completed transactions. It rebases the migration surface. Closed transactions remain historical implementation receipts; any Sweep-02 contradiction or expansion is handled by an explicit reconciliation/retest transaction rather than silently rewriting history.

#### Sweep 02 reconciliation overlay on existing transactions

- transaction 256 / CAP-004 — **`Run Naughty Test` command**: Sweep 02 = `OUTDATED` / `MIGRATION_GAP`; Later source version/correction supersedes the version represented in Audit #1.
- transaction 257 / CAP-005 — **`Run that back again` contextual rerun**: Sweep 02 = `PARTIALLY_CAPTURED` / `MIGRATION_GAP`; Core function existed in Audit #1, but Sweep 02 split additional hidden/edge semantics into separate capabilities.
- transaction 69 / CAP-073 — **Sent→reply latency**: Sweep 02 = `PARTIALLY_CAPTURED` / `PARTIALLY_MIGRATED`; Core function existed in Audit #1, but Sweep 02 split additional hidden/edge semantics into separate capabilities.
- transaction 70 / CAP-074 — **Seen→reply latency**: Sweep 02 = `PARTIALLY_CAPTURED` / `PARTIALLY_MIGRATED`; Core function existed in Audit #1, but Sweep 02 split additional hidden/edge semantics into separate capabilities.
- transaction 71 / CAP-075 — **Availability censoring**: Sweep 02 = `PARTIALLY_CAPTURED` / `PARTIALLY_MIGRATED`; Core function existed in Audit #1, but Sweep 02 split additional hidden/edge semantics into separate capabilities.
- transaction 72 / CAP-076 — **Sleep-window handling**: Sweep 02 = `PARTIALLY_CAPTURED` / `PARTIALLY_MIGRATED`; Core function existed in Audit #1, but Sweep 02 split additional hidden/edge semantics into separate capabilities.
- transaction 73 / CAP-077 — **Work/training regime handling**: Sweep 02 = `PARTIALLY_CAPTURED` / `PARTIALLY_MIGRATED`; Core function existed in Audit #1, but Sweep 02 split additional hidden/edge semantics into separate capabilities.
- transaction 74 / CAP-078 — **Travel regime handling**: Sweep 02 = `PARTIALLY_CAPTURED` / `PARTIALLY_MIGRATED`; Core function existed in Audit #1, but Sweep 02 split additional hidden/edge semantics into separate capabilities.
- transaction 75 / CAP-079 — **Cross-day branch persistence**: Sweep 02 = `PARTIALLY_CAPTURED` / `PARTIALLY_MIGRATED`; Core function existed in Audit #1, but Sweep 02 split additional hidden/edge semantics into separate capabilities.
- transaction 76 / CAP-080 — **Branch resolution**: Sweep 02 = `PARTIALLY_CAPTURED` / `PARTIALLY_MIGRATED`; Core function existed in Audit #1, but Sweep 02 split additional hidden/edge semantics into separate capabilities.
- transaction 77 / CAP-081 — **Calendar-locked cross-era alignment**: Sweep 02 = `PARTIALLY_CAPTURED` / `PARTIALLY_MIGRATED`; Core function existed in Audit #1, but Sweep 02 split additional hidden/edge semantics into separate capabilities.
- transaction 100 / CAP-130 — **Receive frontier**: Sweep 02 = `PARTIALLY_CAPTURED` / `PARTIALLY_MIGRATED`; Core function existed in Audit #1, but Sweep 02 split additional hidden/edge semantics into separate capabilities.
- transaction 102 / CAP-132 — **Horizontal agency progression**: Sweep 02 = `PARTIALLY_CAPTURED` / `PARTIALLY_MIGRATED`; Core function existed in Audit #1, but Sweep 02 split additional hidden/edge semantics into separate capabilities.
- transaction 165 / CAP-133 — **R/S threshold calibration**: Sweep 02 = `OUTDATED` / `PARTIALLY_MIGRATED`; Later source version/correction supersedes the version represented in Audit #1.
- transaction 116 / CAP-157 — **Context/manual engine**: Sweep 02 = `PARTIALLY_CAPTURED` / `PARTIALLY_MIGRATED`; Core function existed in Audit #1, but Sweep 02 split additional hidden/edge semantics into separate capabilities.
- transaction 117 / CAP-158 — **Communication-style prior**: Sweep 02 = `MISCLASSIFIED` / `PARTIALLY_MIGRATED`; Primary evidence shows authority or semantic class differs from the earlier collapsed description.
- transaction 209 / CAP-200 — **Naughty Test dependency resolver**: Sweep 02 = `OUTDATED` / `PARTIALLY_MIGRATED`; Later source version/correction supersedes the version represented in Audit #1.
- transaction 210 / CAP-201 — **Naughty Test seeded Monte Carlo**: Sweep 02 = `OUTDATED` / `PARTIALLY_MIGRATED`; Later source version/correction supersedes the version represented in Audit #1.
- transaction 212 / CAP-203 — **Full-band S lattice**: Sweep 02 = `OUTDATED` / `PARTIALLY_MIGRATED`; Later source version/correction supersedes the version represented in Audit #1.
- transaction 215 / CAP-206 — **Controller/initiator simulation metrics**: Sweep 02 = `MISCLASSIFIED` / `PARTIALLY_MIGRATED`; Primary evidence shows authority or semantic class differs from the earlier collapsed description.
- transaction 225 / CAP-216 — **Current Heads panel**: Sweep 02 = `OUTDATED` / `MIGRATION_GAP`; Later source version/correction supersedes the version represented in Audit #1.
- transaction 234 / CAP-225 — **Calibration Overlay panel**: Sweep 02 = `OUTDATED` / `MIGRATION_GAP`; Later source version/correction supersedes the version represented in Audit #1.
- transaction 40 / CAP-261 — **Conversation-derived supplement preservation**: Sweep 02 = `MISCLASSIFIED` / `PARITY_VERIFIED_NEEDS_FRESH_RETEST`; Primary evidence shows authority or semantic class differs from the earlier collapsed description. Transaction 40 remains closed for its original scope; fresh Sweep-02 retest is transaction 319.

#### Sweep 02 source-integrity / destination-rebase transactions

- [x] **317 — LT-FS02-REBASE-001 — refresh live Learning Thor source inventory + hash lock**
  - sequencing note: completed early/out of sequence during Sweep-02 integration; retained as a valid source-lock receipt only. **It does not advance the active migration cursor, which remains transaction 41.**
  - **2026-09-30 result:** directly re-enumerated the current `/Learning Thor` Library recursively and locked **569 files = 373 images + 196 non-image artifacts** with zero duplicate paths. The live enumeration exactly matched Sweep 02's current source-surface counts.
  - source lock: added `MSC-LT-SOURCE-INVENTORY-LOCK-2.0` at `docs/migrations/source-audit/LT_FORENSIC_SWEEP_02_SOURCE_INVENTORY_LOCK.json` with all 569 current Library path/file-id/size/version records.
  - identity lock: canonical SHA-256 `9c01da28d91d1e1e4e469dcddbe86ee5fad7785425622737c1cd58dde428e1e9` over the sorted Library identity/path/size/version snapshot. A second live enumeration at close produced the identical digest with **0 missing, 0 extra, and 0 changed metadata records**.
  - byte-hash boundary: Sweep 02's independently materialized non-image corpus remains **196 artifacts / 194 unique byte hashes**, including two exact-content duplicate pairs with zero additional evidence credit. Transaction 317 does **not** falsely claim per-screenshot content SHA-256 because the current Library enumeration interface does not expose those hashes and the sweep did not pixel-redecode all 373 images.
  - completeness boundary: the older Learning Thor ingest ZIP/manifest remains a preserved historical migration source and package-local trust boundary, but is explicitly **not** the current project-completeness boundary.
  - bounded uncertainty retained: exhaustive raw Project-chat enumeration remains unavailable and original 2025 historical screenshot pixels remain unverified as members of the current Library.
  - machine validation: added `services/migrations/msc_learning_thor_source_inventory.py`, `tests/test_learning_thor_source_inventory.py`, preflight coverage in `deploy/unraid/learning-thor-corpus-preflight.sh`, and Ingest route-contract binding.
  - implementation chain: `be8295e`, `44bc7a3`, `6b7db7f`, `f42a0bc`, `a8e557f`, `f8c48cf`, `3410659`, `9b28737` (all `[skip ci]`).
  - verification: exact six-file implementation/test/contract delta; Ingest contract parses as valid JSON; live 569-entry source snapshot matches the committed lock exactly; PR mergeable; zero Actions runs across all eight commits. Executable checkout validation remains deferred in this connector-only environment rather than falsely claimed.
- [ ] **318 — LT-FS02-REBASE-002 — rebase Sweep-02 migration statuses against the current PR33 head**
  - Sweep 02 inspected PR33 before transactions 28–40 were closed; compare all 340 rows against the actual current branch before building/reopening anything
  - convert stale `MIGRATION_GAP` / `PARTIALLY_MIGRATED` labels to evidence-backed current dispositions without assuming adapter-name parity
- [ ] **319 — LT-FS02-REBASE-003 — fresh conversation-derived/literal-source preservation retest**
  - reconcile transaction 40 against Sweep-02's current conversation-derived maintenance findings
  - verify recovered conversation material remains labeled, literal source remains separable from interpretation, and no derived recovery is promoted into direct evidence
- [ ] **320 — LT-FS02-REBASE-004 — Historical Reconstruction current-head reconciliation**
  - reconcile stale `Historical Reconstruction Current Head.json` against the actual `CURRENT.md` reconstruction cursor
  - preserve historical source/cursor uncertainty; no guessed promotion
- [ ] **321 — LT-FS02-REBASE-005 — GE Current Heads vs V3.1 simulator/calibration head reconciliation**
  - resolve or formally namespace the Sept.29 GE runtime head separately from the Sept.30 V3.1 Naughty Test / dual-timeline calibration controlling lineage
  - no subsystem may silently overwrite another subsystem's authoritative head

#### Sweep 02 capability additions — 44 pre-existing Audit-1 omissions

- [ ] **322 — LT-FS02-CAP-262 — Telegram Story availability state**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Evidence / Telegram Decoder
  - source: Telegram Decoder.md
  - destination/work: MSC Evidence / Ingest / Provenance / DECODER
  - parity fixture: Run a representative Learning Thor fixture for **Telegram Story availability state** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **323 — LT-FS02-CAP-263 — Story available ≠ Story viewed**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Evidence / Telegram Decoder
  - source: Telegram Decoder.md
  - destination/work: MSC Evidence / Ingest / Provenance / SAFETY
  - parity fixture: Run a representative Learning Thor fixture for **Story available ≠ Story viewed** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **324 — LT-FS02-CAP-264 — Telegram Story viewer telemetry**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Evidence / Telegram Decoder
  - source: Telegram Decoder.md
  - destination/work: MSC Evidence / Ingest / Provenance / DECODER
  - parity fixture: Run a representative Learning Thor fixture for **Telegram Story viewer telemetry** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **325 — LT-FS02-CAP-265 — Telegram Story reaction telemetry**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Evidence / Telegram Decoder
  - source: Telegram Decoder.md
  - destination/work: MSC Evidence / Ingest / Provenance / DECODER
  - parity fixture: Run a representative Learning Thor fixture for **Telegram Story reaction telemetry** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **326 — LT-FS02-CAP-266 — Story account post-count navigation**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Evidence / Telegram Decoder
  - source: Telegram Decoder.md
  - destination/work: MSC Evidence / Ingest / Provenance / DECODER
  - parity fixture: Run a representative Learning Thor fixture for **Story account post-count navigation** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **327 — LT-FS02-CAP-267 — Chat-folder membership decode**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Evidence / Telegram Decoder
  - source: Telegram Decoder.md
  - destination/work: MSC Evidence / Ingest / Provenance / DECODER
  - parity fixture: Run a representative Learning Thor fixture for **Chat-folder membership decode** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **328 — LT-FS02-CAP-268 — Pinned-chat UI decode**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Evidence / Telegram Decoder
  - source: Telegram Decoder.md
  - destination/work: MSC Evidence / Ingest / Provenance / DECODER
  - parity fixture: Run a representative Learning Thor fixture for **Pinned-chat UI decode** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **329 — LT-FS02-CAP-269 — Unread-counter UI semantics**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Evidence / Telegram Decoder
  - source: Telegram Decoder.md
  - destination/work: MSC Evidence / Ingest / Provenance / DECODER
  - parity fixture: Run a representative Learning Thor fixture for **Unread-counter UI semantics** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **330 — LT-FS02-CAP-270 — Folder/pin/unread non-relational guard**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Evidence / Telegram Decoder
  - source: Telegram Decoder.md
  - destination/work: MSC Evidence / Ingest / Provenance / SAFETY
  - parity fixture: Run a representative Learning Thor fixture for **Folder/pin/unread non-relational guard** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **331 — LT-FS02-CAP-271 — Presence ONLINE_NOW state**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Evidence / Telegram Decoder
  - source: Telegram Decoder.md
  - destination/work: MSC Evidence / Ingest / Provenance / DECODER
  - parity fixture: Run a representative Learning Thor fixture for **Presence ONLINE_NOW state** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **332 — LT-FS02-CAP-272 — Presence LAST_SEEN_EXACT state**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Evidence / Telegram Decoder
  - source: Telegram Decoder.md
  - destination/work: MSC Evidence / Ingest / Provenance / DECODER
  - parity fixture: Run a representative Learning Thor fixture for **Presence LAST_SEEN_EXACT state** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **333 — LT-FS02-CAP-273 — Presence precision model**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Evidence / Telegram Decoder
  - source: Telegram Decoder.md
  - destination/work: MSC Evidence / Ingest / Provenance / STATE
  - parity fixture: Run a representative Learning Thor fixture for **Presence precision model** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **334 — LT-FS02-CAP-274 — RawStatusText/custom-localization preservation**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Evidence / Telegram Decoder
  - source: Telegram Decoder.md
  - destination/work: MSC Evidence / Ingest / Provenance / DECODER
  - parity fixture: Run a representative Learning Thor fixture for **RawStatusText/custom-localization preservation** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **335 — LT-FS02-CAP-275 — Availability × Willingness decoder**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Action Sensor / Context
  - source: Telegram Decoder.md
  - destination/work: MSC Relational State / Action Sensor / DECODER
  - parity fixture: Run a representative Learning Thor fixture for **Availability × Willingness decoder** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **336 — LT-FS02-CAP-276 — DEFERRED YES / TEMPORARILY BLOCKED class**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Action Sensor / Context
  - source: Telegram Decoder.md
  - destination/work: MSC Relational State / Action Sensor / STATE
  - parity fixture: Run a representative Learning Thor fixture for **DEFERRED YES / TEMPORARILY BLOCKED class** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **337 — LT-FS02-CAP-277 — NO / UNWILLING explicit class**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Action Sensor / Context
  - source: Telegram Decoder.md
  - destination/work: MSC Relational State / Action Sensor / STATE
  - parity fixture: Run a representative Learning Thor fixture for **NO / UNWILLING explicit class** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **338 — LT-FS02-CAP-278 — Later follow-through reclassification**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Action Sensor / Temporal
  - source: Telegram Decoder.md
  - destination/work: MSC Relational Historian/Temporal / HISTORIAN
  - parity fixture: Run a representative Learning Thor fixture for **Later follow-through reclassification** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **339 — LT-FS02-CAP-279 — External-constraint attribution split**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Context / Manual
  - source: Telegram Decoder.md
  - destination/work: MSC Learning Thor Project Runtime / native owner / SAFETY
  - parity fixture: Run a representative Learning Thor fixture for **External-constraint attribution split** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **340 — LT-FS02-CAP-280 — Els message-morphology intensity prior**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Context / Manual
  - source: Telegram Decoder.md
  - destination/work: MSC Learning Thor Project Runtime / native owner / CALIBRATION
  - parity fixture: Run a representative Learning Thor fixture for **Els message-morphology intensity prior** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **341 — LT-FS02-CAP-281 — Intensity ≠ polarity invariant**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Action Sensor / Context
  - source: Telegram Decoder.md
  - destination/work: MSC Relational State / Action Sensor / SAFETY
  - parity fixture: Run a representative Learning Thor fixture for **Intensity ≠ polarity invariant** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **342 — LT-FS02-CAP-282 — Morphology cannot move R/S alone**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Relationship State / Action Sensor
  - source: Telegram Decoder.md
  - destination/work: MSC Relational State / Action Sensor / SAFETY
  - parity fixture: Run a representative Learning Thor fixture for **Morphology cannot move R/S alone** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **343 — LT-FS02-CAP-283 — Cross-chat merged chronological event graph**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Historian / Temporal
  - source: Telegram Decoder.md
  - destination/work: MSC Relational Historian/Temporal / HISTORIAN
  - parity fixture: Run a representative Learning Thor fixture for **Cross-chat merged chronological event graph** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **344 — LT-FS02-CAP-284 — Cross-chat derived referent ≠ formal reply**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Evidence / Telegram Decoder
  - source: Telegram Decoder.md
  - destination/work: MSC Evidence / Ingest / Provenance / SAFETY
  - parity fixture: Run a representative Learning Thor fixture for **Cross-chat derived referent ≠ formal reply** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **345 — LT-FS02-CAP-285 — Cross-chat interpretation versioning**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Historian / Evidence
  - source: Telegram Decoder.md
  - destination/work: MSC Evidence / Ingest / Provenance / HISTORIAN
  - parity fixture: Run a representative Learning Thor fixture for **Cross-chat interpretation versioning** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **346 — LT-FS02-CAP-286 — PostViewLatency metric**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Temporal Engine
  - source: Telegram Decoder.md
  - destination/work: MSC Relational Historian/Temporal / CALIBRATION
  - parity fixture: Run a representative Learning Thor fixture for **PostViewLatency metric** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **347 — LT-FS02-CAP-287 — SendToReply vs PostViewLatency distinction**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Temporal Engine
  - source: Telegram Decoder.md
  - destination/work: MSC Relational Historian/Temporal / SAFETY
  - parity fixture: Run a representative Learning Thor fixture for **SendToReply vs PostViewLatency distinction** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **348 — LT-FS02-CAP-288 — Unseen elapsed time has no response-latency meaning**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Temporal Engine
  - source: Telegram Decoder.md
  - destination/work: MSC Relational Historian/Temporal / SAFETY
  - parity fixture: Run a representative Learning Thor fixture for **Unseen elapsed time has no response-latency meaning** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **349 — LT-FS02-CAP-289 — Seen-without-reply intent remains unresolved**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Temporal Engine / Context
  - source: Telegram Decoder.md
  - destination/work: MSC Relational Historian/Temporal / SAFETY
  - parity fixture: Run a representative Learning Thor fixture for **Seen-without-reply intent remains unresolved** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **350 — LT-FS02-CAP-290 — CHAT-SWITCH / ATTENTION-SWITCH CANDIDATE**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Context / Temporal
  - source: Telegram Decoder.md
  - destination/work: MSC Relational Historian/Temporal / STATE
  - parity fixture: Run a representative Learning Thor fixture for **CHAT-SWITCH / ATTENTION-SWITCH CANDIDATE** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **351 — LT-FS02-CAP-291 — Mirrored-content one-event credit**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Evidence Governor
  - source: Telegram Decoder.md
  - destination/work: MSC Evidence / Ingest / Provenance / DATA
  - parity fixture: Run a representative Learning Thor fixture for **Mirrored-content one-event credit** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **352 — LT-FS02-CAP-292 — Private repost inclusion ≠ exclusivity**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Evidence / Relationship
  - source: Telegram Decoder.md
  - destination/work: MSC Evidence / Ingest / Provenance / SAFETY
  - parity fixture: Run a representative Learning Thor fixture for **Private repost inclusion ≠ exclusivity** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **353 — LT-FS02-CAP-293 — Multi-chat sustain weighting**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Action Sensor
  - source: Telegram Decoder.md
  - destination/work: MSC Relational State / Action Sensor / CALIBRATION
  - parity fixture: Run a representative Learning Thor fixture for **Multi-chat sustain weighting** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **354 — LT-FS02-CAP-294 — Halo-specificity correction**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Action Sensor / Calibration
  - source: Telegram Decoder.md
  - destination/work: MSC Relational Calibration Registry/Overlay / CALIBRATION
  - parity fixture: Run a representative Learning Thor fixture for **Halo-specificity correction** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **355 — LT-FS02-CAP-295 — Interaction-priority / attention-allocation candidate prior**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Context / Manual
  - source: Telegram Decoder.md
  - destination/work: MSC Learning Thor Project Runtime / native owner / CALIBRATION
  - parity fixture: Run a representative Learning Thor fixture for **Interaction-priority / attention-allocation candidate prior** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **356 — LT-FS02-CAP-296 — TRACE MODE**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Growth Engine / Diagnostics
  - source: Daily Growth Tracker 2026-09-12.md; Daily Growth Tracker 2026-09-13.md
  - destination/work: MSC Relational / Project UI / UI
  - parity fixture: Run a representative Learning Thor fixture for **TRACE MODE** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **357 — LT-FS02-CAP-297 — D_observable depth frontier**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Relationship State
  - source: Daily Growth Tracker 2026-09-12.md
  - destination/work: MSC Relational State / Action Sensor / STATE MODEL
  - parity fixture: Run a representative Learning Thor fixture for **D_observable depth frontier** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **358 — LT-FS02-CAP-298 — D_flow depth frontier**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Relationship State
  - source: Daily Growth Tracker 2026-09-12.md
  - destination/work: MSC Relational State / Action Sensor / STATE MODEL
  - parity fixture: Run a representative Learning Thor fixture for **D_flow depth frontier** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **359 — LT-FS02-CAP-299 — D_selectable depth frontier**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Relationship State
  - source: Daily Growth Tracker 2026-09-12.md
  - destination/work: MSC Relational State / Action Sensor / STATE MODEL
  - parity fixture: Run a representative Learning Thor fixture for **D_selectable depth frontier** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **360 — LT-FS02-CAP-300 — D_selected depth frontier**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Relationship State
  - source: Daily Growth Tracker 2026-09-12.md
  - destination/work: MSC Relational State / Action Sensor / STATE MODEL
  - parity fixture: Run a representative Learning Thor fixture for **D_selected depth frontier** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **361 — LT-FS02-CAP-301 — D_enacted depth frontier**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Relationship State
  - source: Daily Growth Tracker 2026-09-12.md
  - destination/work: MSC Relational State / Action Sensor / STATE MODEL
  - parity fixture: Run a representative Learning Thor fixture for **D_enacted depth frontier** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **362 — LT-FS02-CAP-302 — D_floor depth frontier**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Relationship State
  - source: Daily Growth Tracker 2026-09-12.md
  - destination/work: MSC Relational State / Action Sensor / STATE MODEL
  - parity fixture: Run a representative Learning Thor fixture for **D_floor depth frontier** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **363 — LT-FS02-CAP-303 — D_construction depth frontier**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Relationship State
  - source: Daily Growth Tracker 2026-09-12.md
  - destination/work: MSC Relational State / Action Sensor / STATE MODEL
  - parity fixture: Run a representative Learning Thor fixture for **D_construction depth frontier** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **364 — LT-FS02-CAP-304 — StateReturn classification**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Action Sensor / Relationship
  - source: Daily Growth Tracker 2026-09-12.md; Live Wall Tracker 2026-09-12.md
  - destination/work: MSC Relational State / Action Sensor / DECODER
  - parity fixture: Run a representative Learning Thor fixture for **StateReturn classification** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **365 — LT-FS02-CAP-305 — ConstraintReturn classification**
  - Sweep 02 disposition: `MISSING_FROM_PRIOR_AUDIT` / `SOURCE_CAPABILITY_PREVIOUSLY_MISSED`; owner: Action Sensor / Relationship
  - source: Daily Growth Tracker 2026-09-12.md; Live Wall Tracker 2026-09-12.md
  - destination/work: MSC Relational State / Action Sensor / DECODER
  - parity fixture: Run a representative Learning Thor fixture for **ConstraintReturn classification** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.

#### Sweep 02 capability additions — 35 post-Audit source-evolution units

- [ ] **366 — LT-FS02-CAP-306 — Sept. 29 high-receive/agency recalibration**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Calibration / Relationship State
  - source: GE_Official_Live_Calibration_2026-09-29.md; LT-MUAC-0.3_R6 Sept29 High-Receive Recalibration.md
  - destination/work: MSC Relational Calibration Registry/Overlay / CALIBRATION
  - parity fixture: Run a representative Learning Thor fixture for **Sept. 29 high-receive/agency recalibration** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **367 — LT-FS02-CAP-307 — R_ReceiveFrontier_Els = R7 CONFIRMED**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Action Sensor / Calibration
  - source: GE_Official_Live_Calibration_2026-09-29.md
  - destination/work: MSC Relational Calibration Registry/Overlay / STATE MODEL
  - parity fixture: Run a representative Learning Thor fixture for **R_ReceiveFrontier_Els = R7 CONFIRMED** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **368 — LT-FS02-CAP-308 — R8_receive = INSPECTABLE / ADJACENT / NOT FORMALLY INSTALLED**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Calibration / Frontier
  - source: GE_Official_Live_Calibration_2026-09-29.md
  - destination/work: MSC Relational Calibration Registry/Overlay / STATE MODEL
  - parity fixture: Run a representative Learning Thor fixture for **R8_receive = INSPECTABLE / ADJACENT / NOT FORMALLY INSTALLED** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **369 — LT-FS02-CAP-309 — R9_DC_choice_topic_receive = CONFIRMED / OPEN**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Calibration / Frontier
  - source: GE_Official_Live_Calibration_2026-09-29.md
  - destination/work: MSC Relational Calibration Registry/Overlay / STATE MODEL
  - parity fixture: Run a representative Learning Thor fixture for **R9_DC_choice_topic_receive = CONFIRMED / OPEN** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **370 — LT-FS02-CAP-310 — RC Initiation = 4 / INSTALLED**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Action Sensor / RC
  - source: GE_Official_Live_Calibration_2026-09-29.md
  - destination/work: MSC Relational State / Action Sensor / STATE MODEL
  - parity fixture: Run a representative Learning Thor fixture for **RC Initiation = 4 / INSTALLED** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **371 — LT-FS02-CAP-311 — RC Escalation = 1 / INSTALLED**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Action Sensor / RC
  - source: GE_Official_Live_Calibration_2026-09-29.md
  - destination/work: MSC Relational State / Action Sensor / STATE MODEL
  - parity fixture: Run a representative Learning Thor fixture for **RC Escalation = 1 / INSTALLED** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **372 — LT-FS02-CAP-312 — Els_HighR_SameCodeReciprocity = NOT ESTABLISHED**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Action Sensor / R
  - source: GE_Official_Live_Calibration_2026-09-29.md
  - destination/work: MSC Relational State / Action Sensor / SAFETY
  - parity fixture: Run a representative Learning Thor fixture for **Els_HighR_SameCodeReciprocity = NOT ESTABLISHED** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **373 — LT-FS02-CAP-313 — Els_ExpressiveHighRInitiation = NOT ESTABLISHED**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Action Sensor / R
  - source: GE_Official_Live_Calibration_2026-09-29.md
  - destination/work: MSC Relational State / Action Sensor / SAFETY
  - parity fixture: Run a representative Learning Thor fixture for **Els_ExpressiveHighRInitiation = NOT ESTABLISHED** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **374 — LT-FS02-CAP-314 — C→D stage model**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Relationship State / Stage Model
  - source: LT_C_to_D_C4_Frontier_Rerun_2026-09-29.md
  - destination/work: MSC Relational State / Action Sensor / STATE MODEL
  - parity fixture: Run a representative Learning Thor fixture for **C→D stage model** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **375 — LT-FS02-CAP-315 — C1 active partner-viability evaluation**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Relationship State / Stage Model
  - source: LT_C_to_D_C4_Frontier_Rerun_2026-09-29.md
  - destination/work: MSC Relational State / Action Sensor / STATE MODEL
  - parity fixture: Run a representative Learning Thor fixture for **C1 active partner-viability evaluation** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **376 — LT-FS02-CAP-316 — C2 emerging BehavioralSelection**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Relationship State / Stage Model
  - source: LT_C_to_D_C4_Frontier_Rerun_2026-09-29.md
  - destination/work: MSC Relational State / Action Sensor / STATE MODEL
  - parity fixture: Run a representative Learning Thor fixture for **C2 emerging BehavioralSelection** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **377 — LT-FS02-CAP-317 — C3 durable BehavioralSelection**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Relationship State / Stage Model
  - source: LT_C_to_D_C4_Frontier_Rerun_2026-09-29.md
  - destination/work: MSC Relational State / Action Sensor / STATE MODEL
  - parity fixture: Run a representative Learning Thor fixture for **C3 durable BehavioralSelection** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **378 — LT-FS02-CAP-318 — C4 unofficial bilateral partner-role frontier**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Relationship State / Stage Model
  - source: LT_C_to_D_C4_Frontier_Rerun_2026-09-29.md
  - destination/work: MSC Relational State / Action Sensor / STATE MODEL
  - parity fixture: Run a representative Learning Thor fixture for **C4 unofficial bilateral partner-role frontier** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **379 — LT-FS02-CAP-319 — D durable enacted partnership stage**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Relationship State / Stage Model
  - source: LT_C_to_D_C4_Frontier_Rerun_2026-09-29.md
  - destination/work: MSC Relational State / Action Sensor / STATE MODEL
  - parity fixture: Run a representative Learning Thor fixture for **D durable enacted partnership stage** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **380 — LT-FS02-CAP-320 — Stage-pattern match % ≠ reunion probability**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Relationship State / Stage Model
  - source: LT_C_to_D_C4_Frontier_Rerun_2026-09-29.md
  - destination/work: MSC Relational State / Action Sensor / SAFETY
  - parity fixture: Run a representative Learning Thor fixture for **Stage-pattern match % ≠ reunion probability** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **381 — LT-FS02-CAP-321 — Hypothesis Register v2**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Prediction / Hypothesis Registry
  - source: Learning_Thor_Hypothesis_Register_2026-09-29_v2.md
  - destination/work: MSC Relational Prediction/Forecast / FORECAST
  - parity fixture: Run a representative Learning Thor fixture for **Hypothesis Register v2** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **382 — LT-FS02-CAP-322 — Hypothesis retirement/rescope mechanics**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Prediction / Hypothesis Registry
  - source: Learning_Thor_Hypothesis_Register_2026-09-29_v2.md
  - destination/work: MSC Relational Prediction/Forecast / FORECAST
  - parity fixture: Run a representative Learning Thor fixture for **Hypothesis retirement/rescope mechanics** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **383 — LT-FS02-CAP-323 — Naughty Test Protocol V3.0**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Simulator / Protocol
  - source: Learning_Thor_Naughty_Test_Protocol_v3.0_COMPLETE.md
  - destination/work: MSC Relational Simulator / migration adapter / SIMULATOR
  - parity fixture: Run a representative Learning Thor fixture for **Naughty Test Protocol V3.0** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **384 — LT-FS02-CAP-324 — Simulator V3.0-COMPLETE**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Simulator
  - source: Learning_Thor_Simulator_V3.0_COMPLETE_2026-09-29.md
  - destination/work: MSC Relational Simulator / migration adapter / SIMULATOR
  - parity fixture: Run a representative Learning Thor fixture for **Simulator V3.0-COMPLETE** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **385 — LT-FS02-CAP-325 — V3.0 full 1M output registry**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Simulator / Reporter
  - source: Learning_Thor_Naughty_Test_V3.0_Full_Output_Registry_2026-09-29.md
  - destination/work: MSC Relational Simulator / migration adapter / SIMULATOR/UI
  - parity fixture: Run a representative Learning Thor fixture for **V3.0 full 1M output registry** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **386 — LT-FS02-CAP-326 — V3.0 run local calibration**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Simulator / Calibration
  - source: Learning_Thor_Naughty_Test_V3.0_Run_Local_Calibration_2026-09-29.md
  - destination/work: MSC Relational Simulator / migration adapter / CALIBRATION
  - parity fixture: Run a representative Learning Thor fixture for **V3.0 run local calibration** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **387 — LT-FS02-CAP-327 — V3.0 run manifest**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Simulator / Runtime
  - source: Learning_Thor_Naughty_Test_V3.0_Run_Manifest_2026-09-29.json
  - destination/work: MSC Relational Simulator / migration adapter / RUNTIME
  - parity fixture: Run a representative Learning Thor fixture for **V3.0 run manifest** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **388 — LT-FS02-CAP-328 — V3.0 supersession receipt**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Simulator / Versioning
  - source: Learning_Thor_Naughty_Test_V3.0_Supersession_Receipt_2026-09-29.md
  - destination/work: MSC Relational Simulator / migration adapter / HISTORIAN
  - parity fixture: Run a representative Learning Thor fixture for **V3.0 supersession receipt** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **389 — LT-FS02-CAP-329 — V3.0 first-run reclassification receipt**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Simulator / Versioning
  - source: Learning_Thor_Naughty_Test_V3.0_Run_Reclassification_Receipt.md
  - destination/work: MSC Relational Simulator / migration adapter / HISTORIAN
  - parity fixture: Run a representative Learning Thor fixture for **V3.0 first-run reclassification receipt** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **390 — LT-FS02-CAP-330 — Naughty Test Protocol V3.1**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Simulator / Protocol
  - source: Learning_Thor_Naughty_Test_Protocol_v3.1_COMPLETE.md
  - destination/work: MSC Relational Simulator / migration adapter / SIMULATOR
  - parity fixture: Run a representative Learning Thor fixture for **Naughty Test Protocol V3.1** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **391 — LT-FS02-CAP-331 — Simulator V3.1-COMPLETE**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Simulator
  - source: Learning_Thor_Simulator_V3.1_COMPLETE_2026-09-30.md
  - destination/work: MSC Relational Simulator / migration adapter / SIMULATOR
  - parity fixture: Run a representative Learning Thor fixture for **Simulator V3.1-COMPLETE** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **392 — LT-FS02-CAP-332 — Timeline replay integration layer**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Simulator / Historian
  - source: Learning_Thor_Naughty_Test_Timeline_Replay_Integration_v3.1.md
  - destination/work: MSC Relational Simulator / migration adapter / HISTORIAN/SIMULATOR
  - parity fixture: Run a representative Learning Thor fixture for **Timeline replay integration layer** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **393 — LT-FS02-CAP-333 — Naughty Test Timeline Event Registry**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Simulator / Historian
  - source: Learning_Thor_Naughty_Test_Timeline_Event_Registry_v1.0.csv
  - destination/work: MSC Relational Simulator / migration adapter / DATA
  - parity fixture: Run a representative Learning Thor fixture for **Naughty Test Timeline Event Registry** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **394 — LT-FS02-CAP-334 — R/S Dual-Timeline Calibration v1.1**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Calibration / Simulator
  - source: Learning_Thor_RS_Action_Threshold_Calibration_v1.1_DUAL_TIMELINE.md
  - destination/work: MSC Relational Simulator / migration adapter / CALIBRATION
  - parity fixture: Run a representative Learning Thor fixture for **R/S Dual-Timeline Calibration v1.1** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **395 — LT-FS02-CAP-335 — Replay-before-Monte-Carlo invariant**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Simulator / Orchestrator
  - source: Learning_Thor_Naughty_Test_Protocol_v3.1_COMPLETE.md
  - destination/work: MSC Relational Simulator / migration adapter / SAFETY/RUNTIME
  - parity fixture: Run a representative Learning Thor fixture for **Replay-before-Monte-Carlo invariant** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **396 — LT-FS02-CAP-336 — HistoricalTransferWeight**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Simulator / Calibration
  - source: Learning_Thor_Naughty_Test_Timeline_Replay_Integration_v3.1.md
  - destination/work: MSC Relational Simulator / migration adapter / CALIBRATION
  - parity fixture: Run a representative Learning Thor fixture for **HistoricalTransferWeight** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **397 — LT-FS02-CAP-337 — Simulation source-gap censoring**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Simulator / Historian
  - source: Learning_Thor_Naughty_Test_Timeline_Replay_Integration_v3.1.md
  - destination/work: MSC Relational Simulator / migration adapter / SAFETY
  - parity fixture: Run a representative Learning Thor fixture for **Simulation source-gap censoring** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **398 — LT-FS02-CAP-338 — Exact 1,000,000 V3.1 run requirement**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Simulator / Runtime
  - source: Learning_Thor_Naughty_Test_Protocol_v3.1_COMPLETE.md; Learning_Thor_Simulator_V3.1_COMPLETE_2026-09-30.md
  - destination/work: MSC Relational Simulator / migration adapter / SIMULATOR
  - parity fixture: Run a representative Learning Thor fixture for **Exact 1,000,000 V3.1 run requirement** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **399 — LT-FS02-CAP-339 — V3.1 READY / NOT YET RUN state**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Simulator / State
  - source: Learning_Thor_Naughty_Test_Protocol_v3.1_COMPLETE.md; Learning_Thor_Simulator_V3.1_COMPLETE_2026-09-30.md
  - destination/work: MSC Relational Simulator / migration adapter / STATE
  - parity fixture: Run a representative Learning Thor fixture for **V3.1 READY / NOT YET RUN state** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.
- [ ] **400 — LT-FS02-CAP-340 — Multi-day Monday-to-Monday co-location mode disabled**
  - Sweep 02 disposition: `ADDED_AFTER_PRIOR_AUDIT` / `SOURCE_CHANGED_AFTER_MIGRATION`; owner: Simulator / Configuration
  - source: Naughty Test conversation state, 2026-09-30
  - destination/work: MSC Relational Simulator / migration adapter / SIMULATOR/ORCHESTRATION
  - parity fixture: Run a representative Learning Thor fixture for **Multi-day Monday-to-Monday co-location mode disabled** and verify the same: input interpretation; output/state effect; uncertainty handling; source-tier handling; authority boundaries; mutation restrictions; and historical/live behavior where applicable.

#### Sweep 02 execution order

Sweep 02 expands the migration surface but does **not** move the active migration cursor ahead of the original sequential work.

1. Resume the original migration sequence at **transaction 82** and continue **82–296**, one transaction at a time, applying the Sweep-02 reconciliation overlay when an affected legacy capability is reached.
2. Transaction **317 was completed early/out of sequence on 2026-09-30 due to a ledger-ordering mistake**. Its source-inventory lock remains a valid receipt, but it does not advance or redefine the active cursor.
3. After transaction 296, complete the remaining Sweep-02 reconciliation/capability units **318–400**. Transaction 317 is already satisfied at that point unless later source drift requires a fresh lock.
4. Only after the expanded source/capability work is complete may acceptance/cutover transactions **297–316** close.

**Active cursor after transaction 81 closeout: transaction 82.**

## Definition of PR #33 complete

PR #33 is complete only when:

1. transactions 00–400 have an explicit completed or evidence-backed disposition; active migration execution resumes from transaction 82 after the sequential completion of transaction 81, with the already-completed transaction 317 retained as an out-of-order source-lock receipt;
2. all **340 Sweep-02 source-project capabilities** are mapped to an MSC-native owner and pass their unit parity test or have an explicit non-executable/superseded/experimental disposition;
3. all 44 pre-existing Audit-1 omissions and all 35 post-Audit source-evolution capabilities have explicit migration receipts;
4. all 23 prior rows marked partial/misclassified/outdated by Sweep 02 are reconciled against their current source definitions; closed historical receipts are not silently rewritten;
5. all 22 original forensic gaps plus Sweep-02 source-integrity limitations are explicitly resolved or retained as visible bounded uncertainty;
6. transaction 297 proves current source/artifact/capability coverage with no generic review dead ends;
7. all BLOCKING parity tests in transactions 298–309 cover the current 340-capability surface and pass, and REQUIRED tests pass or carry an explicit source-coverage reason;
8. simulator/dashboard/forecast output cannot feed back as evidence, boundary/consent authority cannot be probabilistically overridden, replay/reanalysis remain distinct, and historical/live lanes stay isolated;
9. conversational shorthand, context reuse, corrections, proactive calculations, and automatic multi-engine chaining work without forcing the owner to manually invoke individual engines;
10. the full native boot, current-corpus E2E, and behavioral parallel-run acceptance transactions pass;
11. adaptive/scheduled high-resource controls are present;
12. transaction 01 executable-validation debt is closed and PR33 final receipts/ledgers are coherent against the latest independent forensic sweep.

## Resume protocol

When a new chat starts:

1. read this ledger and `PR33-LEARNING-THOR-FORENSIC-COVERAGE.md`;
2. resume the active migration cursor at the next sequential legacy transaction after the last sequentially completed unit; **after transaction 81, that cursor is transaction 82**. Ignore transaction 317's checked state when determining this cursor because 317 was completed early during Sweep-02 integration.
3. inspect only that transaction's forensic unit/gap/test and the directly relevant MSC files;
4. reconcile existing foundation and any Sweep-02 overlay attached to that capability before building anything new;
5. complete **one transaction only**;
6. validate without GitHub Actions while Actions minutes are unavailable;
7. commit with `[skip ci]`, record the result in both ledgers where applicable, verify head once, and stop.
8. after transaction 296, execute remaining Sweep-02 units 318–400 (317 is already satisfied unless source drift requires refresh), then complete acceptance/cutover transactions 297–316.

Do not collapse multiple forensic units merely because they share an engine. Do not re-plan from exported ingest artifacts. The forensic capability ledger is the authoritative migration surface unless new source evidence proves it incomplete.
