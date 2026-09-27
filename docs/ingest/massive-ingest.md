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
MSC_INGEST_MAX_FILE_BYTES=536870912
MSC_INGEST_MAX_ARCHIVE_MEMBERS=5000
MSC_INGEST_MAX_UNPACKED_BYTES=2147483648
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
- encrypted members are rejected;
- symlink members are reported and skipped;
- members over the configured per-file limit block the source;
- archives above the configured member or total-unpacked limit block the source;
- the source ZIP itself is preserved in the ingest source archive after successful staging.

## Browser upload versus watched drop

Browser ingest now uses a dedicated streamed path rather than the ordinary buffered proxy limit. The Unraid/runtime defaults are aligned at 8 GiB per file:

```dotenv
MASTER_INGEST_UPLOAD_MAX_BODY=8589934592
MSC_CONNECTOR_MAX_UPLOAD_BODY=8589934592
MSC_INGEST_MAX_UPLOAD_BYTES=8589934592
```

`MASTER_INGEST_PROXY_MAX_BODY` remains the smaller limit for ordinary non-upload mutations. Large uploads still pass ingest preflight and archive safety limits; the watched drop remains the preferred path for extremely large local corpora because it avoids HTTP transport entirely and can be preflighted before an explicit owner-triggered scan.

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
