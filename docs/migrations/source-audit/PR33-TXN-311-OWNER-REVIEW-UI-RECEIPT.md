# Transaction 311 — owner adapter result/retry/coverage UI closeout

Disposition: OWNER_REVIEW_UI_IMPLEMENTED / REPOSITORY_REGRESSION_VERIFIED. Tested executable baseline `ed8b99f2dd8d5552f1b24bd8a1fb51b04bb14415`; [run #21](https://github.com/Thorthedefender/Master-System/actions/runs/49684339825).

Original requirement: show unit/adapter, destination, writes, failure reason, coverage state, retry and reroute without JSON editing.

| Requirement | Repository evidence |
| --- | --- |
| Unit and adapter | `apps/master-system/web/assets/migrations.js` links to job-scoped reviewer; `ingest.js` selects exact job/artifact and scopes promotion and delivery history. |
| Destination and writes | Artifact inspector exposes effective destination and native projection ledger; handoff inspector exposes effective route and configured adapter; delivery history exposes recorded status and links to receipt identity. This is recorded result visibility, not an independent audit of production write contents. |
| Failure and coverage | Native projection completion/individual status, failure reason where returned, escaped delivery errors, and explicit unavailable history. Job-scoped reconciliation counters and blockers. |
| Retry and reroute | Existing guided routing form posts review-update and refreshes exact artifact; configured handoff dispatch supports retry; immutable/blocked authority paths remain protected. No JSON editing required. |

Run #21 top-level job 153041625822 passed `test_scoped_navigation_and_readback` (14 mocked UI assertions). Ingest job 153041626200 passed `test_http_reroute_approve_and_ready_envelope`, `test_review_update_can_route_to_activated_system_and_fix_project_type`, `test_dispatch_requires_receipt_and_is_idempotent_after_success`, `test_previously_auto_approved_artifact_retries_delivery_without_new_decision`, `test_coverage_is_scoped_to_requested_artifact_ids`, `test_learning_failure_is_visible_and_core_projection_is_not_complete`, and `test_success_without_receipt_is_recorded_as_failure`. These are complementary UI and backend checks, not a single live browser integration test.

Close original repository UI deliverable only. No live Unraid or original-corpus run performed; no source/native parity or release acceptance asserted. 297–310 and 312–316 remain open. No CI gate changed.
