# PR #33 transaction 283 — GAP-009

**Disposition:** FORMALLY_DISPOSITIONED / OPEN_RS_CAL_V03_SOURCE_LIMITATION  
**Severity:** MEDIUM

Source: Learning Thor forensic audit continuation volume 02 §25 GAP-009 and VER-014 (version/supersession lineages); companion coverage ledger row 283. VER-014 reports the recovered R/S threshold calibration sequence 0.1 → 0.2 → 0.4 → 0.5 → 0.6 → 0.7 → 0.8, with v0.3 absent from the surviving index. This is a reported sequence, not independent verification of every version's definition or a claim that v0.3 never existed. No authorized external copy of v0.3 was supplied. Intermediate threshold semantics, exact historical behavior, existence and promotion history of v0.3 remain UNKNOWN.

The CAP-133 native threshold engine now exposes a read-only `rs_calibration_v03_source_gap()` descriptor and refuses evaluation from an exact missing-version source lineage identifier (LT-RS-CAL-0.3, v0.3, or 0.3, case-insensitive after whitespace trimming), even when that lineage claims legacy promotion. The guard is scoped to the R/S threshold evaluation path, not a global version-number ban, and does not reject unrelated measurement architecture LT-MUAC-0.3_R6. The existing archival source-lineage registry is unchanged; a claim in it is not proof of recovered semantics. Existing other-version threshold behavior is unchanged. No threshold values, interpolated/back-solved regions, synthetic v0.3 definition, live profile or source lineage changes are introduced. This guard does not certify unrelated runtime routes or retroactively validate existing receipts.

Recovery: obtain an authorized exact external copy if required, preserve original bytes, hash and source/version provenance locally, independently verify definition and lineage, and submit through existing owner-reviewed native migration and calibration validation/promotion boundaries. Do not treat a filename, hash claim, neighboring definition, recovered output or historical promotion assertion as sufficient. A subsequent evidence-backed transaction must explicitly review the guard and any recovered source before permitting v0.3 evaluation. No automatic activation or bypass.

Keep GAP-009 open in acceptance reconciliation. Checked transaction denotes formal disposition, not recovered source or verified parity. Transaction 284 untouched.

Validation: four regression fixtures added to `tests/test_rs_threshold_calibration.py`, not executed. No GitHub Actions.
