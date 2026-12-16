# PR33/PR43 acceptance work register — transactions 297–316

Checkpoint against `8dc86ce7b00a2e409bbd3b0737b76f94da5453a7`, 2026-12-15. Run #20's executable tests passed; its acceptance gate did not. No acceptance row is closed by this work register.

| Transaction | Current evidence / next required evidence |
| --- | --- |
| 297 | All 483 capability IDs uniquely mapped, 22 formal gaps present, 569 locked paths located. Four locked metadata identities changed (lock rows 85, 86, 88, 89); recover or explicitly disposition original locked versions. 494 records lack locked versions; no byte-level verification. Historical receipt duplication at 173 retained as two historical records; not two capabilities. Ten historical overlay reconciliation rows are explicitly carried forward for current-source review. |
| 298–309 | Original 120 PAT identifiers and criticalities indexed (90 BLOCKING, 30 REQUIRED); no source parity run. Execute current, authorized source/destination fixtures including Sweep-03 coverage or record evidence-backed non-executable dispositions. Do not equate synthetic run #20 with source parity. |
| 310 | Verify independent native migration work can batch safely, preserve deterministic receipts and retries, and measure actual throughput; not established by this audit. |
| 311 | CLOSED for the original repository UI deliverable: artifact-scoped results, native projection states and linked receipts, guided reroute and configured retry, with passing UI and HTTP/service regressions in run #21. Live deployment acceptance remains under 312–314. |
| 312 | Require real migrated-state native boot, 28-section output contract, coherent feature/health/writeback receipts, and retryable failure. |
| 313 | Requires owner-authorized current corpus and accessible Unraid/Ingest runtime; no deployment or migration executed from this connector. |
| 314 | Requires authorized source/destination behavioral traces and human review; no invented replay or source-side execution. |
| 315 | Requires resource discovery, bounded concurrency and scheduled CPU/RAM/GPU controls verified on host. |
| 316 | Run #20 records executable success for the tested commit; final acceptance and release receipt remain blocked on 297–315 and current source evidence. |

The frozen 569-file scope is not the entire current Library. The direct listings of the 33 locked parent directories contain 524 additional files; additional folders were not exhaustively enumerated. Do not silently include or ignore drift. Keep the frozen audit lock and reconcile any new owner-approved scope separately.

Evidence: `docs/migrations/source-audit/PR33-TXN-297-COVERAGE-AUDIT.json`, `docs/migrations/source-audit/PR33-PAT-ACCEPTANCE-INDEX.json`, run #20 verification receipt. No private source content copied into these new indexes. Existing source records, owner gates and workflow unchanged. No new Actions dispatched.

## Bounded repository implementation progress

- 310/315: Independent, read-only source discovery inspection now supports owner-configured `MSC_MIGRATION_DISCOVERY_WORKERS=auto` or a positive integer, default `1`. CPU affinity and estimated available RAM (including cgroup limits where available) bound parallelism. Enumeration order, read-only behavior, source identity checks and error propagation retained. This does not parallelize authoritative migration writes, reserve GPU, or implement a host scheduler. Full native throughput and adaptive scheduled resource acceptance remain open.
- 311: Migration Center displays the latest saved, job-scoped reconciliation counters, blockers, owner attention and pending-domain breakdown without requiring JSON interpretation. Uses existing owner-gated workflow; per-adapter reroute/retry acceptance remains open.
- Local isolated helper tests passed (4 worker tests); full repository and browser integration tests not executed for these changes.

## Source recovery and staged-corpus preflight (297/313)

