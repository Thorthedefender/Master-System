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
       -> /master/handoff-lab
       -> /api/master/*
       -> /api/ingest/* proxy
            -> msc-ingest-node :8085
                 -> ingest-owned SQLite + staging volume
                 -> ingest-owned temporary upload area
                 -> configured downstream HTTP adapters only
       -> /api/sandbox/* proxy
            -> msc-receipt-sandbox :8090
                 -> isolated receipt metadata SQLite volume
```

Neither `msc-ingest-node` nor `msc-receipt-sandbox` needs a host port in the repository Compose model. The Master runtime reaches both through the Compose network.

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

Cross-system overview with Master state, ingest state, review count, adapter readiness, safe health/scan controls, and navigation into the working Control Center surfaces.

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

### `/master/handoff-lab`

Non-authoritative destination proving ground with:

- real receipts returned to ingest over HTTP;
- receipt totals and people-seen counts;
- per-adapter destination-lane totals;
- route, person, project/source, hash, size, and receipt metadata;
- no persisted delivery contents;
- idempotent receipt behavior.

The Handoff Lab allows the complete UI → ingest → approved promotion → destination HTTP API → receipt → UI loop to be exercised before any real destination service is trusted with writes.

## Browser file intake

The Control Center can post a file directly to:

```text
POST /api/ingest/upload?filename=<original-name>
Content-Type: application/octet-stream
```

The browser ingest path now has a separate streamed upload allowance. On the Unraid/runtime deployment the default is 8 GiB per file and the relevant caps are `MASTER_INGEST_UPLOAD_MAX_BODY`, `MSC_CONNECTOR_MAX_UPLOAD_BODY`, and `MSC_INGEST_MAX_UPLOAD_BYTES`. `MASTER_INGEST_PROXY_MAX_BODY` remains the smaller cap for ordinary non-upload mutations.

Upload bytes are streamed hop-by-hop through the Secure Connector and Master into ingest-owned temporary storage instead of being buffered as one request body in RAM. The ingest node still applies its independent source, archive-member, unpacked-size, and storage-preflight limits before staging.

Upload processing is deliberately not a bypass:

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

The inventory reads only ingest-owned metadata tables. It does not inspect a person's destination database and does not read staged file contents.

## Downstream adapter boundary

Adapters remain explicit:

| Adapter | Environment variable | Intended domain |
| --- | --- | --- |
| Person Store | `MSC_INGEST_PERSON_STORE_URL` | person |
| Growth Engine | `MSC_INGEST_GROWTH_URL` | growth |
| Knowledge Fabric | `MSC_INGEST_KNOWLEDGE_URL` | knowledge / timeline |
| Calibration Candidate Registry | `MSC_INGEST_CALIBRATION_CANDIDATE_URL` | calibration candidate only |
| Project Artifact Archive | `MSC_INGEST_ARCHIVE_URL` | explicitly archived project material |

In the repository/dev Compose model these variables default to matching endpoints on `msc-receipt-sandbox`. Any variable can be explicitly replaced with a real service URL later. The live/integrated fragment keeps downstream endpoints opt-in rather than silently assuming sandbox or production destinations.

## Receipt sandbox

`msc-receipt-sandbox` is a separate service with its own SQLite volume. It is intentionally **non-authoritative**.

It accepts the five adapter lanes at:

```text
POST /ingest/person-store
POST /ingest/growth-engine
POST /ingest/knowledge-fabric
POST /ingest/calibration-candidate-registry
POST /ingest/project-artifact-archive
```

Before returning a receipt it checks:

- `MSC-INGEST-DELIVERY-1.0` schema;
- adapter ID matches the endpoint;
- promotion remains `HANDOFF_ONLY`;
- decoded byte length matches `size_bytes`;
- delivered bytes match the supplied SHA-256;
- promotion artifact SHA-256 matches the delivered content;
- person-scoped lanes have an effective person reference;
- calibration stays in `calibration/candidates/`;
- repeated idempotency keys return the original receipt.

The sandbox decodes bytes only to validate them. It persists receipt metadata and hashes, **not the delivered file contents**.

A CI integration test now starts the actual sandbox HTTP handler and sends a real approved growth promotion through `IngestDelivery` using its default HTTP transport. The test verifies a returned receipt, matching person/hash/adapter metadata, and idempotent redispatch.

## Delivery protocol v1

Approved material is wrapped in `MSC-INGEST-PROMOTION-ENVELOPE-1.0` and dispatched as:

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

Before network dispatch the ingest node re-reads staged bytes and verifies their SHA-256 against the approved promotion envelope. v1 inline delivery is capped by `MSC_INGEST_DELIVERY_MAX_BYTES` (8 MiB by default). Larger artifacts fail closed until a streaming adapter is added.

A destination must return JSON containing either `receipt_id` or `id`. A successful HTTP response without a receipt is recorded as a failed delivery. A delivered approval is idempotent: repeating dispatch returns the existing delivery record rather than sending bytes again.

## API surface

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

GET  /api/sandbox/summary
GET  /api/sandbox/receipts
```

## Persistence boundary

Ingest state and sandbox receipts use separate isolated SQLite volumes. Neither becomes authoritative destination state.

No ingest adapter or sandbox component is allowed to:

- mount a destination SQLite volume;
- open a destination database file;
- write controlling calibration state directly;
- guess an unknown destination;
- declare success without a destination receipt.

## Live `8010/msc` Control Center

The repository runtime is wired and testable at the Master System layer. The currently running `8010/msc` gateway is a separate/local integrated tree that is ahead of the repository baseline. This branch deliberately does **not** claim that these pages are already served by that live gateway.

When the live gateway source is synchronized, the intended transplant is:

```text
/msc/dashboard       -> equivalent live Dashboard
/msc/control         -> equivalent Control page
/msc/ingest          -> equivalent Ingest page
/msc/people          -> equivalent Person Routing page
/msc/handoff-lab     -> equivalent receipt/sandbox page where desired
/msc/api/ingest/*    -> internal msc-ingest-node:8085
/msc/api/sandbox/*   -> internal receipt sandbox in development/test environments only
```

The ingest service, upload path, person-routing inventory, review ledger and adapter contracts should remain unchanged; only the live gateway route prefix and proxy wiring need to be adapted.

## Connector

The node connector remains intentionally outside this work. Its paused SQLite permission problem is not changed or probed by this integration.
