# PR33 Transaction 267 — LT-AUDIT-MIG-015 / CAP-015 Wall mode

**Disposition:** GUARDED_CONTEXT_AWARE_WALL_REFERENCE_ORCHESTRATION / NATIVE_WALL_NUMERICS_UNVERIFIED / ACCEPTANCE_PENDING  
**Date:** 2026-10-19  
**Source:** Learning Thor C04/C06, Volume 01 CMD-016; Volume 02 REP-009/017/018/019, AUTH-034 migration freeze.

## Implemented command boundary

Exact `wall` plus explicit `relation_id` and one of `lane=current|formal|historical` is exposed as a strict existing relational-owner-role-guarded `POST /api/relational/wall/mode` request. There is no default inferred lane or requested backdated wall state.

- **current** delegates to pre-existing CAP-009 bounded current-status shorthand, preserving local date, latest live snapshot and source-event reference, runtime receipt verification separately from unverified wall values, and explicit currentness/source-horizon unknowns.
- **formal** delegates to CAP-009's distinct frozen formal close *reference*, not a live snapshot, preserving close date/ID and its preliminary native freeze-reference flag while refusing to equate it with complete formal wall freeze readback, numeric topology or owner acceptance.
- **historical** delegates to CAP-006's CAP-232 bounded REP-019 source-only historical inventory and preserves historical-import lane isolation, five source slots, bounded counts, UNKNOWN calendar cutoff/topology/frontier and absence of native reconstructed historical wall.

All returned C/F/I/CP/Aff/R/S/RC wall axes remain `UNKNOWN` with null numeric values pending independently source-grounded native wall replay/runtime provenance. Native receipt/reference integrity does not establish full Learning Thor source-project parity. The adapter performs **no** ingestion, screenshot decoding, Historian replay, event correction, Growth Engine, EOD, calibration, gate, consent, source/cursor/wall writes or GitHub Actions. It refuses unrecognized native schemas, cross-relation responses, false read-only assurances, unsupported numerics and unbounded historical inventories.

## Files and acceptance

Added `services/system/msc_wall_mode_command.py`; `tests/test_wall_mode_command.py` with 17 isolated mock fixtures **written, not executed**; guarded POST and route contract v1.214.0; updated build ledger and 00–255 repair register. No GitHub Actions manually launched.

**Still UNVERIFIED:** private Learning Thor C04/C06 numeric wall behavior, native historical reconstruction, full formal freeze readback, actual current packet horizon, on-host test run, full 00–255 verification, owner acceptance and unrelated CAP-224 frontend defect. Do not claim CMD-016 end-to-end wall synthesis complete.

**Next:** transaction 268 — LT-AUDIT-MIG-016 — Bias-challenge command.
