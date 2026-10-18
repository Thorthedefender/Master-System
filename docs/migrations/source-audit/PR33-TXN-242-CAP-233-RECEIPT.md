# PR33 Transaction 242 — LT-AUDIT-MIG-233 / CAP-233 Historical–Live Comparison Report

**Disposition:** IMPLEMENTED / SOURCE_PARITY_PENDING / EXECUTABLE_ACCEPTANCE_PENDING  
**Recovered contract:** REP-020 Historical-vs-Live Comparison, recovered Learning Thor forensic continuation Volume 02  
**Date:** 2026-10-18

## Source reconciliation and bounded scope

The recovered report demands calendar-locked historical and live states, gaps, gap velocity, and morphology under a read-only historical-vs-live comparison request. Existing CAP-230 REP-017 Live Wall Tracker and CAP-232 REP-019 Historical Wall provide bounded source inventories but do not verify pairing, date cutoffs, numeric support, a historical replay, or source-project result parity.

Introduces `services/relational/msc_historical_live_comparison_report.py`, a relation-verified, **redacted six-slot availability audit**. Historic imported snapshots and head seeds have the distinct `HISTORICAL_IMPORT` lane. `relationship_wall`, `events`, and `current_heads` are **LIVE_CANDIDATE_UNVERIFIED**, not certified live; general `snapshots` remain `UNCLASSIFIED_SOURCE`, not silently live or formal. Every record must be a bounded object of the correct type, and cross-relation historical rows, snapshots, events and explicitly tagged objects fail closed.

Seven recovered report obligations—historical state at cutoff, live state at matching cutoff, calendar alignment, state delta, gap inventory, gap velocity, morphology—remain explicit `UNKNOWN` in the scoped panel (or `NO_OP` unbound). No private source values, IDs, dates or measurement numbers are disclosed. Source inventory row counts do not imply gap velocity, observation or a full historical window.

The existing `GET /api/relational/dashboard/canonical` response now exposes a separate top-level `historical_live_comparison_report` without changing the required 28-section order. An accessible fail-closed comparison card checks identity, scope, ordered lanes, slot counts, seven obligations, and all read-only/anti-hindsight controls. Route contract v1.199.0 and 19 focused unexecuted regression methods document the boundary.

## Acceptance debt

Calendar-lock proof, measured historical and live states, phase-shift opt-in semantics, actual state deltas, gap velocity and morphology, coverage, decoder/source version pins, native Historian comparison execution, persist/readback, source-project behavioral parity and complete PR33 acceptance remain **UNVERIFIED**. This transaction creates a guarded UI projection, **not** a completed comparison engine or verified numerical report. No GitHub Actions started; commit is marked `[skip ci]`. Historical owner-triggered PR33 full verification run #14 remains FAILED.
