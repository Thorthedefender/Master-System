# Transaction 365 — LT-FS02-CAP-305

Baseline 46fc427ade494850de851694c790f08b1752b2f3; Action Sensor / Relationship.

`IMPLEMENTED_DECLARED_PERSONAL_CONSTRAINT_RETURN_EXCLUSION / EXECUTABLE_AND_NATIVE_PARITY_PENDING`. Locked Daily Growth Tracker 2026-09-12 v2 and Live Wall Tracker 2026-09-12 v10 retrieved by exact version and matching file ID/reported size; lines 628 and 418 respectively distinguish constraint-bearing returns from state-bearing returns. Added exact ConstraintReturn provenance exclusion to shared evidence guard and merged-channel decoder; packet and observation paths and inspected evidence/action-observation writers use shared guard. Ordinary explicit boundary and gate-effect fields remain unaffected by this new guard when not carrying excluded provenance. No inferred personal constraints, reasons, willingness, consent, scoring, activity acquisition or mutation. Seven synthetic regression methods authored, not executed. Decision: exclude declared personal constraint-return authority rather than infer reasons for another person's boundaries; explicit restrictions remain distinct from positive state. StateReturn guard unchanged. Unlabeled provenance, direct decision writes, existing records and downstream paths unaudited; original constraint-update parity not implemented. Receipt `docs/migrations/source-audit/PR33-TXN-365-CAP-305-RECEIPT.md`. CAP-306 not started; no GitHub Actions.

Locked sources:
- Daily Growth Tracker 2026-09-12.md, file_00000000413481f58cda81fde4503516, v2, 47111 reported bytes, line 628.
- Live Wall Tracker 2026-09-12.md, file_00000000efac81f5b4533075d4762e21, v10, 81986 reported bytes, line 418.

Exact version retrieval succeeded; independent byte hash not supplied. No personal source examples copied. CAP-304 exclusion unchanged. Generic gate-effect fields and explicit boundary statements are not newly classified as ConstraintReturn by this guard.
