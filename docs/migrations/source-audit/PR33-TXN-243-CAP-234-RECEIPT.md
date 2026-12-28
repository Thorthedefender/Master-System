# PR33 Transaction 243 — LT-AUDIT-MIG-234 / CAP-234 Prediction Register Report

**Disposition:** IMPLEMENTED / SOURCE_PARITY_PENDING / EXECUTABLE_ACCEPTANCE_PENDING  
**Recovered contract:** REP-021 Prediction Register, Learning Thor forensic continuation Volume 02  
**Date:** 2026-10-18

## Foundation and implementation

REP-021 is an append-only prediction experiment report, requiring a preregistered claim, evidence cutoff, falsifier, outcome, score/error and resolution status. MSC already implements native CAP-191 `PredictionRegisterEngine` and a read-only scoped query endpoint, but the canonical dashboard did not surface that native inventory. This implementation adds a bounded, redacted and separate CAP-234 report, **not a 29th canonical section**, while retaining source authority with the native register and scoring engines.

- `services/relational/msc_prediction_register_report.py` inspects two distinct verified relation-scoped source lanes: `prediction_register_entries` (native CAP-191 bounded inventory) and `forecasts` (context only, **not prediction outcomes**). Bad types, unscoped or mixed-relation rows fail closed. The two integer counts are **bounded inventory rows**, never complete prediction totals, calibrated scores, current experiment results or resolution statistics.
- GET `/api/relational/dashboard/canonical` enriches its already verified single-relation in-memory snapshot using `RELATIONAL_CAP191_PREDICTIONS.list_entries(relation_id, limit=200)`; no mutation, scoring, proof promotion, or report storage is performed. Unbound catalog does not query/register data.
- Seven report obligations remain explicitly `UNKNOWN` (or `NO_OP` in the unbound catalog): frozen claim, evidence cutoff, falsifier, naturalistic outcome, scoring/error, resolution status, append-only integrity. Even native register row presence is not a per-entry authenticity or behavioral parity result. All claim text, evidence, timestamps, scores, IDs and private metadata are hidden.
- Dedicated accessible read-only card with strict schema/order/scope/status/non-authority contract checks; route contract v1.200.0; 16 unexecuted focused regression test methods; ledger and repair-register followup.

## Pending validation

Not verified: full source-project behavioral parity, per-entry native verification, score/outcome correctness, frozen cutoff semantics, hit/miss falsifiers, append-only record integrity, inventory completeness beyond bounded 200, historical/live separation, authenticated persistence/readback or post-repair 00–255 executable acceptance. Prior owner-triggered verification run #14 remained FAILED. No GitHub Actions started; commit uses `[skip ci]`.
