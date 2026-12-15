# Transaction 320 — LT-FS02-REBASE-004

## Baseline and scope

- PR33 integrated into main at 10f7fd55e30207a058ec9489c3e5377266fa69ec following run #18. The frozen CAP-254 Historian cursor, transaction 91 source candidates, transaction 289 GAP-015 acceptance boundary, and existing native receipts remain unchanged.
- This is a historical reconstruction head-integrity check; it is not replay, evidence ingestion, live head selection, or final migration acceptance.

## Source reconciliation

The committed Sweep-02 inventory lock contains the two intended paths under /Learning Thor/Historical Reconstruction/:

| Source | Locked version | Locked size | Retrieval result |
|---|---:|---:|---|
| Historical Reconstruction Current Head.json | 5 | 1670 bytes | Same-title version 1 with different file ID; exact locked version not visible |
| Thor-Els Historical Reconstruction CURRENT.md | 8 | 121234 bytes | Same-title version 1 with different file ID; exact locked version not visible |

A scoped search for the locked file IDs/versions returned no results, and exact reads reported those files were not visible. This does not establish that the locked originals no longer exist. The lock rows supply metadata, not independent byte hashes for these two documents. The accessible text is not a verified reproduction of the locked bytes.

Only the following cursor declarations were extracted from the retrieved text; no private source narrative, wall coordinates, relationship claims, or other payload are reproduced here.

| Cursor field | Retrieved JSON pointer | Retrieved CURRENT terminal section 213 |
|---|---|---|
| Complete through | 2025-11-16 EOD | 2025-11-16 EOD |
| Visible through | 2025-11-17 ~00:00 boundary | 2025-11-17 ~11:42 PARTIAL |
| Next ingest | 2025-11-17 | 2025-11-17 continuation |

The terminal explicit cursor is later than the pointer's approximate boundary. CURRENT's introductory heading is older than its terminal cursor. The comparison supports an **observed stale pointer** in the retrieved copies, not a verified new canonical source version or inferred completion of Nov17. It does not replace the Oct20 frozen audit-time receipt or assert completeness of any intervening material independently of the source.

## Destination change

- Offline `assess_historical_reconstruction_head` in `services/migrations/msc_learning_thor_reconstruction_head_reconciliation.py` compares bounded UTF-8 source bytes supplied by an operator with the supplied inventory paths, file/version identity, byte sizes and independent digest when present.
- JSON identity and updated-through fields are explicit. CURRENT must provide the final explicit updated-reconstruction-cursor section; a missing or invalid final block does not fall back to an older section or header. Duplicate fields, contradictory dates and partial cursors skipping their continuation are rejected.
- Reports missing sources, version/size and digest mismatches, unknown order, pointer lag, conflicts, or matching declarations. A matching supplied digest is not owner authorization. The result never selects a native head, rewrites a receipt, claims source parity or later completeness, or mutates historical/live/evidence state. No new route or parallel native resolver.
- Existing CAP-254 resolver remains frozen to its committed source scope. New source-specific native reconciliation requires owner-reviewed source identities, exact bytes, and independent readback. No source files changed.

## Verification

11 isolated synthetic unit tests passed locally using only the two new files. Tested Git blob SHA identities:
- module: 953ac5265d44d69c5faee7770cfeb59683b4913d
- tests: e86ae5a5d98a3bf5a8e9f10e7ae39d0bdee0f580

The local test was not a full-repository or private-source byte replay. No GitHub Actions were manually triggered for this transaction. No acceptance items (297–316) or future transaction 321 were closed.

Disposition: OBSERVED_STALE_POINTER / SOURCE_VERSION_MISMATCH / NATIVE_PROMOTION_BLOCKED.
