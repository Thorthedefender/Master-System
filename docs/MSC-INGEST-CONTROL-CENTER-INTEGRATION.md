# MSC Ingest + Control Center integration

Status: **implemented on `msc-ingest-node-v01` for the repository Master runtime**

This layer turns the ingest prototype into a visible, interactive subsystem of the Master System without giving ingest direct access to another service's persistence.

## Runtime wiring

The repository Compose model now starts:

```text
browser
  -> master-system :8000
       -> /master/dashboard
       -> /master/control
       -> /master/ingest
       -> /master/people
       -> /api/master/*
       -> /api/ingest/* proxy
            -> msc-ingest-node :8085
                 -> ingest-owned SQLite + staging volume
                 -> ingest-owned temporary upload area
                 -> configured downstream HTTP adapters only
```

`msc-ingest-node` is intentionally not published on a host port in the repository Compose model. The Master runtime reaches it through the Compose network using `MASTER_INGEST_URL=http://msc-ingest-node:8085`.

## Basic UIs

### `/master/dashboard`

Live operational overview with:

- Master and ingest service state;
- review pressure and ready-handoff counts;
- adapter readiness;
- delivered receipt count;
- service topology cards;
- a human-attention queue;
- merged recent Master + ingest activity;
- manual refresh and 15-second auto refresh;
- **Run Master health** and **Scan ingest** interactions;
- direct navigation to the person-routing inventory;
- the connector shown explicitly as **PAUSED**, with no connector API probes or mutations in this slice.

The dashboard is partial-service tolerant. A missing subsystem degrades its own state instead of fabricating a healthy result.

### `/master/control`

Cross-system overview with:

- Master runtime status;
- latest Master health state;
- ingest availability;
- ingest review count;
- configured adapter count;
- explicit **Run Master health** interaction;
- explicit **Scan ingest drop** interaction;
- navigation into Dashboard, Ingest, Person Routing, Capabilities, Audit, and Dev surfaces.

### `/master/ingest`

Dedicated ingest surface with:

- drag-and-drop or multi-file browser upload;
- watched drop-folder scan;
- source queue and artifact selection;
- classification, person attribution, confidence and routing inspection;
- approve / reroute / reject review actions;
- downstream adapter registry and configuration state;
- approved-promotion inspection;
- adapter validation;
- dispatch with receipt requirement;
- delivery attempt/receipt ledger;
- ingest audit events;
- direct navigation to Person Routing;
- offline fixture fallback when the ingest service is unavailable.

Fixture mode never pretends to upload or dispatch data. Review changes in fixture mode are browser-local only and dispatch buttons remain disabled.

### `/master/people`

Staged person-routing inventory with:

- discovered effective person references;
- known-person, staged-artifact, unassigned, and review-required counts;
- All / Needs Review / Unassigned filters;
- domain and status counts for the selected person;
- effective routes after human reroute decisions;
- classification person vs effective reviewed person metadata;
- source/project trace for each staged route;
- conservative ingest-manifest hint generation for an existing person reference.

This surface is deliberately **routing metadata only**. It does not read staged artifact contents, mount a Person Store, or write any person's authoritative database.

## Browser file intake

The Control Center can post a file directly to:

```text
POST /api/ingest/upload?filename=<original-name>
Content-Type: application/octet-stream
```

The default browser-upload limit is 64 MiB per file and is controlled by both:

- `MASTER_INGEST_PROXY_MAX_BODY` on the Master proxy; and
- `MSC_INGEST_MAX_UPLOAD_BYTES` on the ingest node.

The first implementation buffers the proxied request body in the Master process, so this limit is intentionally conservative. A later large-export layer should replace that hop with streaming rather than simply raising the limit indefinitely.

Upload processing is deliberately not a bypass. The flow is:

```text
browser file
   -> Master ingest proxy
   -> ingest-owned /data/incoming temporary source
   -> existing process_source pipeline
        -> hash
        -> dedupe
        -> safe ZIP inspection
        -> classify
        -> person/domain route proposal
        -> stage
        -> source archive
        -> audit
   -> remove temporary incoming copy
```

The upload API never writes directly into a Person Store, Growth Engine, Knowledge Fabric, or calibration database.

## Person-routing inventory

