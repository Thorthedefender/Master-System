# PR37-154 durable review-run integrity repair (local review candidate)

**Scope:** Existing transaction PR37-154, on the PR37 branch through transaction 184.
This is not PR37-185, a new transaction, an execution worker, a production
database migration, a hosted CI run, or product acceptance. The ledger remains
`PARTIAL_VALIDATION_PENDING`.

## Reproduced defects and repair

- Duplicate JSON keys (including nested keys), unexpected resealed receipt fields,
  oversized records, and partial active-key pairs could be accepted by the run reader.
  Enforce exact field sets, bounded strict JSON, SHA-256/type checks, and an intact
  canonical active-key pair. Preserve older records with both active-key fields
  absent as held review history; do not fabricate missing pins.
- A self-consistently resealed run/budget/checkpoint could substitute the scope,
  historical mode, review or allowlist digest. Reconstruct the registered native
  cycle and immutable revision ledger on a transaction-bound read, check native
  scope/objective/graph/source/policy pins, corroborate the retained mode and
  review receipts, and check the original decision, review and mode deadlines.
- A superseded mode or already revoked review could be used by direct internal
  run accounting. Require the retained latest mode and absence of a native
  revocation on open/charge, while retaining historical access after later
  mode changes/revocations/expiry. A later mode transition strictly before the run
  or a review revocation strictly before opening cannot authenticate historical
  binding. Equal timestamps across separate tables do not establish order;
  historical reads allow equality, while new accounting rejects stale mode or
  existing revocation even at equal clocks.
- Read run/checkpoint/terminal text with explicit SQLite byte bounds before JSON
  decoding; distinguish an absent terminal from invalid or oversized terminal
  evidence. Native core/ledger and review evidence are bounded as well.
- The exact current `autonomy-review-run-v1` allowlist digest is required.
  A later allowlist revision needs an explicit retained policy mapping rather
  than treating arbitrary digests as historical policy.

No SQL schema, receipt version, public route, grants, worker, dispatch or
external effect changes. Native reads reject missing/corrupt evidence rather than
repairing or rewriting it. The deliberately minimal isolated accounting test
schema (cycle ID only and no native evidence tables) remains supported, but an
incomplete native schema must not become that fixture fallback. Native live
scope/current credentials remain enforced by the existing engine admission
path; the receipt validator is not an authentication service. Self-consistent
corruption of every independent native ledger is outside what a local unsigned
digest chain can establish.

## Local validation and rollback

Synthetic-only temporary SQLite stores exercise the exact authenticated
`CognitiveCycleEngine` review flow: a registered cycle, native mode and review,
open, charged review, restart, held recovery, and terminal closure after removing
the current mode grant. No work is dispatched and no external effect is claimed.
Tests also exercise independent native receipt reconstruction, reseal corruption,
missing or duplicate ledger fields, historical mode/revocation, expired recovery,
and an unchanged review-only terminal boundary.

Run the focused checks locally:
```sh
python -m unittest tests.test_pr37_autonomy_run_integrity \
  tests.test_pr37_autonomy_runs tests.test_pr37_autonomy_active_run_dedup \
  tests.test_pr37_autonomy_budget tests.test_pr37_autonomy_atomic -v
```

The source change is isolated on a draft branch targeting PR37, not main.
Rollback is a source revert; there is no database transformation or data
deletion to reverse. Test with a disposable database copy before any deployment.
Actual external execution, live worker restart, deployed migration/rollback
and product acceptance remain outside this local repair.

Local results on 2026-12-23 (Python 3.12, synthetic only):
- focused accounting/run/atomic regression: **95/95 passed**;
- active PR37 baseline `8dc94e116096b873c9cc4514ce8186fc7ea91d8f` plus this
  repair: **1,842/1,844 passed**, only the two pre-existing
  `test_pr37_planning_profile` failures (addressed separately in draft PR45);
- draft PR45 exact head `728d67e2480da004bfd45dff45cef96cf922e9ce` plus
  this repair: **1,849/1,849 passed**;
- no hosted GitHub Actions or production data/host access.
