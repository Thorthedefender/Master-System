# PR37-055 carryover — temporal context integrity

**Local engineering closure.** Original scope: effective/observed/superseded distinction, stale/changed chronology and correct as-of revision. Existing native WorldModelStore history uses exact declared temporal observations, but current receipt and write checks did not independently validate stored historical JSON.

Repair: shared canonical stored history validation of bound entity identity, revision, normalized chronology, preserved content and digest; current receipt and next write hold if preceding stored evidence is malformed. Historical resolve uses the same validation. No historical source time treated as actual truth or grant, no source rewrite/repair, new data collection or action.

Validation: 10/10 actual local native WorldModelStore fixture tests (eight unchanged original as-of, newer/older, stale, invalid time and scope checks; two new malformed historical content/time guards preserving current revision). Temporary synthetic SQLite, zero forbidden external operations; no actual source, person, peer or host. Historical reads remain non-current and source time unverified.

Actual host/owner acceptance still pending. No publication, CI or deployment.
