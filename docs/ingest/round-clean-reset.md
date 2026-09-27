# Round-scoped ingest clean reset

This maintenance procedure exists for the current MSC development round so the
ingest pipeline can be validated from a known-clean baseline.

It is deliberately **not** exposed as a normal owner UI action.

## What it resets

The reset removes:

- ingest jobs, artifacts, audit rows, review decisions and delivery attempts by
  deleting the ingest-owned SQLite database;
- ingest staging, source archive, temporary upload and folder-batch state;
- the older standalone ingest staging mount if data exists there;
- Learning Fabric sources whose `source_kind` is `ingest_artifact`, plus only
  the observations/reviews/person links derived from those sources;
- ingest notification dedupe markers;
- non-authoritative receipt-sandbox receipts, unless explicitly preserved.

It does **not** remove:

- the watched drop source directory;
- Human Identity;
- Memory Fabric;
- World Model;
- Medical;
- Generators;
- Migration state;
- manually registered or non-ingest Learning Fabric sources;
- Secure Connector device/enrollment state;
- update/deployment state.

## Preview

From `deploy/unraid`:

```bash
./ingest-reset.sh
```

Preview mode makes no changes. It reports current ingest, Learning-derived and
receipt-sandbox counts.

## Apply

The destructive path requires an explicit confirmation token:

```bash
./ingest-reset.sh --apply --confirm RESET-INGEST
```

The wrapper stops Master, Ingest and the receipt sandbox before touching their
SQLite files, runs the reset, restarts the services and waits for health.

Before deletion it writes a backup under:

```text
${MSC_DATA_ROOT}/round-backups/ingest-reset-<UTC timestamp>/
```

The default backup includes:

- ingest SQLite;
- Learning Fabric SQLite;
- receipt-sandbox SQLite;
- pre-reset count snapshot;
- staged/source-archive/folder-batch file inventories;
- reset result.

It intentionally does not duplicate all staged/source payload bytes unless
requested, because a large dirty ingest may itself consume substantial storage.

To also copy current payload bytes:

```bash
./ingest-reset.sh --apply --confirm RESET-INGEST --backup-payload
```

To leave receipt-sandbox history intact:

```bash
./ingest-reset.sh --apply --confirm RESET-INGEST --keep-receipt-sandbox
```

## Clean-baseline acceptance sequence

After the reset:

1. Confirm Master, Ingest and receipt sandbox are healthy.
2. Confirm the ingest queue reports zero jobs/artifacts/review items.
3. Confirm Learning Fabric no longer contains old `ingest_artifact` sources,
   while unrelated Learning sources remain.
4. Confirm receipt-sandbox count is zero unless it was explicitly preserved.
5. Ingest the real Learning Thor corpus as the large ZIP.
6. Repeat using the folder-selection path.
7. Verify:
   - `source_project == Learning Thor`;
   - manifest SHA/size verification passes;
   - only genuinely ambiguous artifacts require review;
   - deterministic artifacts auto-approve;
   - configured adapters accept handoff;
   - every successful handoff records a receipt;
   - delivered artifacts leave the pending-ready queue;
   - Learning Fabric receives provenance;
   - counts reconcile across source, artifacts, delivery attempts and receipts.

After the Learning Thor run completes, the read-only cross-store acceptance
check is:

```bash
./ingest-acceptance.sh
```

It fails nonzero unless the latest `Learning Thor` job is approved, has zero
review/quarantine artifacts, has no blocked/failed handoffs, reports
`handoff.status=DELIVERED`, has a receipt for every delivered artifact, and
has one Learning provenance source for every artifact.

A different project name can be checked explicitly:

```bash
./ingest-acceptance.sh "Project Name"
```

The reset is successful only if the rebuilt pipeline behaves correctly from a
clean state. Repeatedly resetting around a reproducible ingest defect is not a
substitute for fixing that defect.
