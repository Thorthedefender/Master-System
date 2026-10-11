# PR33 Transaction 236 — LT-AUDIT-MIG-227 / CAP-227: Unknowns/Confidence Panel

**Disposition:** IMPLEMENTED / SOURCE_PARITY_PENDING / EXECUTABLE_ACCEPTANCE_PENDING  
**Canonical source:** `GE_Dashboard_Schema.json` / `LT-GE-DASHBOARD-SCHEMA-1.2`  
**Panel:** `UNKNOWNS_AND_CONFIDENCE` (canonical section 24)  
**Date:** 2026-10-11

## Foundation reconciliation

The source dashboard requires a dedicated Unknowns/Confidence panel. CAP-186's `services/fabric/msc_uncertainty_preservation.py` owns interpretation-policy safeguards: partial/censored/missing evidence is not negative evidence. CAP-139's `services/relational/msc_confidence_strengthening_under_hold.py` owns bounded qualitative confidence evaluation, separate from counterpart state and structural center/floor movement. Neither subsystem is replaced, invoked or mutated by this CAP-227 presentation slice.

## Bounded implementation

- Adds `services/relational/msc_unknowns_confidence_panel.py` with exactly one opaque `unknowns_and_confidence` source slot, accepted only for an explicitly verified single matching relation, and rejects malformed or explicitly cross-relation source objects.
- The only exposed data are source-availability states and top-level source-key counts (not the number of unknowns, source packets, or confidence values). Raw uncertainty, unknowns, confidence scores, personal data, and embedded claims are never disclosed.
- Unbound catalog -> `NO_OP`; missing -> `UNKNOWN`; empty source -> `NO_OP` slot / unverified `UNKNOWN` panel; populated source -> `PARTIAL` source presence. Neither state validates completeness, truth, directional interpretation or confidence calibration.
- Wires canonical dashboard section 24 and a dedicated accessible read-only UI on existing `GET /api/relational/dashboard/canonical`. Frontend checks canonical schema/order, source identity, scope, field-audit match, slot counts, redaction, and explicit nonpromotion flags, failing closed for invalid contracts.
- Adds 16 focused test methods, relational route contract v1.193.0, independent forensic receipt and ledger reconciliation.

## Unverified acceptance debt

Source-project parity, exhaustive gap inventory, missingness coverage, independent source lineage, censoring and conflict adjudication, calibrated confidence values, directionality, historic/live split, native CAP-186/CAP-139 execution, persistence, writeback, and full post-repair executable 00–255 verification remain **UNVERIFIED**. Dashboard output is model-derived presentation, **not** new evidence or a promotion of missing data to negative evidence. **No GitHub Actions were started**; commit uses `[skip ci]`.
