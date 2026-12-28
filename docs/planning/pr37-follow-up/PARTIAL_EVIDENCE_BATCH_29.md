# PR51 batch 29 — PR37-039 topology current-health display repair

Reviewed parent `e05703f12b4bd8a4b1ba065ac5aa11ee7b7ef29d`. Original PR37-039 IMPLEMENTED_VALIDATION_PENDING, earlier selected evidence PARTIAL. Workstream 01 requires topology drilldown with source revision, age and blocked reasons; simulated stale probe never shown current. Earlier three backend synthetic methods are not a real browser or host witness.

## Actual reproduced presentation defects

Nine initial isolated tests executed the exact dashboard renderer with a stub panel and clock, no dashboard bootstrap or requests. Three passed and six failed: negative age, infinite TTL, backward browser monotonic stamp, missing revision/timestamp, malformed classified health, and malformed/null node collection. The previous renderer falsely kept current health or threw instead of holding evidence. Its age timer also mutated cached rows and could throw on null nodes. New separate tick witnesses were added after the repair, not counted as baseline failures.

The renderer now checks bounded collection shape, finite nonnegative age/elapsed, finite positive TTL, explicit native source and boolean classification, valid timestamp and revision, and the declared healthy/unhealthy vocabulary. Invalid current evidence is labeled unverified with unknown health/reachability; age expiration stays stale. Fixed notices replace malformed collections, historical labels remain distinct, escaped text and dependency displays remain. The existing local presentation timer demotes expired/invalid clock observations once using a replacement display-only copy, without changing the supplied receipt; malformed nodes do not throw. Actual request paths, refresh destinations, backend, authorizations, timer cadence and action controls unchanged.

Twelve new Node tests pass (the original nine plus three tick checks), isolated stub panel and injected times. JavaScript syntax check passed. No actual browser, server, network requests, remote measurements, production state or host acceptance; previous three backend tests not rerun or recounted. Only the exact renderer and extracted expiry tick executed. This remains **PARTIAL_LOCAL_EVIDENCE**: actual deployed observation, browser end-to-end refresh/historical coverage and all host acceptance pending; no local closure or formal status promotion.

Baseline exact dashboard blob dda5f14c9c31e4e9864e3254458822f9f754e71d; corrected blob 8941ef00e2482f6af4962f2dd42633dae67c2ec0. New test `tests/test_pr51_topology_display_partial.js` 48a61c4de923c95a725c788db9b9f42d74f447bd.
