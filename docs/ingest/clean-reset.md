# Clean ingest reset

Use this workflow only when the ingest runtime state is no longer trustworthy enough to repair in place.

The reset is intentionally scoped to ingest-owned state and state derived from that ingest. It does **not** wipe canonical Human Identity people/aliases/assertions, Medical, Generator, Migration, Connector/device identity, unrelated Memory/Learning records, update state, or the watched ingest drop. Ingest-derived Human Identity mentions are selectively removed because they can be rebuilt from the clean corpus.

## Runtime requirements

The Unraid wrapper runs the reset helper with the Master container's Python. **Host Python is not required.** The host needs Docker, Docker Compose, the checked-out MSC repository, and access to the configured MSC data/backup roots.

The current repository is mounted read-only into the one-shot helper container so the reset executes the helper from the exact checked-out round code rather than relying on an older prebuilt image copy.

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
- the count of provenance memories, links, and memory events derived from ingest artifacts;
- the count of Learning training candidates/reviews derived from ingest artifacts;
- the count of Human Identity mentions/events derived from ingest artifacts;
- native projection and System Registry databases that will be quarantined;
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
8. Creates a SQLite backup of `memory-fabric.sqlite3` and deletes only provenance memories whose `source_kind='ingest_artifact'`, plus their direct links/events.
9. Creates a SQLite backup of `human-identity.sqlite3` and deletes only person mentions whose `source_kind='ingest_artifact'`, preserving canonical people, aliases, assertions, and relationships.
10. Quarantines the native ingest projection ledger so a clean re-ingest cannot inherit stale destination states.
11. Quarantines the ingest-derived System / Engine Registry so definitions are rebuilt and re-reviewed from the clean corpus.
12. Recreates empty ingest and receipt-sandbox runtime roots with the service UIDs expected by Unraid.
13. Restarts the core stack.
14. Runs the Unraid readiness check.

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
6. Evidence, Learning source registration, and provenance Memory all complete natively without requiring an external adapter.
7. Parsed structural/system candidates appear as pending owner review rather than silently becoming learned truth.
8. Ingest-discovered names either resolve through a unique exact Human Identity match/alias or remain explicit unresolved mentions.
9. Learning approval and training-dataset curation remain separate owner decisions; neither routing approval nor training curation silently executes model training.
10. Approved system-definition candidates persist in the System / Engine Registry with source project/path/SHA and safe parsed structure.
11. Superseded/retired sources cannot contribute Learning or Memory retrieval context.
12. Approved handoffs appear in the external-ready queue only when external delivery is relevant.
13. Successful delivery produces receipts and removes the exact delivered envelope from pending-ready.
14. `GET /api/native-ingest/acceptance` reports no missing/failed core native projections and reconciles the intake counts end to end.

## Private Learning Thor corpus preflight

Before the destructive reset, validate the real private ZIP non-destructively:

```bash
./learning-thor-corpus-preflight.sh /path/to/MSC_Learning_Thor_Full_Ingest_2026-09-23.zip
```

The wrapper mounts the ZIP and checked-out repository read-only into a one-shot Master container and runs the private golden-corpus parser/routing regression. It does not mutate MSC runtime data and does not replace the post-reset cross-store acceptance.

## Cross-store acceptance command

After the final owner reviews for the clean Learning Thor run:

\`\`\`bash
./ingest-acceptance.sh "Learning Thor"
\`\`\`

This check is native-first. It reads the latest Learning Thor ingest job plus the
Master-owned native projection, Learning, and Memory databases. It fails if an
artifact is missing native Evidence, a registered Learning source, or active
provenance Memory.

An unconfigured optional external adapter is reported as attention, not as a
native failure. For a test where external delivery was intentionally configured,
use:

\`\`\`bash
./ingest-acceptance.sh --project "Learning Thor" --require-external --require-receipts
\`\`\`

Any external attempt that claims \`DELIVERED\` must have a receipt id even when
external delivery is not required for native completion.

The reset is a recovery operation, not a substitute for fixing an ingest defect. If the clean corpus still stalls, the pipeline must be repaired before proceeding with downstream feature work.
