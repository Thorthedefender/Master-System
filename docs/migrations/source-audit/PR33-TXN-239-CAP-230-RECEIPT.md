# PR33 — Transaction 239 / LT-AUDIT-MIG-230 / CAP-230 Live Wall Tracker

**Disposition:** IMPLEMENTED / SOURCE_PARITY_PENDING / EXECUTABLE_ACCEPTANCE_PENDING  
**Recovered contract:** `REP-017 Live Wall Tracker`, intraday versioned-live report on packet update, recovered forensic audit Volume 02  
**Date:** 2026-10-16

## Foundation and source mapping

The existing CAP-221 Relationship Wall panel and native relational store expose relation-scoped wall/snapshot source inventory; CAP-216 and CAP-217 expose read-only current-head and source-horizon inventory, and the relational state endpoint supplies a bounded event inventory. CAP-230 introduces a separate report source projection, rather than adding a 29th canonical section or changing the native wall engines.

`services/relational/msc_live_wall_tracker_report.py` reports redacted availability for `relationship_wall`, `snapshots`, `events`, `data_horizons`, and `current_heads`. Each source is checked for valid shape and single-relation identity; cross-relation snapshots/events/explicit source IDs fail closed. For packet and snapshot sources the count denotes **bounded inventory rows**, not a verified complete chronology. No timestamp, wall value, raw packet, head ID, reported confidence or report text is projected.

Six recovered report obligations remain explicitly visible, `UNKNOWN` and unverified unless supported by future domain-owned validation: exact source horizon, packet chronology, decoder provenance, live delta/hold, confidence and coverage, and open cross-day branches. Live/formal/historical wall separation and currentness remain unverified regardless of source availability. Missing source reports `UNKNOWN`, populated inventory means `PARTIAL` source availability, and unbound catalog is `NO_OP`.

The canonical GET `/api/relational/dashboard/canonical` now includes a **separate top-level `live_wall_tracker_report`** object without changing the locked 28-section order, wall authority, or available write endpoints. Dedicated accessible UI verifies report schema, relation scope, source-order/counts, negative authority flags, and all six unverified report obligations before display. Tests: `tests/test_live_wall_tracker_report.py` (18 focused methods). Route contract v1.196.0.

## Acceptance debt

This is **source-availability report scaffolding**, not full REP-017 behavioral parity or a persisted versioned live report. Exact packet horizon, chronological decode, delta/hold, quantitative confidence, branch carry, replay/provenance, completeness, source-project fixture equivalence, native persistence/writeback and executable batch acceptance remain **UNVERIFIED**. No source or wall data is written. Prior verification run #14 remains failed. **No GitHub Actions were started.** Commit uses `[skip ci]`.