The ingest node exposes:

```text
GET /api/ingest/people?limit=5000
```

The response groups staged artifacts by **effective** person reference. A human review reroute therefore changes the routing inventory without modifying the original classification metadata. Unknown/unassigned material remains visible as its own review bucket.

The inventory reads only ingest-owned metadata tables. It does not inspect a person's destination database and does not read the staged file contents.

## Downstream adapter boundary

Adapters are explicit and opt-in:

| Adapter | Environment variable | Intended domain |
| --- | --- | --- |
| Person Store | `MSC_INGEST_PERSON_STORE_URL` | person |
| Growth Engine | `MSC_INGEST_GROWTH_URL` | growth |
| Knowledge Fabric | `MSC_INGEST_KNOWLEDGE_URL` | knowledge / timeline |
| Calibration Candidate Registry | `MSC_INGEST_CALIBRATION_CANDIDATE_URL` | calibration candidate only |
| Project Artifact Archive | `MSC_INGEST_ARCHIVE_URL` | explicitly archived project material |

An unset or invalid endpoint remains visible in the UI as **BLOCKED / NOT CONFIGURED**. It is not treated as an error that should be bypassed.

## Delivery protocol v1

Approved material is wrapped in the existing `MSC-INGEST-PROMOTION-ENVELOPE-1.0` and dispatched as:

```json
{
  "schema": "MSC-INGEST-DELIVERY-1.0",
  "idempotency_key": "msc-ingest:<decision-id>:<artifact-id>",
  "adapter_id": "growth-engine",
  "promotion": {"...": "promotion envelope"},
  "content": {
    "encoding": "base64",
    "size_bytes": 1234,
    "sha256": "...",
    "data": "..."
  }
}
```

Before network dispatch the ingest node re-reads the staged bytes and verifies their SHA-256 against the approved promotion envelope. v1 inline delivery is capped by `MSC_INGEST_DELIVERY_MAX_BYTES` (8 MiB by default). Larger artifacts fail closed until a streaming adapter is added.

A destination must return JSON containing either `receipt_id` or `id`. A successful HTTP response without a receipt is recorded as a failed delivery. A delivered approval is idempotent: repeating dispatch returns the existing delivery record rather than sending the bytes again.

## Ingest API

```text
POST /api/ingest/upload?filename=<name>
POST /api/ingest/scan
GET  /api/ingest/summary
GET  /api/ingest/jobs
GET  /api/ingest/jobs/<job_id>
GET  /api/ingest/events
GET  /api/ingest/people
GET  /api/ingest/adapters
GET  /api/ingest/ready
GET  /api/ingest/promotions/<artifact_id>
GET  /api/ingest/deliveries?artifact_id=<artifact_id>
POST /api/ingest/artifacts/<artifact_id>/approve
POST /api/ingest/artifacts/<artifact_id>/reroute
POST /api/ingest/artifacts/<artifact_id>/reject
POST /api/ingest/promotions/<artifact_id>/validate
POST /api/ingest/promotions/<artifact_id>/dispatch
```

## Persistence boundary

`delivery_attempts`, staging state, review decisions and upload audit events are stored in the ingest-owned SQLite database. They do **not** become authoritative destination state.

No ingest adapter is allowed to:

- mount a destination SQLite volume;
- open a destination database file;
- write controlling calibration state directly;
- guess an unknown destination;
- declare success without a destination receipt.

## Live `8010/msc` Control Center

The repository runtime is wired and testable at the Master System layer. The currently running `8010/msc` gateway is a separate/local integrated tree that is ahead of the repository baseline. This branch deliberately does **not** claim that these pages are already served by that live gateway.

When the live gateway source is synchronized, the intended transplant is:

```text
/msc/dashboard     -> equivalent live Dashboard
/msc/control       -> equivalent Control page
/msc/ingest        -> equivalent Ingest page
/msc/people        -> equivalent Person Routing page
/msc/api/ingest/*  -> internal msc-ingest-node:8085
```

The ingest service, upload path, person-routing inventory, review ledger and adapter code should remain unchanged; only the live gateway route prefix and gateway proxy wiring need to be adapted.

## Connector

The node connector remains intentionally outside this work. Its paused SQLite permission problem is not changed or probed by this integration.
