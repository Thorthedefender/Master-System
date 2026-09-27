# Massive ingest workflow

MSC treats large ingest as an owner-triggered, provenance-preserving operation.

## Intake modes

MSC supports three intake shapes that must converge on the same `process_source` pipeline:

1. **Watched drop** on Tower/LAN.
2. **Standalone browser upload** streamed end to end.
3. **Browser folder upload** staged as one coherent folder batch, then finalized as a deterministic server-side ZIP.

Folder selection is not treated as hundreds of unrelated uploads. The batch preserves relative paths and package-wide manifests so a curated project such as Learning Thor keeps its project identity, trusted SHA declarations, artifact classes, related-person provenance, and canonical reference mappings.

## Default watched-drop behavior

The Unraid profile defaults to:

```text
MSC_INGEST_AUTO_SCAN=false
```

Putting a file in the drop directory does **not** automatically start staging. This gives the owner time to run a non-destructive preflight first.

The normal watched drop is:

```text
/mnt/user/msc/drop
```

## Preflight

In the Ingest Control Center, press **Preflight drop**.

API equivalent:

```text
GET /api/ingest/preflight
GET /api/ingest/preflight?source=<top-level-filename>
```

Preflight checks, without staging:

- source size and settle age;
- ZIP member count;
- total uncompressed ZIP size;
- largest ZIP member;
- encrypted members;
- symlink members;
- unsafe/path-traversal member names;
- ingest manifest presence and parseability;
- extension and modality counts;
- configured per-file/member/archive limits;
- free space under ingest data storage;
- estimated staging + source-archive storage requirement with safety margin.

Preflight explicitly performs no full-source hash, archive extraction, staging write, ingest database mutation, or downstream authoritative write.

## Current Unraid limits

The release profile exposes host-local limits such as:

```dotenv
MASTER_INGEST_UPLOAD_MAX_BODY=8589934592
MSC_INGEST_MAX_UPLOAD_BYTES=8589934592
MSC_INGEST_MAX_FILE_BYTES=8589934592
MSC_INGEST_MAX_ARCHIVE_MEMBERS=50000
MSC_INGEST_MAX_UNPACKED_BYTES=137438953472
MSC_INGEST_PREFLIGHT_STORAGE_MARGIN=1.10
MSC_INGEST_FOLDER_BATCH_TTL_SECONDS=86400
```

These are safety ceilings, not targets. Raise a limit only after reviewing source size, member count, expected unpacked size, and available storage.

## Explicit watched-drop scan

After preflight is acceptable, press **Scan drop**.

The Control Center starts large scans asynchronously:

```text
POST /api/ingest/scan
GET /api/ingest/scan-tasks/<task-id>
```

`process_source` repeats safety checks before hashing or staging. A source that becomes unsafe or no longer fits available storage fails before a new ingest job is created.

When an asynchronous scan completes, Master projects the processed jobs into Learning Fabric automatically. Manual **Sync ingest provenance** remains a recovery/backfill tool rather than a normal requirement.

## Browser standalone upload

Standalone browser files stream through Secure Connector -> Master -> Ingest:

```text
POST /api/ingest/upload?filename=<name>&relative_path=<path>
Content-Type: application/octet-stream
```

The request path is streamed instead of buffering the entire source in RAM.

## Browser folder upload

Folder uploads use a transaction-like lifecycle:

```text
POST /api/ingest/folder-batches/start
POST /api/ingest/upload?...&batch_id=<folder-batch-id>
POST /api/ingest/folder-batches/<folder-batch-id>/finalize
POST /api/ingest/folder-batches/<folder-batch-id>/abort
```

Finalization:

1. verifies expected file count and total bytes;
2. checks free storage **before** duplicating the folder into a temporary archive;
3. creates a deterministic ZIP with relative paths preserved;
4. sends that ZIP through the normal manifest-aware ingest pipeline;
5. preserves the source archive and provenance;
6. removes the temporary folder batch only after successful processing.

A failed finalization keeps the batch available for retry. Abandoned batches are garbage-collected after the configured stale-batch TTL (24 hours by default).

## ZIP behavior

ZIP is a preferred single-container format for a large mixed ingest because MSC can inspect the central directory before extracting members.

Safety behavior:

- absolute paths and `..` traversal are rejected;
- encrypted members require an explicit temporary decryption secret;
- symlink members are reported and skipped;
- members above the configured per-file limit block the source;
- archives above configured member or total-unpacked limits block the source;
- insufficient storage blocks the source;
- the original ZIP is preserved in the ingest source archive after successful staging.

## Reconciliation after a corrected re-ingest

A trusted package may arrive after the same bytes were previously ingested without package context.

For identical SHA-256 content, the trusted package may supersede only older unresolved `REVIEW_REQUIRED` / `QUARANTINE` artifacts. The old artifact and parent job become terminal `SUPERSEDED`, the trusted replacement records supersession lineage, and stale review pressure leaves the active queue.

This reconciliation also propagates into Learning Fabric:

- superseded/rejected ingest sources remain visible for provenance;
- retired sources are excluded from approved retrieval context;
- new observations cannot be attached to retired sources;
- trusted replacement lineage retires prior Learning source refs.

Successful delivery receipts likewise remove the exact approval decision from the pending-ready handoff queue while preserving approval and receipt history.

## Cross-fabric completion hooks

All supported intake modes converge on the same surrounding behavior:

```text
source intake
  -> preflight / storage gates
  -> process_source
  -> hash + dedupe
  -> manifest-aware classification
  -> staging / auto-resolution
  -> Learning Fabric provenance projection
  -> review/quarantine notification when needed
  -> approved handoff
  -> destination receipt
```

Ingest never invents semantic Learning observations merely because a source was registered.

## Clean-room reset requirement for this development round

This round includes a controlled ingest-state reset because the existing runtime dataset has produced inconsistent review/downstream behavior.

The reset must be **scoped to ingest-owned and ingest-derived state** and must not indiscriminately delete unrelated authoritative MSC databases.

Required sequence:

1. stop ingest writes;
2. create a timestamped backup/snapshot of ingest databases, source archives, staging metadata, and reset-relevant Learning provenance;
3. verify the backup inventory;
4. clear ingest jobs/artifacts/events/receipts/staging/temporary upload state according to the reset plan;
5. retire or rebuild only Learning Fabric source records derived from the wiped ingest artifacts;
6. initialize the current schema cleanly;
7. re-ingest the real Learning Thor corpus;
8. reconcile source/member/artifact/job/downstream receipt counts;
9. treat any unexpected `REVIEW_REQUIRED`, quarantine, missing provenance, or missing downstream handoff as a pipeline defect before adding more data.

The old state is preserved as a backup for forensic comparison; the clean runtime is not expected to inherit broken queue state.

## Acceptance target

The Learning Thor full corpus must be ingestible as either a large ZIP or a selected folder and produce the same trusted project routing. Only genuinely ambiguous/problematic artifacts should require owner review.

The ingest acceptance report should reconcile:

- source bytes;
- archive members;
- manifest-declared files;
- staged/approved/superseded/rejected artifacts;
- Learning Fabric source registrations;
- pending handoffs;
- delivery receipts;
- failures and quarantine reasons.

No artifact should disappear silently between intake and downstream receipt.
