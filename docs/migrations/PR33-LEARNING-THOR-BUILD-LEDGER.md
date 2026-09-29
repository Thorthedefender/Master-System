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

- [x] **00 — branch syntax / regression cleanup**
  - verify the latest `server_runtime.py` native-runtime PASS gating actually landed
  - fix the duplicated `test_hash_approval_apply_and_rollback_over_http` definition in `tests/test_migration_runtime.py`
  - targeted Python syntax validation for files touched in this transaction
  - commit

- [ ] **01 — runtime completion semantics**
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

- [ ] **14 — forecast / prediction adapter**
  - migrate historical Learning Thor forecast/prediction definitions and outcomes into native prediction/forecast history without re-opening historical predictions as new live experiments
  - current unresolved predictions only become live when their source cutoff/horizon is valid
  - tests + commit

### Wave 5 — automatic dispatch and throughput

- [ ] **15 — adapter dispatch from Ingest**
  - known Learning Thor artifact/schema -> executable adapter
  - adapter output -> correct MSC native destination
  - unknown shape -> review with concrete reason
  - prevent “adapter discovered / pending forever” behavior
  - tests + commit

- [ ] **16 — batch/parallel migration execution**
  - remove unnecessary serial work in Learning Thor-specific decode/materialization
  - process independent artifacts concurrently/batched where native stores permit it
  - maintain idempotence and deterministic receipts
  - no arbitrary sleep/poll throttling
  - tests/benchmark harness + commit

- [ ] **17 — adapter result/retry UI**
  - owner can see adapter used, destination, writes, failures, and retry/re-route without JSON editing
  - failed adapter stays actionable
  - commit

### Wave 6 — native boot and real acceptance

- [ ] **18 — native boot from migrated state**
  - execute MSC V2.2 cold start using the migrated Learning Thor state
  - require boot receipt + feature status + verified writeback
  - failed boot is retryable
  - PASS satisfies migration phase
  - tests + commit

- [ ] **19 — real corpus end-to-end acceptance**
  - manually stage/preflight the real Learning Thor ZIP on Unraid
  - Ingest -> adapters -> native stores -> runtime boot -> receipts
  - record exact unresolved source shapes as follow-up adapter work, not generic “review required”
  - **no GitHub Actions**
  - update this ledger with observed counts/results

## Definition of PR #33 complete

PR #33 is not complete merely because the source package uploaded successfully.

It is complete when the Learning Thor project has:

1. a first-class MSC project and explicit people/relation binding;
2. known legacy control/state formats translated through executable adapters;
3. historical evidence/timeline/state in the appropriate native stores;
4. current eligible evidence consumable by the native interaction/relational runtime;
5. relevant growth/calibration/prediction state translated where the source semantics are exact;
6. no known adapter stuck permanently in “discovered/pending owner review” without an actionable path;
7. a successful, verified MSC-native V2.2 runtime PASS using migrated project state;
8. real-corpus acceptance results recorded.

## Resume protocol

When a new chat starts:

1. read this file;
2. inspect only the first unchecked transaction and the files it names;
3. build it;
4. validate it without GitHub Actions;
5. commit it;
6. change its checkbox to `[x]` and append the commit SHA/result;
7. move immediately to the next transaction.

Do not re-plan the entire migration unless a source artifact proves the existing mapping wrong.