- Exact original locked versions for inventory rows 85, 86, 88 and 89 were requested through Library read; all four references were unavailable on the accessible surface. Current replacement records are not original-version evidence. Preserve all four as unresolved; no silent relock.
- Added read-only `services/migrations/msc_pr33_corpus_preflight.py`: compare an owner-controlled, quiescent staging directory against locked paths/sizes and separately supplied per-file SHA-256 hashes. Missing, extra, symlink, nonregular, unreadable, changing, wrong-size or wrong-hash files prevent a full match. Output contains counts and inventory ordinals, not contents. Does not attest the authority of supplied hashes or run ingest, migration, acceptance or release. It is not an adversarial filesystem sandbox.
- Run from the repository root on a host with access to the staged corpus: `python -m services.migrations.msc_pr33_corpus_preflight --root /path/to/staged-corpus --inventory docs/migrations/source-audit/LT_FORENSIC_SWEEP_02_SOURCE_INVENTORY_LOCK.json --hash-manifest /path/to/independent-hashes.json`. The hash manifest is a JSON object keyed by paths relative to the staged root, with lowercase SHA-256 values from an independently established original corpus. Do not derive expected hashes from the replacement files under test. Without that manifest the command reports missing hashes and exits nonzero.
- Eight synthetic temporary-directory tests passed locally. Real-corpus execution not performed: original byte hashes and staging host unavailable. Transactions 297 and 313 remain open; no new GitHub Actions.

## Job-scoped migration reviewer (311)

- Added job-specific navigation from Migration Center's recorded ingest targets and reconciliation snapshot to the existing Ingest reviewer. Linked jobs load directly by ID, even outside the recent job list; unavailable jobs and mismatched artifact IDs do not fall back to an unrelated job/artifact. Offline links do not select fixture records.
- Artifact review now queries native projections, its own approval envelope and up to 500 artifact-specific delivery attempts, rather than assuming the global latest-100 handoff list is complete. Unavailable approval/history remains explicit; stale selection responses are discarded. Existing explicit owner review, routing and configured handoff validation/dispatch controls remain the action path. No auto-retry or auto-reroute added.
- Full live per-adapter execution/receipt acceptance remains unverified; this is a repository UI change. No Actions requested. Fourteen mocked JavaScript assertions passed against the exact updated assets (including job/artifact selection, scoped escaped history, GET-only navigation, invalid references, blocked dispatch, unavailable history and stale responses) using a query-parameter shim. Added Python unittest wrapper for Node; full live browser/server integration tests have not run.

## Native bootstrap readback gate (312)

- Migration completion now independently reads the latest recorded native attempt, binds it to the exact migration plan/relation/run, and requires current native consistency verification, boot/writeback receipt identity, the 28-section dashboard, feature completeness and health/writeback/coherence PASS. A saved PASS alone or a superseded run is insufficient. A previously claimed but unverifiable PASS blocks automatic replay; explicit failed attempts remain retryable. Historical acceptance is not implied by current-state checks.
- Added seven isolated synthetic unit cases and updated the existing completion-state expectation. Tests authored, not executed in this change; full native cold-start integration and live migrated-state acceptance remain open. No Actions invoked.

## Exact ingest job and corpus identity acceptance (313)

- Extended the existing host-local, read-only Ingest acceptance checker with explicit job selection, pinned package SHA-256, exact locked source paths/sizes/independent hashes, and duplicate/missing/untrusted artifact detection. Package control rows are counted separately; they do not satisfy locked source coverage. Existing native owner/workflow checks retained. SQLite connections use read-only URI and query-only mode. The checker compares stored artifact identities, not independent archive bytes or source authority; it cannot certify full migration acceptance.
- Run after staging and approved migration on the Unraid host: `python -m ops.maintenance.msc_ingest_acceptance --data-root /msc-data --project 'Learning Thor' --job-id JOB_ID --package-sha256 PACKAGE_SHA256 --corpus-inventory docs/migrations/source-audit/LT_FORENSIC_SWEEP_02_SOURCE_INVENTORY_LOCK.json --independent-hashes /path/to/independent-hashes.json`. Supply actual independently obtained identifiers and hashes. Use a quiescent deployment or consistent read-only snapshots; cross-store reads are not a global atomic snapshot. Native boot/readback and owner-reviewed acceptance remain separate gates.
- Six new synthetic regression cases authored; not executed in this change. Live Unraid access, original source byte hashes and actual migrated receipts still unavailable. Transaction 313 remains open; no GitHub Actions.

