# MSC Ingest Node v0.1

Status: **prototype implementation / stage-only / no authoritative writes**

The ingest node is MSC's controlled file-drop boundary for exports from other projects. It is designed to accept mixed project exports, preserve their source bytes, classify individual artifacts, separate person-scoped material, and produce a reviewable routing plan before any downstream system is allowed to import the data.

## Design rule

The ingest node is a router and staging boundary, not an authority.

It MUST NOT directly open or mutate another service's SQLite database. Person stores, Growth Engine state, calibration state, knowledge stores, and other domain services remain authoritative for their own data. Ingest prepares artifacts for those services and records exactly what it proposed.

## v0.1 pipeline

```text
host file drop
    -> settle check
    -> source SHA-256 / dedupe
    -> source archive
    -> safe ZIP inspection/unpack (when applicable)
    -> artifact SHA-256
    -> manifest + conservative classifier
    -> person/domain routing proposal
    -> stage into isolated ingest volume
    -> AUTO_STAGE / REVIEW_REQUIRED / QUARANTINE
    -> audit event
```

No step in v0.1 commits data to an authoritative downstream database.

## Routing behavior

Current domains are intentionally small and extensible:

- `growth`
- `calibration`
- `timeline`
- `knowledge`
- `person`
- `unclassified`

Person attribution is accepted when supplied explicitly by an ingest manifest or by an explicit path/filename convention such as:

```text
people/alice/Daily_Growth_Tracker.json
person/alice/profile.json
person__alice__growth.json
```

Ambiguous person attribution is not guessed. It becomes `REVIEW_REQUIRED`.

Calibration artifacts are always staged under `calibration/candidates` and are always `REVIEW_REQUIRED`. The ingest node never promotes a calibration candidate into controlling calibration state.

Unclassified material is quarantined.

## Export manifest

A ZIP may contain `_msc_ingest.json` (or `msc_ingest.json`) at its root. A single exported file may use a sidecar named `<filename>.ingest.json`.

Example:

```json
{
  "schema": "MSC-INGEST-MANIFEST-1.0",
  "source_project": "Learning Thor",
  "export_id": "lt-export-2026-09-14-001",
  "artifacts": [
    {
      "path": "people/thor/Daily_Growth_Tracker.json",
      "domain": "growth",
      "artifact_type": "daily_growth",
      "person_ref": "thor"
    },
    {
      "path": "calibration/LT-RS-CAL-candidate.json",
      "domain": "calibration",
      "artifact_type": "calibration_candidate",
      "person_ref": "thor",
      "require_review": true
    }
  ]
}
```

Schema: `services/ingest/contracts/msc-ingest-manifest-v1.schema.json`.

## Persistence layout

The container receives two separate mounts:

```text
/drop   read-only host file-drop directory
/data   ingest-owned writable named volume
```

`/data` contains:

```text
ingest.sqlite3            queue, artifact index, audit events
source-archive/<job>/     exact original source export
staged/<job>/routes/...   classified artifact copies
```

The ingest volume must remain independent from the platform, connector, person-store, or calibration SQLite volumes.

## HTTP surface

Internal service port: `8085`.

```text
GET  /health
GET  /api/ingest/summary
GET  /api/ingest/jobs
GET  /api/ingest/jobs/<job_id>
GET  /api/ingest/events?job_id=<job_id>
POST /api/ingest/scan
POST /api/ingest/jobs/<job_id>/approve
POST /api/ingest/jobs/<job_id>/reject
POST /api/ingest/artifacts/<artifact_id>/approve
POST /api/ingest/artifacts/<artifact_id>/reject
```

Approval in v0.1 means **approved for a future downstream importer**. It still does not write to an authoritative store.

## Compose integration

Because the currently running local MSC tree is ahead of the repository baseline used to develop this prototype, v0.1 ships as a Compose overlay instead of modifying the local integrated file blindly:

```text
docker/compose/msc.ingest.fragment.yml
```

The intended eventual merge is:

```yaml
msc-ingest-node:
  networks: [msc-internal]
  volumes:
    - <host-drop-folder>:/drop:ro
    - msc-ingest-data:/data
```

No host port is required. The Control Center/gateway can proxy the internal API after the current local gateway source is synchronized.

## Security / malformed export handling

v0.1 includes these boundaries:

- read-only source drop mount;
- content-hash deduplication;
- archive member-count limit;
- archive expanded-size limit;
- per-artifact size limit;
- absolute-path and `..` traversal rejection;
- ZIP symlink rejection;
- encrypted ZIP member rejection;
- read-only container root filesystem in the Compose fragment;
- dropped Linux capabilities;
- `no-new-privileges`;
- service runs as UID/GID `10001`;
- no direct downstream database access.

## Next layer

The next implementation step is a downstream import boundary with explicit adapters, for example:

```text
approved staged artifact
    -> adapter selected by domain
    -> validate against destination contract
    -> destination API request
    -> destination receipt/version ID
    -> ingest audit event
```

Expected adapters include person store, Growth Engine/runtime persistence, calibration candidate registry, knowledge fabric, and generic project artifact archive.

The Control Center should expose an **Ingest Queue** surface showing queued/staged/review/quarantine counts, source project, person attribution, proposed route, and approve/reject inspection actions.
