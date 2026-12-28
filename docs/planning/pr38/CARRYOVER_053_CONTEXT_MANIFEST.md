# PR37-053 carryover — defensive context manifest shape

Original acceptance: inputs retain origin/revision/grant/relevance and missing required sources hold. Existing manifest explicitly describes legacy shared observed projections, not verified grants or tenant isolation.

Repair: type-check all projected lanes and world metadata before using them; malformed projections return typed ContextHold rather than unrelated attribute failures. Conflicting temporal metadata now demotes a world entity from current-eligible and records the stale gap even if another freshness field is optimistic. Existing explicit required source hold, non-authorizing receipt, bounded projection and no automatic retry unchanged. No new evidence collection, retrieval, auth or execution.

Validation: 7/7 selected pure synthetic fixtures (four exact existing isolated methods and three new malformed/conflicting shape cases), zero forbidden operations, no native runtime import. Actual native context persisted receipt and source-level grant evidence remain held.

PARTIAL: native engine/source integration and actual host/owner acceptance pending. No branch publication/CI/deployment.
