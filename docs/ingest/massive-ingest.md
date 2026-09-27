# Massive ingest workflow

MSC treats a large watched-drop ingest as an owner-triggered operation.

## Default behavior

The Unraid profile now defaults to:

```text
MSC_INGEST_AUTO_SCAN=false
```

Putting a file in the drop directory does **not** automatically start staging. This gives the owner time to run a non-destructive preflight first.

The normal watched drop remains:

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

Preflight reports explicitly that it did not:

- hash the entire source;
- extract the archive;
- write staged artifacts;
- create ingest database rows;
- perform downstream or authoritative writes.

## Default safety limits

```dotenv
MSC_INGEST_MAX_FILE_BYTES=8589934592
MSC_INGEST_MAX_ARCHIVE_MEMBERS=50000
MSC_INGEST_MAX_UNPACKED_BYTES=137438953472
MSC_INGEST_PREFLIGHT_STORAGE_MARGIN=1.10
```

These are configurable host-local values, not hard-coded assumptions about the eventual ingest.

If a real ingest exceeds one of these limits, change only the specific limit after reviewing the preflight report and available storage. Do not raise limits merely to make a red preflight turn green.

## Explicit scan

After preflight is acceptable, press **Scan drop**.

API equivalent:

```text
POST /api/ingest/scan
```

Before hashing or staging each source, `process_source` repeats the preflight checks. A source that has become unsafe or no longer fits available storage fails before a new ingest job is created.

## ZIP behavior

ZIP is the preferred single-container format for a very large mixed ingest because MSC can inspect the central directory before extracting members.

Safety behavior:

- absolute paths and `..` traversal are rejected;
- encrypted members require an explicit temporary in-memory passphrase;
- symlink members are reported and skipped;
- members over the configured per-file limit block the source;
- archives above the configured member or total-unpacked limit block the source;
- the source ZIP itself is preserved in the ingest source archive after successful staging.

## Browser upload, folder selection, and watched drop

The current Unraid profile supports streamed browser uploads up to the separate
upload limit:

```dotenv
MSC_INGEST_MAX_UPLOAD_BYTES=8589934592
MASTER_INGEST_UPLOAD_MAX_BODY=8589934592
MSC_CONNECTOR_MAX_UPLOAD_BODY=8589934592
```

Large uploads are streamed end-to-end rather than buffered as one in-memory
request.

Folder selection is handled as one coherent ingest transaction. MSC starts a
folder batch, streams each relative-path member into ingest-owned temporary
storage, verifies the expected file/byte count, checks free storage, assembles
a deterministic server-side ZIP, then passes that container through the same
manifest-aware `process_source` path used by normal ZIP ingest.

Abandoned folder batches are removed after the configured retry window
(default 24 hours). Failed finalization remains available during that window so
the owner can correct storage/configuration and retry.

Watched drop remains the preferred path when the source already exists on the
Tower/LAN or when avoiding a browser transfer is desirable.

## After staging

Preflight and scan do not make extracted content authoritative.

Staged artifacts still pass through:

```text
source preservation
  -> hash / dedupe
  -> classification
  -> modality metadata
  -> explicit review where required
  -> approved handoff
  -> destination receipt
```

Image/audio/video semantic model work remains visibly pending until an actual extraction worker produces reviewable Learning Fabric observations.


## Clean reset during this development round

If existing ingest state is known-bad, use the controlled round reset rather
than manually deleting individual SQLite rows or staging directories.

See:

```text
docs/ingest/round-clean-reset.md
deploy/unraid/ingest-reset.sh
```

Preview first:

```bash
./ingest-reset.sh
```

Apply only with the explicit confirmation token:

```bash
./ingest-reset.sh --apply --confirm RESET-INGEST
```
