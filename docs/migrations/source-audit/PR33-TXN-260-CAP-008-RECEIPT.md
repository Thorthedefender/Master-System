# PR33 Transaction 260 — LT-AUDIT-MIG-008 / CAP-008 Historical-vs-Live Comparison Command

**Disposition:** IMPLEMENTED_GUARDED_NATIVE_RECEIPT_COMPARISON / SOURCE_BEHAVIORAL_PARITY_UNVERIFIED / OWNER_ACCEPTANCE_PENDING  
**Date:** 2026-10-18  
**Source:** Learning Thor C06, Volume 01 CMD-009 and Volume 02 CAP-008 / CO-007 / CO-051.

## Native capability reconciliation

Existing CAP-233/REP-020 is a source-availability inventory and explicitly **not** a calendar-locked historical-live comparison; it cannot invent missing matched states, gaps, velocity or morphology. Existing RelationalHistorian, however, owns append-only native calendar-alignment, direct matching-coordinate gap, two-gap velocity and descriptive morphology records with independent *read-only verify* methods. CAP-008 connects them without initiating any writer/calibration/replay method or minting ungrounded historical states.

**New command:** POST \`/api/relational/historian/historical-live/compare\` with exact keys \`command\` and \`relation_id\`, or those two plus \`historical_date\` and \`live_date\` (both ISO calendar days). Accepted phrases: \`compare historical vs live\` and \`look at the comparison\`. Relational owner/developer role gate inherited. Explicit calendar dates must have historical year earlier and the exact same month/day; no implicit phase shift. Absent dates, it considers only the latest **already persisted** native alignment—not a guessed or newly created source. An invalid latest candidate blocks rather than falling back to older history.

The command reads a single relation's CAP-233 source inventory capped at 200 rows per list, validates schema and nonauthority boundaries, and redacts raw rows and opaque source data. It separately reads previously persisted native Historian alignments, gap calculations, gap velocities and morphology, checking full native verification per component before exposing its identifiers and supported numeric coordinate differences. Missing/unverified components remain \`UNKNOWN\` and never become zero or no-change evidence. Supported native gap formula is \`C(d) - H(d)\`, supported native velocity \`ΔC(d) - ΔH(d)\` (not automatically normalized per day), and morphology is descriptive only. Cross-relation, stale/tampered receipt and mismatched calendar pairs cannot silently authorize comparison. Native receipt verification is **internal consistency**, not global source completeness or private C06 parity.

New \`services/system/msc_historical_live_comparison_command.py\`, 19 mocked/nonexecuting unit test methods in \`tests/test_historical_live_comparison_command.py\`, guarded HTTP dispatcher and route contract v1.207.0. Existing 28-section dashboard contract is unmodified, and no historical/live/formal/source/consent/calibration state is written by this command. Tests are written, not executed. **No GitHub Actions launched.**

## Unverified acceptance

Complete source inventory, true bitemporal horizon and snapshot origin, source-era result parity, native on-host verified calendar selection, numeric R/S/RC/DC/GI/CH parity, morphology semantic fit, missing-observation handling, end-to-end output timing, UI proof, owner authentication/acceptance and previous postrepair 00–255 validation remain **UNVERIFIED**. CAP-224 Trajectory JS index defect and earlier owner-triggered FAILED verification #14 remain separate.

**Next:** transaction 261 — LT-AUDIT-MIG-009 — Current-status shorthand.
