# Additional open evidence and blockers

Source revision `dd6b27737d76ff595b8ec5a594ae86164de7c750`. Dispositions are carried forward for review only; no blocked work is declared resolved.

| Item | Current disposition | Evidence / prerequisite |
|---|---|---|
| Transaction 00 — operational baseline | Synchronization complete; live baseline measurements, backup drill and operational acceptance outstanding. | [Canonical ledger](https://github.com/Thorthedefender/Master-System/blob/dd6b27737d76ff595b8ec5a594ae86164de7c750/docs/planning/pr37/README.md); owner-reported PR36 deployment is not a new host witness. |
| PR37-149 — browser evidence | Partial, browser/download deferred by owner. | [Decision timeline](https://github.com/Thorthedefender/Master-System/blob/dd6b27737d76ff595b8ec5a594ae86164de7c750/docs/architecture/pr37-decision-timeline.md); prior 30 isolated checks do not replace browser or native evidence; no retry of deferred download. |
| PR37-161–163 — held separate follow-up repairs | Partial, local follow-up drafts remain unpublished; broad regression held. | [Blocker register](https://github.com/Thorthedefender/Master-System/blob/dd6b27737d76ff595b8ec5a594ae86164de7c750/docs/planning/pr37/BLOCKER_REGISTER.md); appropriate independent scope review and evidence required; do not repeat or bypass the held operation. |
| Current-revision full integration | Unverified. Historical 8,546 passes and one skip at `4d5046cf09d257134be93708045e08642dbc7ce3` not current. | [Historical local validation](https://github.com/Thorthedefender/Master-System/blob/dd6b27737d76ff595b8ec5a594ae86164de7c750/docs/planning/pr37/LOCAL_VALIDATION_2026-12-23.md); independently scoped revision-specific evidence required. |
| Historical database/migration and rollback continuity | Outstanding source limitations remain attached to submitted transactions. | [Legacy migration checkpoint](https://github.com/Thorthedefender/Master-System/blob/dd6b27737d76ff595b8ec5a594ae86164de7c750/docs/planning/pr37/LOCAL_LEASE_MIGRATION_PREFLIGHT_2026-12-25.md) and original per-workstream criteria. No live migration or prior-state reconciliation claim. |
| Actual browser, native/physical devices and live host verification | Unverified on current revision. | Prior isolated checks and historical device notes are not current end-to-end witnesses. Owner-controlled acceptance and release prerequisites remain. |
| First open and dependent objectives | PR37-185 through PR37-500 are OPEN. All prerequisites retained. | [Complete inventory](UNFINISHED_DELIVERABLES.md) and original workstream scope. No new implementation from this draft. |
| Product acceptance, deployment and later PRs | Outstanding; no production authorization. | [Blocker register](https://github.com/Thorthedefender/Master-System/blob/dd6b27737d76ff595b8ec5a594ae86164de7c750/docs/planning/pr37/BLOCKER_REGISTER.md). PR38–42 remain separate existing drafts. A draft scope handoff does not authorize merge, CI or deployment. |

## Post-checkpoint CI observation — December 26, 2026

Following the owner-approved publication of source `dd6b27737d76ff595b8ec5a594ae86164de7c750`, two automatic pull-request runs appeared after the initial empty-run check: [Android Control Center build #51960779550](https://github.com/Thorthedefender/Master-System/actions/runs/51960779550) succeeded; [Ingest Node Tests #51960779553](https://github.com/Thorthedefender/Master-System/actions/runs/51960779553) failed in job `test`, step `Run ingest and Control Center tests`. Owner-reported exact error: `Error: Process completed with exit code 1.` This generic exit status confirms failure but does not identify its root cause. **Observed root cause:** the sole failing test in the 720-test group was `tests.test_navigation_contract.CanonicalNavigationContractTests.test_navigation_has_safe_back_recovery`, at `tests/test_navigation_contract.py:111`. Its static assertion requires the literal `location.assign(target)`. The earlier navigation storage recovery fix (`36b4dfc07dd39b4777d2b0dcafe006e9531b6b0b`) changed that call to `location.assign(saveHistory(items)?target:'/master/dashboard')` so a failed storage write falls back to the dashboard. The unchanged older assertion rejects the new expression; the log reports one failure, not a demonstrated browser navigation malfunction. The preceding groups reported 278 tests (one skipped) and 19 tests passing. The affected implementation and evidence must remain intact; the outstanding repair is to reconcile the obsolete static assertion with the intended storage-failure-safe behavior and independently validate it, without weakening that fallback. Current integration acceptance remains pending. No manual dispatch, rerun or deployment was performed. This observation does not change the pinned transaction ledger statuses or imply broader acceptance. PR51's initial documentation-only creation showed no workflow runs.

The automatic main Ingest Node Tests run [51963298789](https://github.com/Thorthedefender/Master-System/actions/runs/51963298789) on `3956215032997cd2d79ab5b1a5444a77c57fb964` later failed on the same single static navigation assertion in its 720-test group. The PR51 test repair remains separate; verify current PR51 CI before closing. Android and Unraid packaging passed; deployment workflow held.

## Evidence hygiene

The original PR body includes dated historical implementation counts, provisional limits, limitations, migrations and test gaps. Preserve it and the pinned detailed workstream source rather than duplicating stale counts. Treat historical limitations as unresolved until current evidence establishes closure; evidence may be inherited only when its applicable input revision and result are independently established.

The latest notification inbox commit `dd6b27737d76ff595b8ec5a594ae86164de7c750` passed 14 isolated fixture checks and syntax/control-ID checks, with no actual network, browser or production acceptance. Keep that evidence with the original PR. It does not promote numbered transaction status.

Any follow-up work requires a distinct justified scope, evidence, dependencies and appropriate owner gates. Track any new blocker and retain the original unfinished item. Separate implementation, verification, and owner acceptance. Do not reinterpret this inventory as authorization for activities that require additional approval or review.

## Follow-up batch 1 — navigation contract repair (December 26, 2026)

The source merge of PR37 into main at `3956215032997cd2d79ab5b1a5444a77c57fb964` was owner-directed with automatic deployment held; this is not release acceptance. The first PR51 repair is the failed navigation test above. The revised static assertion enforces the intentional conditional history persistence / Dashboard fallback, rather than the old unconditional assignment. No production JavaScript, service, permission, or workflow changed. The existing isolated Node VM fixture was extended with a write failure after initial success and with successful keyboard Back; eight of eight passed. The exact original failing Python assertion was reproduced without importing the server runtime, the revised assertion passed on the exact source, and two adverse fixture variants (unconditional assignment; wrong fallback destination) were rejected. Full CI / current integration and actual browser verification remain pending; no numbered transaction has been accepted or promoted.

## Batch-01 hosted CI result (December 26, 2026)

Owner-approved automatic PR51 Ingest Node Tests [run #51965287762](https://github.com/Thorthedefender/Master-System/actions/runs/51965287762) passed on exact `10eefe9c2598c5fb362c72dab4b79ba0ff185f0b` (attempt 1). The job logs report 1,022 passed, one skipped and no failures; the former navigation test passed. The old main merge still has the recorded failed run and no production acceptance. This fixes the observed CI failure on the follow-up, not outstanding broader validation. Auto-deployment remains disabled; no rerun or deployment.

See [validation batch 02](VALIDATION_BATCH_02.md) for 49 additional local fixture passes across 17 original IDs.


## PR37-479 — partial notification polling repair

[Repair batch 03](REPAIR_BATCH_03.md) reproduces and fixes overlapping background notification reads, hidden-tab polling and outstanding-companion gating. All 19 isolated tests pass; the pinned OPEN status stays unchanged. Server revision-aware conditional refresh/cache and measured real-browser/server workload remain outstanding. CI is temporarily paused by owner direction; no production change or release approval.


## Audit chronology (related to PR37-449)

[Repair batch 04](REPAIR_BATCH_04.md) corrects sorting of explicitly zoned timestamps and clearly marks unavailable chronology. Actual operator accountability, access separation, linked receipts and cross-surface acceptance remain pending; the pinned ledger is unchanged.
