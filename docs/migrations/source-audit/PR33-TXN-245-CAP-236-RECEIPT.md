# PR33 Transaction 245 — LT-AUDIT-MIG-236 / CAP-236 Repair/Regression Report

**Disposition:** REPORT_BOUNDARY_IMPLEMENTED / NATIVE_PRODUCER_UNWIRED / SOURCE_PARITY_PENDING / EXECUTABLE_ACCEPTANCE_PENDING  
**Source:** Learning Thor C03 + repair artifacts  
**Date:** 2026-10-18

The native relational dashboard already has a relation-verified GET and guarded read-only report projections. CAP-236 contributes a distinct Repair/Regression report without changing the mandatory 28 canonical sections. Four optional relation-matched, capped and redacted sources cover repair cases, focused regression, cross-regression and pending live validation; eight required checks stay unverified. No source-producer wiring is asserted: normal GET returns explicit UNKNOWN. Historical artifacts, test-source records, and claimed PASS cannot certify a fixed defect, executed check, owner approval or freeze clearance.

Changes: `services/relational/msc_repair_regression_report.py`; `tests/test_repair_regression_report.py` (16 regression fixtures); accessible fail-closed relational UI; route contract v1.202.0; both PR33 ledgers. The separate CAP-238–243 units still own native repair routing, fixture registration, focused/cross execution, pending validation and freeze-defect control.

**UNVERIFIED:** private C03 source parity, verified native producers, reproduction, real focused/cross regression execution, result authenticity, side-effect checks, live validation, owner authority, persistence/readback, full 00–255 validation. Historical owner-run #14 remains FAILED. No Actions started; commit uses [skip ci]. CAP-224 trajectory frontend index issue remains independently open.

**Next:** transaction 246, Evidence/Provenance inspector; stop after 245.