## Pinned behavioral campaign review (314)

- Added batch review of owner-supplied fixture plans and paired captures, reusing the GAP-019 graph comparator and GAP-018 command-miss assessment. Requires current destination commit, pinned inventory digest, explicit source build and matching fixture input. Independently checks local capture files against declared hashes; reports missing pairs, trigger differences, unknown/mismatched metadata and unrepresented capability/PAT mappings. Actual semantic parity and capture origin remain unverified. New trace differences and command misses are review-only next-sweep candidates; native guards and existing ledger rows unchanged.
- Usage and limitations: `docs/migrations/source-audit/PR33-TXN-314-PARALLEL-RUN-PROCEDURE.md`. Ten synthetic regression tests authored, not executed in this change. No actual source/destination behavioral run, owner acceptance or GitHub Actions; transaction remains open.

## Scheduled resource policy (315)

- Optional owner deployment JSON policy selects normal/high-power worker and RAM-reserve budgets in an explicit local-time window; rechecks CPU and memory at bounded read-batch boundaries. CPU affinity now also respects detected cgroup v2 quota. Unknown or inadequate configured RAM headroom stops new batches. Existing default serial discovery and no automatic imports retained.
- GPU execution remains disabled for read-only discovery; actual GPU/native write scheduling, global resource reservations and host throughput acceptance remain open. See `docs/migrations/source-audit/PR33-TXN-315-RESOURCE-POLICY.md`. Seven synthetic regression cases authored, not executed. No GitHub Actions.

## Final release prerequisite inventory (316)

- Historical TX001 executable debt verified against its original 00–81 receipt; run #20 also explicitly passed both named TX001 runtime tests. Later implementation changes require new verification. PR43 reported mergeable at c55d2d2; no merge performed.
- Added final release preflight covering every 297–315 acceptance row plus current TX001, capability parity/dispositions, overlay and gap reconciliation, authority boundaries, executable shards and mergeability review. It checks local receipt hashes and pinned build/inventory identity without authenticating source or granting acceptance. TX316 is not its own prerequisite; the existing final CI ledger gate remains intact. See `docs/migrations/source-audit/PR33-TXN-316-RELEASE-PREFLIGHT.md`.
- Eight synthetic tests authored, not executed. All 20 acceptance rows remain open. No Actions triggered, no release or merge authorized.

## Verification follow-up — scheduled discovery deployment wiring

- Fixed missing environment pass-through in the development and Unraid Compose models; `.env.example` retains serial/disabled defaults and documents the opt-in JSON policy. No host configuration or container was changed.
- Executed all seven `test_migration_resource_policy.py` tests in an isolated local Python directory; 7/7 PASS. Git blob IDs of the exact policy module, read-worker dependency and test module matched PR43 head `59b53f2`: `9a43efee05b10381bb514014646b2ec632d6ad43`, `e0c26fdd7d40ddb7cc0f25192cd04ce81ad9a888`, `8a8d6cb1b08e1fb2e6dfcabd67b9ef117573581d`. These verify only the isolated worker policy, not Compose interpolation, the native GPU scheduler, or live host acceptance. No full repository checkout or Actions run.

## Verification follow-up — native bootstrap failure and retry UI

- Confirmed the native receipt table carries BOOT/WRITEBACK identity and PASS status. Readback now requires both receipt rows to be PASS and converts SQLite read errors into explicit unverified results. Migration Center no longer colors a saved runtime attempt as verified or disables all failed-run retries; only explicit failure statuses permit retry, with existing binding/source prerequisites and owner confirmation. API failure/unverified responses remain visibly distinct from success.
- Nine isolated bootstrap readback unit cases executed locally, including SQLite lock and non-PASS receipt regressions. Browser asset syntax checked; live browser/server integration and full native cold-start tests remain outstanding. No Actions or acceptance closure.

