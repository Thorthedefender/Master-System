# PR36 review controls (031–035)

New API is disabled by default. Service owner must provision a secret `MSC_INGEST_BATCH_REVIEW_TOKEN` (at least 32 characters, never committed) and an explicit comma-separated `MSC_INGEST_BATCH_REVIEW_JOB_IDS`. Supply Authorization: Bearer <owner token> over a trusted private transport or TLS. A body actor is not authentication. No new credentials or host configuration are provisioned by this PR.

- POST /api/ingest/review-batch/preview — body: {"job_id":"job-id","items":[{"artifact_id":"artifact-id","action":"APPROVE"}]}. Read-only; returns counts, exclusion reasons, and expected revision.
- POST /api/ingest/review-batch/commit — same explicit job and item IDs/actions, each with confirm:true, expected_revision (from preview), idempotency_key (unique request key). Every item is rechecked under its own SQLite write transaction; a batch may partially succeed. No direct downstream dispatch.
- GET /api/ingest/review-queue?job_id=job-id&limit=50&cursor=... — omit cursor for first page; use returned next_cursor. Stable created_at/id order for unchanged inventory; not a cross-page live snapshot.

Protected domains, quarantine, missing versioned evidence, previous decisions and ambiguous approval routes require individual review. Initial batch approvals are deliberately restricted to resolved non-person archive destinations with structural evidence. Single decision endpoints optionally support expected_revision and idempotency_key; older callers can omit these. The legacy compound review-update endpoint is not made atomic by this batch.

Additive SQLite objects: ingest_review_revision, ingest_review_request, three revision triggers, and idx_ingest_review_cursor. No historical revision backfill; untouched historical rows use revision zero. Review decision, audit, projection generation and idempotency receipt commit together. Existing host credentials and policies remain untouched; verify startup, downgrade compatibility, contention and projection behavior before deployment.
