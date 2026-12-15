# PR33/PR43 acceptance work register — transactions 297–316

Checkpoint against `8dc86ce7b00a2e409bbd3b0737b76f94da5453a7`, 2026-12-15. Run #20's executable tests passed; its acceptance gate did not. No acceptance row is closed by this work register.

| Transaction | Current evidence / next required evidence |
| --- | --- |
| 297 | All 483 capability IDs uniquely mapped, 22 formal gaps present, 569 locked paths located. Four locked metadata identities changed (lock rows 85, 86, 88, 89); recover or explicitly disposition original locked versions. 494 records lack locked versions; no byte-level verification. Historical receipt duplication at 173 retained as two historical records; not two capabilities. Ten historical overlay reconciliation rows are explicitly carried forward for current-source review. |
| 298–309 | Original 120 PAT identifiers and criticalities indexed (90 BLOCKING, 30 REQUIRED); no source parity run. Execute current, authorized source/destination fixtures including Sweep-03 coverage or record evidence-backed non-executable dispositions. Do not equate synthetic run #20 with source parity. |
| 310 | Verify independent native migration work can batch safely, preserve deterministic receipts and retries, and measure actual throughput; not established by this audit. |
| 311 | Verify owner UI against actual per-adapter results/retry and coverage; do not confuse registry listing or plan-level retry with per-adapter acceptance. |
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
