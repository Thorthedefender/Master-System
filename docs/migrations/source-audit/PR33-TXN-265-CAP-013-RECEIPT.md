# PR33 Transaction 265 — LT-AUDIT-MIG-013 / CAP-013 Recalibrate Command

**Disposition:** GUARDED_CALIBRATION_ARCHAEOLOGY_REQUEST_IMPLEMENTED / NO_NEW_REPLAY_OR_PROMOTION / PARITY_UNVERIFIED / ACCEPTANCE_PENDING  
**Date:** 2026-10-18  
**Source:** Learning Thor C03/C13, Volume 01 CMD-014 and Volume 02 REP-024; migration freeze AUTH-034.

## Bounded delivery

Exact `recalibrate` is a confirmed relation/request-scoped POST behind the existing native relational role gate. It pins an immutable source Learning Thor promoted lineage using native CAP-197 lineage checks, optional *previously recorded* CAP-197 candidate and CAP-198 replay validation IDs and their native integrity verifiers, and the native CAP-199 current head **read-only**. A relation/request-idempotent SHA-256 readback-verified review record is stored separately. Reuse returns the original immutable snapshot even when other current heads advance. The response is redacted: no raw calibration payload, source body, private anchor history or fixture output.

No new candidate, residual, anchor, calibration replay, version, head, wall, formal EOD, evidence, consent, gate, model promotion or source revision is created. A pre-existing verified validation receipt is described as a *receipt-internal claim*, not independently reproduced historical parity or authorization. No owner approval or freeze clearance is inferred. Missing/invalid/cross-relation candidate/validation pins block. The narrow command is NOT an automatic recalibration capability and does not supplant original CAP-197/198/199 governed native lifecycle.

Files: `services/system/msc_recalibrate_command.py`, strict `POST /api/relational/runtime/recalibrate-command`, `tests/test_recalibrate_command.py` with 12 isolated SQLite/mock fixtures **written, not executed**, relational contract v1.212.0 and ledger/register update. GitHub Actions **not run**.

## Acceptance debt

Owner must verify private source semantics, decide if freeze permits subsequent changes, provide real eligible anchors/old-new parameters, run native historical replay and independent parity checks, and separately authorize append-only promotion after compatible validation. The original 00–255 batch remains unaccepted; CAP-224 frontend defect remains separately tracked. No regression suite, live runtime or external validation run was claimed.

**Next transaction:** 266 — LT-AUDIT-MIG-014, Timeline-only mode.
