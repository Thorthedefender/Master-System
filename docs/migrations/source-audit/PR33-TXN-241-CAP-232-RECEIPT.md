# PR33 Transaction 241 / LT-AUDIT-MIG-232 / CAP-232 Historical Wall Report

**Disposition:** IMPLEMENTED / SOURCE_PARITY_PENDING / EXECUTABLE_ACCEPTANCE_PENDING  
**Recovered contract:** `REP-019 Historical Wall`, source-bounded historical wall/topology/frontier; unsupported numerics remain unknown  
**Audit source:** `Learning_Thor_to_MSC_Forensic_Audit_Continuation_Volume_02.md`  
**Date:** 2026-10-17

## Source reconciliation and implemented scope

The existing relational store returns single-relation `migration_wall_snapshots`, `migration_head_seeds`, `snapshots`, `eod_closes`, and `measurement_cutovers`. These are source inventories, not sufficient evidence for a calendar-locked historical wall reconstruction. CAP-232 introduces `services/relational/msc_historical_wall_report.py` with those five source slots and six independently **UNKNOWN** obligations: historical horizon, topology, frontier, cutoff/calendar lock, model/decoder version pin, and numeric support.

Report outputs redact source row content and provide bounded inventory row counts only. They require explicit verified single-relation scope; malformed, mixed-relation, or unscoped records are rejected. Unbound source catalog uses `NO_OP`, absent sources `UNKNOWN`, empty source inventories `NO_OP` slots without valid parent result, populated sources `PARTIAL` inventory availability. Raw historical numerics, counterpart internals, source IDs, and timestamps are never copied into panel values. The report does not replay, recalibrate, perform hindsight inference, mutate history/live/formal walls, promote imported artifacts to native state, or persist a computed wall.

The existing canonical dashboard GET attaches top-level `historical_wall_report` **outside** the fixed 28-section registry. Accessible fail-closed UI verifies schema, exact source/obligation orders, relation identity, slot/count semantics and nonauthority before rendering. Route contract v1.198.0; `tests/test_historical_wall_report.py` includes 19 focused test methods.

## Acceptance debt

Behavioral parity with representative historical runs, source cutoff, source-version and decoder pinning, historical wall reconstruction, topology/frontier, numerics, measurement cutovers, time-aware provenance, replay immutability, readback, persisted/versioned report, and 00–255 postrepair executable acceptance remain **UNVERIFIED**. Prior owner-triggered verification #14 remains **FAILED**. Independent receipt does not certify a validation PASS. No GitHub Actions started; commit uses `[skip ci]`.
