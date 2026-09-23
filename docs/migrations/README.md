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

## Executable migration plan

The first executable migration type is:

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
POST /api/migrations/plans/<plan_id>/rollback
POST /api/migrations/plans/<plan_id>/cancel
```

## What is intentionally not automatic

- discovering a file does not translate it;
- translating a file does not create a migration plan;
- creating a plan does not approve it;
- approving a plan does not apply it;
- applying identity data does not promote it into Medical, Learning, Memory, or World state;
- repository test databases and fixtures are never imported as owner data;
- unknown schemas are never mapped by guesswork.

## Next migration adapters

Future adapters may target Medical, Learning Fabric, Memory Fabric, World Model, and other specialist nodes, but each adapter must preserve the same boundaries: source provenance, explicit mapping, owner approval, target lineage, and non-destructive rollback.
