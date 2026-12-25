# PR37 local runtime registry availability repair

## Reproduction

The integrated local candidate (source from the existing repair drafts)
passed 1,880 PR37-root tests. A wider existing-root run passed 6,367 of
6,368 tests; one real loopback HTTP fixture
`tests.test_learning_runtime.LearningRuntimeApiTests.test_ingest_projection_endpoint_reports_native_destinations`
timed out on `GET /api/systems/state?limit=20`. The individual test on
the integrated candidate with migration preflight also reproduced the
five-second timeout, despite the server eventually reporting HTTP 200.
The candidate repair commits did not change the original route.
The route enrichment used a five-second Ingest peer read even when the
confirmed definition was inactive; this matched the test client's
timeout, making a local read depend on irrelevant peer availability.

## Repair

Inspect the actual displayed definitions first. Only an active system
with an Ingest target and executable endpoint requests peer inventory.
Expose separate inventory-checked and inventory-available flags; the
local definition remains observable if the peer is irrelevant or
unavailable. The peer request uses a shorter two-second socket operation
timeout; this is not a hard wall-clock DNS/network guarantee. Malformed,
missing or duplicate-ID inventory cannot prove an active adapter, and
non-boolean enabled/configured claims, negative/missing success flag or a
configured endpoint different from the reviewed target cannot report a
running adapter. Peer inventory is not independent live process health.
A direct item without verified inventory cannot claim peer registration
failure merely because it has not been probed. This is read-only
enrichment only; no activation, external dispatch, role/grant change or
deployment.

## Focused verification

The reproduced real HTTP projection/registry flow and active Ingest
verification method are retained in the original, byte-pinned Learning
fixture. Initially extending that fixture correctly tripped the existing
CAP-239 immutable pin and blocked 12 cross-regression checks. The original
fixture is now preserved byte-for-byte (Git blob
`a71fc4a931c9e902a3b36551640d93d59f292307`); new failure and skip cases live
in `tests/test_pr37_registry_runtime_readiness.py`. No fixture registry or
authority policy changed. The new coverage checks no unnecessary peer
read, configured/enabled exact-target inventory, empty inventory,
unavailable/malformed/duplicate/negative responses, invalid boolean
claims, endpoint drift, and exact bounded peer request timeout.

No private corpus, live MSC, real credential, workflow or deployment
access. Existing PR37 frontier and partial-transaction statuses are
unchanged; local testing and host/owner acceptance are separate.

The isolated follow-up ran 68 tests: the eight new PR37 registry cases,
both original Learning runtime entrypoint cases, immutable fixture registry
and cross-regression runner. All passed, with the reviewed fixture pin and
safety acknowledgement gates intact. No gate, fixture pin or execution
authority was changed.
