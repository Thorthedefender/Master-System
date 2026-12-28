# PR33/PR43 verification run 21 — executable PASS; acceptance OPEN

Tested commit: `ed8b99f2dd8d5552f1b24bd8a1fb51b04bb14415`, branch `learning-thor-migration-v2`. Run completed 2026-12-15 Central / 2026-12-16 UTC. [Workflow run #21](https://github.com/Thorthedefender/Master-System/actions/runs/49684339825).

| Job | Observed result |
| --- | --- |
| [Scope/static](https://github.com/Thorthedefender/Master-System/actions/runs/49684339825/job/153041626395) | FAIL at ledger gate only; preceding checks passed |
| [Top-level transaction regressions](https://github.com/Thorthedefender/Master-System/actions/runs/49684339825/job/153041625822) | 6061 tests OK |
| [Ingest/migration](https://github.com/Thorthedefender/Master-System/actions/runs/49684339825/job/153041626200) | 199 tests OK (1 skipped); 2 and 6 tests OK |
| [Learning Thor](https://github.com/Thorthedefender/Master-System/actions/runs/49684339825/job/153041626343) | 162 tests OK |
| [Container/runtime smoke](https://github.com/Thorthedefender/Master-System/actions/runs/49684339825/job/153041626371) | PASS |
| [Summary](https://github.com/Thorthedefender/Master-System/actions/runs/49684339825/job/153044377129) | FAIL |

Counts may overlap. Explicitly passed repair regressions: `test_duplicate_sandbox_receipt_identity_blocks_exact_acceptance`, `test_legacy_delivery_table_without_receipt_identity_is_explicitly_blocked`, `test_declared_parent_directories_are_allowed`, `test_malformed_inventory_record_is_rejected`, `test_untracked_empty_directory_blocks_exact_staging`, `test_original_pat_criticality_cannot_be_reclassified`.

Ledger: 524/544 checked; 442 recognized required closeouts; only open rows 297–316, no unexpected open rows. No missing or duplicate transaction rows or missing checked-row receipts reported. The all-closed validation receipt was not generated. This observed-run record is not that receipt and does not authorize release, cutover, or merge. Original source and live native acceptance remain outstanding.
