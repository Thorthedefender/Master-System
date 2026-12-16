# PR36 review controls (031–035)

New API is disabled by default. Service owner must provision a secret `MSC_INGEST_BATCH_REVIEW_TOKEN` (at least 32 characters, never committed) and an explicit comma-separated `MSC_INGEST_BATCH_REVIEW_JOB_IDS`. Supply Authorization: Bearer <owner token> over a trusted private transport or TLS. A body actor is not authentication. No new credentials or host configuration are provisioned by this PR.

- POST /api/ingest/review-batch/preview — body: {"job_id":"job-id","items":[{"artifact_id":"artifact-id","action":"APPROVE"}]}. Read-only; returns counts, exclusion reasons, and expected revision.
- POST /api/ingest/review-batch/commit — same explicit job and item IDs/actions, each with confirm:true, expected_revision (from preview), idempotency_key (unique request key). Every item is rechecked under its own SQLite write transaction; a batch may partially succeed. No direct downstream dispatch.
- GET /api/ingest/review-queue?job_id=job-id&limit=50&cursor=... — omit cursor for first page; use returned next_cursor. Stable created_at/id order for unchanged inventory; not a cross-page live snapshot.

Protected domains, quarantine, missing versioned evidence, previous decisions and ambiguous approval routes require individual review. Initial batch approvals are deliberately restricted to resolved non-person archive destinations with structural evidence. Single decision endpoints optionally support expected_revision and idempotency_key; older callers can omit these. The legacy compound review-update endpoint is not made atomic by this batch.

Additive SQLite objects: ingest_review_revision, ingest_review_request, three revision triggers, and idx_ingest_review_cursor. No historical revision backfill; untouched historical rows use revision zero. Review decision, audit, projection generation and idempotency receipt commit together. Existing host credentials and policies remain untouched; verify startup, downgrade compatibility, contention and projection behavior before deployment.

## 036–040 additions

GET review-queue now accepts status (active, REVIEW_REQUIRED, QUARANTINE), domain, reason, min_age_seconds, max_age_seconds, q (literal ID/path), sort (oldest or priority), detail (true/false). matched_total excludes cursor restriction. Age uses creation timestamp, not queue-entry timestamp. Cursor v1.1 binds filters/detail, fixes age reference and rejects old cursors. Priority changes during traversal can reorder rows; no multi-page snapshot guarantee.

POST /api/ingest/review-priority with job_id, artifact_id, priority (0–3), expected_revision, confirm:true. POST /api/ingest/guided-reroute/preview with job_id, artifact_id, destination, optional person_ref; commit to /api/ingest/guided-reroute/commit with same fields plus expected_revision, idempotency_key, confirm:true. POST /api/ingest/reconsider with job_id, artifact_id, note, expected_revision, idempotency_key, confirm:true. All use existing disabled-by-default owner bearer/job scope. Reconsideration appends a linked decision and returns artifact to quarantine; does not certify source bytes, approve or dispatch. One new additive ingest_review_priority table; verify upgrade before deployment.

## 041–045 additions

GET /api/ingest/review-queue/export?job_id=... returns aggregate counts only. POST /api/ingest/review-notification with job_id, artifact_id, confirm:true creates or retrieves a durable in-app notice once per unresolved state/UTC day. Both use existing scoped owner credential. No outbound transport. Successful decision, priority and notification audit entries include version, actor, outcome and revision. Legacy audit rows remain unchanged.

## 046–050 additions

Startup legacy reconciliation now uses a durable checkpoint that advances only after a job's reconciliation completes. A new pass starts only after the previous pass completed; incomplete passes resume. Replay never invokes a review decision. The dashboard separates active and historical counters. Audit 1.6 adds an observed active-review resolution approval rate; old audit entries without prior state remain unknown. See workstream-01-acceptance.md for unexecuted load harness and acceptance gates.

Isolated load probe and dashboard fixture evidence is recorded in workstream-01-acceptance.md; reason filtering remains a performance optimization target. No host performance certification.

## 061–070 recovery extensions

POST /api/ingest/folder-batches/chunk?batch_id=...&relative_path=...&offset=...&total_bytes=... takes at most 8 MiB raw bytes and X-MSC-File-SHA256, X-MSC-Prefix-SHA256, X-MSC-Chunk-SHA256 headers. Conflict returns committed offset/prefix; replay never appends duplicate bytes. Folder session ID is the existing capability; standalone upload unchanged. Serialized in one service process, not multi-process coordination. Failed/finalizing folders retained, finalized receipt retained until expiry. POST /api/ingest/source-recovery/encoding (job_id, artifact_id, expected_revision, encoding, confirm:true) and /api/ingest/source-recovery/decrypt (job_id, source, passphrase, confirm:true) require existing scoped owner bearer token. Neither grants review approval. Decryption credentials are source-bound and expire in memory; already committed evidence is not automatically erased. Staging journal tracks unique partial, verification, rename intent, publication and DB commit; cleanup never deletes published or unowned files. Upgrade and fault testing required before deployment.

## 071–080 projection retry controls

The projection worker claims a durable job lease before sending, counts reservations against the persisted budget, and fences acknowledgement by generation and lease token. Automatic retries are limited to typed transient reasons; dispatched lease expiry/unknown delivery outcomes stop rather than resend. Pending requeues preserve budget/backoff; stopped and cancelled jobs require explicit recovery. GET /api/ingest/projection-retry/dead-letters?job_id=... returns stopped history. POST /api/ingest/projection-retry/cancel requires job_id, generation, operation_key and confirm:true; an already dispatched operation can complete. POST /api/ingest/projection-retry/preview requires job_id and generation; returns a checksum-verified bounded artifact snapshot token. POST /api/ingest/projection-retry/replay requires those fields, preview_token, operation_key and confirm:true. All require existing scoped owner bearer credential. Unknown/legacy/nontransient failures are not replayed until separately reconciled. The old job projection-retry reset path returns conflict. This is job-level projection, not remote exactly-once delivery. Four additive retry tables require startup/upgrade and integration tests.

071–080 safety refinement: gateway 502/503/504 responses remain typed but are not automatically retried until remote receipt reconciliation is available. The initial automatic allowlist is HTTP 429, refused connection and DNS failure. Cancellation blocks future sends and marks active workflow blocked; it cannot cancel a remote operation already dispatched. New test suite: tests/ingest/test_pr36_projection_retry.py (execution pending).