## Verification follow-up — exact external receipt identity (313)

- Confirmed the committed locked inventory uses the expected path/size fields and contains 569 records, and the trusted package parser supplies project-relative source identities. This is schema inspection, not original-byte verification.
- Corrected the optional receipt-sandbox acceptance gate: equal receipt counts no longer suffice; require exact selected-job artifact/receipt ID pairs and reject delivered IDs outside the job. Missing identity columns/values block required-receipt mode. Updated the sandbox fixture to match the actual receipt schema and added three regression cases. External adapters remain optional unless required; native acceptance is not certified by sandbox receipts.
- Regression tests authored, not executed against the full acceptance module in this turn. Live corpus/host evidence and full executable verification remain outstanding. No GitHub Actions.

## Follow-up repairs — acceptance identity and staged-tree completeness

- **313 receipt gate:** The read-only job-scoped acceptance checker now rejects duplicate `(artifact_id, receipt_id)` records in the selected sandbox job, even when unique-id sets and counts otherwise agree. It reports the duplicate row count. Legacy `delivery_attempts` tables lacking `receipt_id` no longer crash the query; absent external identity is reported explicitly and delivered attempts without receipt IDs fail closed. Two new regression cases exercise these behaviors, alongside the existing count and pair mismatch tests.
- **297/313 corpus preflight:** The staged-source check now rejects unexpected directories, including empty ones, while allowing parent directories required by locked file paths. Non-object inventory records raise an explicit validation error rather than an incidental attribute exception. Three regression cases were added for these conditions.
- These changes are committed only on PR #43 (`learning-thor-migration-v2`), with `[skip ci]`. The new regressions have **not** been executed as a full repository checkout or GitHub Actions run. No source bytes, live-Unraid acceptance, source-side behavioral traces, or owner-approved dispositions have been obtained. **297–316 remain OPEN; 524/544 is unchanged.** Full validation run #20 predates these fixes and cannot certify the updated head.

## Follow-up — original PAT criticality integrity (297–309/316)

- Coverage audit now verifies each of the original 120 PAT risk assignments against the indexed source specification, not only the allowed labels: G, H and J are REQUIRED; the remaining domains are BLOCKING. Swapping criticalities while retaining the same totals is a structural defect. Unexpected gap identifiers are also reported. Updated synthetic fixtures and added a regression for risk-label swapping. Tests authored, not executed in this change. No acceptance closure or Actions dispatch.

## Run #21 verification follow-up

- All executable jobs passed on `ed8b99f2dd8d5552f1b24bd8a1fb51b04bb14415`; 6,061 top-level tests, including the six new receipt, corpus-directory and PAT risk-label regression tests, were explicitly observed as passing. Ingest shard had one skip. Static validation failed only on open acceptance transactions 297–316. See `docs/migrations/source-audit/PR33-VALIDATION-RUN-21-00-543-RECEIPT.md`.
- No newly reported executable defect. Source-byte authority, real host/native acceptance, behavioral parity and owner-reviewed dispositions remain missing. No gate weakened, no acceptance row closed and no new workflow requested in this documentation checkpoint.

## Individual closeout reassessment — transaction 311

The original TX311 text requires an owner UI, not a real-corpus migration. Source inspection and run #21's passing UI and HTTP/service regressions establish the repository-level delivery; linked receipt IDs and native projection states expose recorded writes without JSON editing. Guided reroute and configured dispatch/retry are explicit existing controls, subject to native authority gates. Mark 311 checked in both ledgers and attach `docs/migrations/source-audit/PR33-TXN-311-OWNER-REVIEW-UI-RECEIPT.md`. This is not live browser/Unraid acceptance, source parity, or proof every native adapter has executed on original files. The latter remain separate gates. 525/544 checked; 297–310 and 312–316 remain OPEN. No workflow changes or new Actions.
