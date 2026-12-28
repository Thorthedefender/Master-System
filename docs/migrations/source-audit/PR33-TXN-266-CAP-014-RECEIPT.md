# PR33 Transaction 266 — LT-AUDIT-MIG-014 / CAP-014 Timeline-only mode

**Disposition:** GUARDED_BOUNDED_NATIVE_CHRONOLOGY_INSPECTION_AND_ANNOTATION / WALL_FROZEN / FULL_SOURCE_TIMELINE_PARITY_UNVERIFIED / ACCEPTANCE_PENDING  
**Date:** 2026-10-18  
**Source:** Learning Thor C04/C06, Volume 01 CMD-015, Volume 02 bitemporal/runtime invariants and AUTH-034.

## Boundary

The exact `timeline-only` command is exposed through existing relational owner-role guarded POST `/api/relational/timeline/only` with two strict modes:

- `inspect`: bounded ascending EventTime view of existing native `evidence_events`, with EventTime, AvailableToEngineAt, IngestedAt, tier/origin, source hash, runtime-eligibility, UTC-offset-aware clock check, optional explicitly timezone-aware knowledge cutoff, deterministic ingest-sequence tie break, and visible truncation/coverage uncertainty. Both actual ingestion and availability must be at or before a supplied knowledge cutoff. No source text is returned. The inspection path does not even create a command-owned table.
- `annotate`: only with literal `confirm_annotation=true`, existing same-relation native event ID, nonempty bounded owner annotation, and request ID. Append-only native SQLite annotation receipt pins exact event time/ingestion/source lineage and SHA-256 hashes, deduplicates exact retries and rejects conflicting requests. On readback SHA-256 is rechecked; annotation UPDATE/DELETE are blocked with native SQLite triggers. It never rewrites the evidence event or counts annotations as source anchors. The service does not run semantic reconciliation or relocate incorrect source timestamps.

This is the safe portion of source CMD-015: an already-imported event chronology view and review annotation. It is **not** full historical screenshot/text ingestion, automatic timeline rebuilding, event-attribution verification, chronology correction or complete source-project parity. Unknown clocks, unseen/unimported events and pagination beyond the bounded limit remain unsupported/UNKNOWN. All wall (live/formal/historical), EOD, calibration, gate, consent, prediction, Growth Engine and replay engines remain untouched.

## Files and acceptance

Added `services/system/msc_timeline_only_command.py`, 15 isolated SQLite fixture methods in `tests/test_timeline_only_command.py` (written, **not executed**), guarded route, route contract v1.213.0, ledger and repair register update. **No GitHub Actions manually triggered.** Native on-host execution, chronology semantics against private Learning Thor packets, source-cursor reconciliation and owner acceptance remain pending. Earlier 00–255 verification and unrelated CAP-224 Trajectory JS failure remain separate pending gates.

**Next transaction: 267 — LT-AUDIT-MIG-015 — Wall mode.**
