# PR51 batch 26 — PR37-372 SQLite integrity diagnostic partial implementation

Reviewed parent `f1fa0b1f10c574e0e4c5aa39e576a24186cc1a3b`. Original PR37-372 status OPEN. Minimum: approved read-only database integrity and foreign-key preflight, unsafe persisted state held. Mandatory package includes lock/corruption and actual mutation admission. This batch repairs an existing independent read-only diagnostic helper, not the write admission system.

## Confirmed issue and bounded repair

Baseline initial four fixtures: one passed; orphaned foreign key falsely reported ok despite quick_check passing, valid records lacked explicit FK-check status, and a filename with URI punctuation lacked the expected diagnostic result. Fixture filenames and records are disposable synthetic objects. Changes: exact file URI through Path.as_uri, mode=ro plus query_only and one read transaction; check foreign-key consistency and report only presence/absence of violations, not raw violating row IDs; aggregate ok requires both quick check and FK check. Invalid FK schema remains an error rather than success. Existing writable connection policy is unchanged. No mutation authorization, repair, restore, scheduling, external operation, or live database opened.

## Evidence and remaining work

Five new targeted checks passed: orphan, valid, exact literal filename, corrupt/missing without file creation, and malformed FK schema; byte preservation. Twenty-three previously selected specific fixture regressions rerun for declared snapshot, revision fence, subscription/reconciliation and inspection/corruption witnesses (not double counted), total 28/28. Python audit guard recorded zero forbidden socket/subprocess/process events. Previous closure source pin for shared SQLite helper differs only in sqlite_health; durable_connect unchanged and these affected fixture uses rerun. No runtime import or service start.

PR37-372 **PARTIAL_LOCAL_IMPLEMENTATION** only; original frozen OPEN unchanged. The read-only diagnostic helper now flags referential violations; actual mutation preflight linkage, locked-store handling with bounded measured deadline and full host/owner acceptance remain pending. No claim actual writes were prevented or live database checked; no new closure, formal VERIFIED unchanged. Full integrity scan time/resource needs separate review.

## Exact reviewed baseline input blobs

| Path | Git blob |
|---|---|
| services/storage/msc_sqlite.py | `a0a03e33d25d2cc0f523afdbb7c0fd46b14ff523` |
| tests/test_pr51_snapshot_persistence_closure.py | `b8898083dbcfaa4f3a56c55aa67ada050ad3ccde` |
| tests/test_pr51_revision_fence_closure.py | `97c0ad37ce86afff51c2857b75c1c96ed33c1c09` |
| tests/test_pr51_subscription_integrity_closure.py | `359fc11556e794deb2e0a46272ce1903b46f1ac8` |
| tests/test_pr51_inspection_integrity_partial.py | `81a0c73d1669acd1cbffac0cd53a1ce7bb0b2b07` |
| services/fabric/msc_world_model.py | `4e6140b247dfa60ccbabf29099df3f35ba749b7a` |
| services/fabric/msc_world_subscription.py | `d91f9da9128cce0b2cd15ceea23b3a14ce66e4ce` |
| services/fabric/msc_world_reconciliation.py | `8a075e040b8fdf45ec0dcc4bb23f460d4d9029d8` |
| services/fabric/msc_observation_freshness.py | `411d52cb485cbc2c72a69f0b1e8a4e36ac343f5d` |
| services/fabric/msc_temporal_context.py | `2d260681413be58c997bdbbea42ecdeaaac15ea6` |
| services/system/msc_clock_integrity.py | `8dbb0635c754dc8855cc26b44affe2e34cc57ccb` |
| services/system/msc_master_record_integrity.py | `3633af8d4ca0260ed671b03aafee2b2082e2e968` |
| services/system/msc_master_inspection.py | `7d420b1f5b38a1db37dda5e7c72723d54c2e1907` |
| services/system/msc_master_startup_migrations.py | `972f537384f73e33565f3868e958bb0571d95c55` |
| services/system/msc_master_ownership.py | `26055814070e978512000929ece40edbcb7ca4b8` |
| server_integrated.py | `9974a16ab60a241c6eb58753c260f5a80004aa72` |
| server.py | `496cf48dabbf7234a88f02d12462665d04e05434` |

Corrected SQLite diagnostic module `e03abf3da218be9e64641b5c9456c3e8459b242a`; new fixture `1846f82d1346bc9e6631349545431cc964f5f894`.
