# PR37-028 carryover — scoped component namespace

**Local engineering closure for the implemented explicit project-scoped component access layer.** Original scope: same record ID in two projects cannot cross; project-scoped reads/mutations and no fallback cache. Existing native store queries use explicit project/component tuples, read-only selected connections, and review annotations with separate authorization. Legacy shared stores remain explicitly not isolated; no claim that broader legacy state is multi-tenant.

Restrictive repair: reject ambiguous duplicate grant JSON fields and malformed constants, invalid adapter route metadata and ambiguous authorization header declarations before accepting request body. Existing exact scope grants, no automatic component activation, no privilege expansion and fixed error responses preserved.

Validation: 3/3 selected synthetic fixture checks (unchanged exact prior native ProjectRegistry isolation test with two isolated same-ID records, read/write permissions, stale revision and no cross-scope mutation; two new metadata/body-boundary fixtures). First isolated test preparation missed a local ingest-candidate helper, reran with its exact pinned blob. Zero forbidden socket/subprocess effects, SQLite restricted to disposable fixture root. No live grant, identity, actual project records or external action.

Actual deployed HTTP/native grant provisioning and owner acceptance remain pending; no extension of authorization and no production/CI.
