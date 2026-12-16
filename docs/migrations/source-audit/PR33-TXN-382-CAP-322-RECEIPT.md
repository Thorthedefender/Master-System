# Transaction 382 — LT-FS02-CAP-322

Baseline bca1386b744c52ea8a18621636b15549a12a23b5.

`IMPLEMENTED_NONACTIVE_HYPOTHESIS_REPLAY_BOUNDARY / EXECUTABLE_AND_NATIVE_PARITY_PENDING`. Hypothesis Register v2 Library v1 matches source inventory ID and reported size; no locked version/hash. Source and Sweep 02 capability inventory distinguish retired/rescoped hypotheses from open ones and require preserving original evidence. Added generic explicit nonactive-status preflight over prediction entries before binding or writes; rejects retired, rescoped, superseded and withdrawn declarations rather than silently reopening them. Five synthetic regression methods authored, not executed. Original input unchanged; CAP-321 private-source exclusion retained. Decision: enforce replay boundary only; native versioned retirement/rescope API, persisted lifecycle history and replacement linkage not implemented; unlabeled entries and direct native writes unaudited. No personal source content copied or live mutation. Receipt `docs/migrations/source-audit/PR33-TXN-382-CAP-322-RECEIPT.md`. CAP-323 not started; no GitHub Actions.

Source: Learning_Thor_Hypothesis_Register_2026-09-29_v2.md; file_00000000a4bc81f5bb41293eed6240bd, 11242 reported bytes, Library v1.
