# Clean ingest reset

Use this workflow only when the ingest runtime state is no longer trustworthy enough to repair in place.

The reset is intentionally scoped to ingest-owned state and ingest-derived Learning Fabric provenance. It does **not** wipe Human Identity, Medical, Generator, Migration, Connector/device identity, update state, or the watched ingest drop.

## Dry run

From `deploy/unraid`:

```bash
./reset-ingest.sh
```

The default invocation is read-only. It prints:

- ingest data/staging paths that would be quarantined;
- current byte counts;
- receipt-sandbox state that would be reset;
- the count of Learning Fabric sources, observations, reviews, and person links derived from `source_kind='ingest_artifact'`;
- authoritative state that is explicitly preserved.

No database or filesystem state is changed.

## Apply

The destructive path requires both an apply switch and the literal confirmation phrase:

```bash
./reset-ingest.sh --apply --confirm RESET-INGEST
```

The wrapper performs these steps:

1. Runs the normal full MSC backup first.
2. Stops Secure Connector, Master, Ingest, and receipt sandbox so SQLite state is quiescent.
3. Moves the complete ingest data tree into a timestamped reset quarantine.
4. Moves any legacy unused `ingest/staging` tree into the same quarantine.
5. Moves the non-authoritative receipt sandbox state into quarantine.
6. Creates a SQLite backup of `learning-fabric.sqlite3`.
7. Deletes only Learning rows whose source is `source_kind='ingest_artifact'`, including their dependent observations, reviews, and source-person links.
8. Recreates empty ingest and receipt-sandbox runtime roots with the service UIDs expected by Unraid.
9. Restarts the core stack.
10. Runs the Unraid readiness check.

The watched drop is never modified.

## Quarantine

Reset state is preserved under:

```text
${MSC_INGEST_RESET_QUARANTINE_ROOT:-${MSC_DATA_ROOT}/reset-quarantine/ingest}/<UTC timestamp>/
```

The directory includes a `reset-manifest.json` describing exactly what moved and what Learning Fabric rows were purged.

The full pre-reset MSC backup remains under the normal `MSC_BACKUP_ROOT` as an additional recovery layer.

## Fresh-ingest acceptance gate

After reset, do not treat a successful upload alone as completion.

For the Learning Thor acceptance corpus verify all of the following:

1. Ingest database starts empty and healthy.
2. Source package is attributed to `Learning Thor`.
3. Manifest file count, size, and SHA-256 checks reconcile.
4. Only genuinely ambiguous artifacts enter review.
5. Trusted artifacts automatically resolve as expected.
6. Learning Fabric receives ingest provenance automatically.
7. Superseded/retired sources cannot contribute retrieval context.
8. Approved handoffs appear in the ready queue once.
9. Successful delivery produces receipts and removes items from pending-ready.
10. Job/artifact/delivery totals reconcile end to end.

The reset is a recovery operation, not a substitute for fixing an ingest defect. If the clean corpus still stalls, the pipeline must be repaired before proceeding with downstream feature work.
