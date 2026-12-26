# Repair batch 03 — notification polling load (PR37-479, partial)

Baseline PR51 revision `ac3eaa288cf5d973d0c11c40b156b38f4455f045`; existing notification source blob `f1b7362735c76c98a142d8bdd56f11876116c41c`, original test blob `3cbfef3b874bf08193bc62bd6fdbfd45b702b092`.

## Baseline finding

The read-only refresh timer fires every ten seconds even while the page is hidden or a preceding read is still outstanding. A slow fixture accumulated sixteen avoidable requests after eight timer ticks; a hidden page accumulated four requests after two ticks. A superseded but outstanding request and a single failed member of the parallel read each permitted another pair to start. This can unnecessarily load the bench and obscure the last valid display.

## Repair

Count each currently outstanding inbox read; background ticks skip hidden pages, outstanding reads and acknowledgment-in-progress. Existing explicit refresh retains stale-response fencing and visible fail-closed states. The timer cadence, existing request endpoints, server API, authorization, acknowledgment behavior and scope remain unchanged. No added polling endpoint or remote execution path.

## Validation

- Exact source and original test Git blob hashes verified before edits.
- `node --check apps/master-system/web/assets/notifications.js` passed.
- New 19-check synthetic DOM/VM test: original source **15/19** passed (four reproduced failures); repaired source **19/19** passed, including all 14 preceding cases. Fixture supplies in-memory responses, no real HTTP or POST, browser, service bootstrap, native or live operations.
- Five added cases: overlapping timers, hidden-page pause/resume, manual refresh supersession with older read outstanding, recovery from failed reads, split failure with companion read still outstanding. Four fail against original source; the failure recovery case passes both.
- New source blob `82fc8e658cb8fae85ec173593785c5106777f8fa`; new test blob `287e2923330d291f7dcfddcef0efde95f9da0198`.

## Remaining acceptance

PR37-479 remains OPEN in the pinned ledger; this is partial implementation and regression evidence for bounded client polling, not the full revision-aware server refresh/cache and load-measurement criterion. Real browser behavior, server-side unchanged-state recomputation and performance baseline still require independent evidence. No production or full integration acceptance, formal status promotion, or GitHub Actions run. The owner directed temporary CI pause with ongoing PR51 commits; previously disabled deployment remains held separately.
