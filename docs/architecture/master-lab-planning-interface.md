# Master-side Lab planning interface (PR37-042–043)

The operational Master AI is not the isolated future Lab AI. The Lab implementation directory is still a placeholder. These routes expose planning contracts only and never contact, execute, administer, or approve work in a sandbox.

## Explicit owner configuration

Default: no approved descriptors; no request preview authorization. On a managed production Master, configure `MSC_MASTER_LAB_PLANNING_APPROVALS` as a JSON array of exact capability/revision pairs, for example:

```json
[{"capability_id":"lab.synthetic-simulation","revision":1}]
```

This is approval to discover a **proposed contract**, not to run it. Do not configure real credentials in source, examples, or URLs. Set `MSC_MASTER_LAB_PREVIEW_TOKEN_SHA256` to the lowercase SHA-256 digest of a separate high-entropy owner-held bearer token. Protect transport, rotate/revoke credentials through deployment configuration, and do not reuse production integration tokens. No grants are provisioned automatically. Synthetic Master startup rejects these integration settings; the optional declared Lab root remains a protected boundary.

## Discovery

GET `/api/master/lab-interface-registry` returns only configured descriptors and a deterministic registry revision. Invalid policy returns an empty registry. No user-supplied discovery endpoint or connection exists. Every descriptor has runtime availability and dispatch permission false.

## Request preview

POST `/api/master/lab-request-preview` with application/json and the dedicated bearer token. Maximum 4096 bytes. The request must match the current approved descriptor and registry revision exactly. Example template (replace the registry revision with the returned digest):

```json
{
  "schema":"MSC-MASTER-LAB-REQUEST-1.0",
  "capability_id":"lab.synthetic-simulation",
  "revision":1,
  "registry_revision":"REPLACE_WITH_DISCOVERED_REVISION",
  "scope":{"environment":"lab","data_class":"synthetic_only","permissions":["synthetic_parameters"]},
  "data":{"scenario":"baseline_comparison","seed":42,"cases":5},
  "budget":{"cases":5,"steps":20,"seconds":2},
  "expected_result":{"kind":"simulation_summary","revision":1,"review_only":true}
}
```

Allowed scenarios, result kind and budget ceilings are returned by discovery. The seed is an unsigned 32-bit integer; budget cases must equal data cases, steps must be at least cases, and seconds must be positive and within the descriptor ceiling. Unknown fields and duplicate JSON keys are rejected. No raw source, production data, credentials, executable code, commands, paths or URLs are permitted. Scenario definitions and actual resource enforcement belong to a future approved Lab implementation.

A successful preview is deterministic, not persisted, not dispatched, and not an approval. Its SHA-256 digest detects changes to the request, not authenticity or approval. There is no execution-time budget enforcement, result ingestion or promotion in these transactions. The discovery surface remains available for degraded-boot diagnostics, but the preview POST is held during degraded startup. The preview token covers the currently approved descriptor set; deployment must protect it. No general network isolation, transport authentication, replay prevention or full HTTP abuse protection is claimed.

Locked flow: Local → Master → Lab → Thor Approve → Master → Local Model. The actual Lab handoff remains unavailable.


## Synthetic result review (PR37-044)

POST `/api/master/lab-result-review-preview` accepts at most 8192 bytes of JSON, authorized by an independently configured `MSC_MASTER_LAB_RESULT_REVIEW_TOKEN_SHA256`. The bearer grants review-preview access only, never Lab producer identity or owner promotion approval. Supply the original validated request, its canonical SHA-256 digest, and a result with exact kind, revision, synthetic fixture provenance, outcome counts and reported usage. The result digest is SHA-256 of canonical JSON containing the request digest and result. Counts must reconcile to requested cases and reported usage must fit the request budget. Arbitrary text, instructions, patches, configuration, paths, URLs and approval assertions are rejected even if rehashed. No actual dispatch receipt or producer authentication exists; passing validation means only an internally consistent synthetic claim. No persistence, execution, result application, promotion, or approval occurs. The preview POST remains held during degraded boot. Do not reuse the request preview credential; no grants are provisioned by default.
