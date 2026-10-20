# PR33 Transaction 264 — LT-AUDIT-MIG-012 / CAP-012 Repair Command

**Disposition:** GUARDED_DURABLE_REPAIR_CASE_INTAKE_IMPLEMENTED / REPAIR_NOT_EXECUTED / SOURCE_PARITY_UNVERIFIED / ACCEPTANCE_PENDING  
**Date:** 2026-10-18  
**Source:** Learning Thor C03/C13; Volume 01 CMD-013 and Volume 02 CAP-012.

## Scope and implementation

Source command \`repair\` / \`create a repair log\` describes source-grounded local fault isolation, minimal patch, regression and immutable receipt, without recalibrating unrelated models. The pre-existing native CAP-238 local fault router offers non-executing owner/scoping triage; CAP-239 static fixture pins, CAP-240 focused regression CLI/preview, CAP-241 cross-regression CLI/preview, CAP-242 pending live validation and CAP-243 migration freeze defect register are separate, explicitly approval-gated systems. CAP-236 report is a **source-only audit**, never a PASS. In particular, CAP-240/241 do not expose HTTP test execution.

Added guarded \`POST /api/relational/runtime/repair-command\` behind existing relational device role policy with **exact fields** \`command\`, \`relation_id\`, \`request_id\`, \`subsystem\`, \`fault_kind\`, \`reproduction\`, \`defect_description\`, \`source_ref\`, and literal \`confirm_log=true\`. The command writes a bounded, explicit relation/request-scoped native SQLite repair case. It stores source reference and original defect report with SHA-256 payload binding, preserves source claim as unverified, and returns a redacted case ID/hash rather than any secret/log content. Retries are idempotent and conflict if the same request binds to different facts. Persisted cases are re-verified by hash on replay; tampering fails closed.

Before storing a *new* case, CAP-012 calls the non-executing CAP-238 local fault router and **preview** functions of CAP-240/241 to snapshot local owner, candidate fixture pin state and neighboring regression plan. It checks preview safety invariants and never calls \`execute_focused_regression\` or \`execute_cross_regression\`, shell, GitHub Actions, decoder, calibration or runtime-wall mutation. Missing/untrusted source, claimed reproduction, fixture availability or reported results cannot mark the fault fixed, an owner approval, live validation passed, or release the migration freeze. Safety-related problems remain in explicit manual/owner review.

Files: \`services/system/msc_repair_command.py\`; \`tests/test_repair_command.py\` (19 isolated SQLite/mocked fixtures, prepared but not executed); strict guarded route; contract v1.211.0; ledger and repair register. No GitHub Actions manually launched.

## Acceptance debt

A real source-backed reproduction, patch to the smallest authorized layer, focused and cross-regression execution and receipts, live validation, CAP-243 independent freeze-defect disposition, authenticated owner review, C03/C13 behavioral parity and the pending 00–255 postrepair verification remain **UNVERIFIED**. Transaction 264 implements repair **case orchestration/intake**, not an actual automatic code fix. This is the smallest migration-freeze-safe command boundary; additional permissions and grounded defect evidence are necessary before any real repair.

**Next:** transaction 265 — LT-AUDIT-MIG-013 — Recalibrate command.
