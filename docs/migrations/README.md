# MSC Migration Center

MSC migrations are **owner-gated, source-preserving, and reversible by compensation**. The migration system exists to populate a clean runtime without silently treating old files, test fixtures, or inferred mappings as authoritative truth.

## Current flow

```text
legacy copy / export
        |
        v
/migration-sources  (read-only inside Master)
        |
        v
read-only discovery
        |
        v
explicit translation preview
        |
        v
MSC-IDENTITY-SEED-1.0
        |
        v
draft migration plan
        |
        v
owner approves exact bundle SHA-256
        |
        v
explicit apply
        |
        v
Human Identity store
```

Rollback is compensating rather than destructive:

```text
imported assertion -> review_state=outdated
imported person    -> status=archived
migration plan     -> rolled_back
source + target + review history remain auditable
```

## Source discovery

Unraid exposes a dedicated host source directory:

```text
MSC_MIGRATION_SOURCE_ROOT=/mnt/user/appdata/msc/migration-sources
```

Master sees that directory only as:

```text
/migration-sources:ro
```

Discovery supports candidate JSON, JSONL/NDJSON, SQLite, ZIP, CSV, text, and Markdown files. It does not import anything.

Discovery invariants:

- current MSC runtime database names are excluded;
- test/fixture/build trees are excluded;
- symlinks are not followed;
- SQLite inspection reads table/column schema only, not row data;
- ZIP archives are inventoried but never extracted;
- JSON content is parsed only under a configured size limit;
- large files can be inventoried without forcing a content hash;
- no discovery result becomes authoritative state.

API:

```text
GET /api/migrations/sources
```

Production access is owner-admin gated.

## Translation preview

Unknown legacy schemas are **not guessed**. An owner must explicitly name the source shape and fields.

Supported preview modes:

- `normalized_identity_bundle` — source is already `MSC-IDENTITY-SEED-1.0`;
- `json_people_list` — map a JSON array (or a named top-level array) into people;
- `sqlite_people_table` — map an explicit SQLite table and explicit columns into people.

Optional assertion mappings can turn named legacy fields into provenance-bearing Human Identity assertions.

Translation reads only the mapped SQLite columns and a bounded number of rows. Translation output is a normalized bundle preview plus its SHA-256; it creates no plan and performs no authoritative writes.

API:

```text
POST /api/migrations/translate
```

## Executable migration plans

MSC currently supports two executable migration plan types.

### Human Identity seed


```text
migration_type: identity_seed
bundle_schema: MSC-IDENTITY-SEED-1.0
```

Lifecycle:

1. Create a **draft** plan from a normalized bundle.
2. MSC stores the canonical bundle and SHA-256.
3. Owner approves that exact SHA-256.
4. Only an **approved** plan may apply.
5. Apply records every person/assertion target created.
6. Explicit person-ID collisions stop before new people are created.
7. Rollback archives/retire targets rather than deleting provenance.

APIs:

```text
GET  /api/migrations/state
GET  /api/migrations/plans/<plan_id>
POST /api/migrations/plans
POST /api/migrations/plans/<plan_id>/approve
POST /api/migrations/plans/<plan_id>/apply
POST /api/migrations/plans/<plan_id>/reconcile   # Learning Thor
POST /api/migrations/plans/<plan_id>/rollback    # identity_seed only
POST /api/migrations/plans/<plan_id>/cancel
```

## Learning Thor migration

A recognized Learning Thor full-ingest ZIP is now a first-class migration source.

Discovery only recognizes the package when the expected control files are present and the package summary declares a supported `MSC-LT-INGEST-*` version. Preview then reuses the trusted Ingest package parser rather than inventing a parallel interpretation.

The preview produces:

- `MSC-LEARNING-THOR-MIGRATION-1.0`;
- a canonical SHA-256 for the migration bundle;
- the trusted artifact inventory with declared SHA-256 and size;
- artifact class, source tier, era, domain, destination and person references;
- canonical decode references for historical screenshot evidence;
- explicit migration phases from source verification through acceptance reconciliation.

Lifecycle:

1. Discover the package read-only.
2. Preview and verify the trusted corpus inventory.
3. Create a draft Learning Thor plan.
4. Approve the exact bundle SHA-256.
5. Revalidate the package after approval.
6. Stream the original ZIP to the normal Ingest upload API with `source_project=Learning Thor`.
7. Record the returned Ingest job as migration lineage.
8. Let native Ingest own unpacking, member hash verification, classification, workflow and handoff.
9. Let Master-owned Evidence, Learning, Memory, Identity, System Registry and specialist stores consume the normal native projection path.
10. Reconcile the migration against its exact Ingest job without requiring an external adapter for native completion.
11. Keep the plan `running` while processing or owner review remains; mark it `applied` only after scoped native completion.

The migration layer never opens `ingest.sqlite3` and never writes directly to downstream Fabric stores.

Learning Thor migration is deliberately not given Human Identity rollback semantics. If corpus execution fails, retry is permitted only after the exact approved bundle revalidates. Native ingest/reconciliation recovery remains the source of truth for corpus progress.

## What is intentionally not automatic

- discovering a file does not translate it;
- translating a file does not create a migration plan;
- creating a plan does not approve it;
- approving a plan does not apply it;
- applying identity data does not promote it into Medical, Learning, Memory, or World state;
- discovering or previewing a Learning Thor package does not start Ingest;
- approving a Learning Thor plan does not start Ingest until explicit apply;
- Learning Thor migration does not auto-approve Learning observations, identity ambiguity, system definitions, or training candidates;
- repository test databases and fixtures are never imported as owner data;
- unknown schemas are never mapped by guesswork.

## Next migration adapters

Future adapters may target other specialist nodes and legacy formats, but each adapter must preserve the same boundaries: source provenance, explicit mapping or trusted-format recognition, owner approval, target lineage, and domain-appropriate recovery/rollback semantics.
