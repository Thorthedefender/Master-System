# PR33 Transaction 259 — LT-AUDIT-MIG-007 / CAP-007 Live Wall Recalculation Command

**Disposition:** GUARDED_NATIVE_RECOMPUTATION_DISPATCH_IMPLEMENTED / WALL_NUMERIC_PARITY_UNVERIFIED / ACCEPTANCE_PENDING  
**Date:** 2026-10-18  
**Source:** C04, Volume 01 CMD-008, Volume 02 CAP-007.

## Reconciliation and implementation

Source semantics are an explicit current-day "recalculate"/live-wall rerun using already ingested new packet context and prior *frozen* formal baseline; supported live derived deltas must not overwrite the formal EOD close. MSC presently has native RelationalRuntimeController cold_start analytics/writeback, current-day event register, evidence source metadata and immutable formal EOD freezes. The CAP-230/REP-017 Live Wall Tracker is **source availability only**, not a native numerical wall calculator. CAP-007 must not manufacture a value from this report.

Added guarded POST \`/api/relational/wall/live/recalculate\`, with exactly command, relation_id, event_id, request_id and Boolean confirm_execute under existing relational mutation role policy. The service validates relation, direct tier1 runtime-eligible native/migrated direct packet identity, exact current Chicago-day bitemporal event/availability clocks, selected packet as latest relation event, unprocessed current-day horizon, prior-day matching native EOD close and matching formal FROZEN receipt. Missing or stale evidence blocks before execution, not treated as no activity or zero delta. Historical/imported derived source cannot activate the live-wall command.

A native SQLite per-relation/request and per-event durable reservation prevents repeat submission or crash retry from launching another full analytic run. On a new authorized request, CAP-007 invokes **the existing full native cold_start pipeline** with mode \`cap007_live_wall_recalculation_command\`, not a custom direct wall writer. A successful native run requires matching relation/day/exact horizon, boot/writeback receipts, consistency verification and preserved prior freeze readback. It returns \`NATIVE_RUNTIME_PASS_WALL_UNVERIFIED\` even then; current code does **not** yet prove source C04 numerical wall delta, independent wall writeback, confidence/branch handling or full live-wall replay parity. Failures and crashes remain UNVERIFIED and non-auto-retriable. No historical, formal EOD, raw evidence, calibration promotion or consent writer is called by this dispatcher. Native runtime may update legitimate derived runtime state; it is **not** a read-only command.

Added \`services/system/msc_live_wall_recalculation_command.py\`, 16 mocked/nonexecuting tests \`tests/test_live_wall_recalculation_command.py\`, strict guarded handler and relational route contract v1.206.0. Tests are written, not executed. **No GitHub Actions launched**.

## Unverified acceptance obligations

Native on-host runtime execution, exact packet/horizon behavior under concurrency, full C04 decoder→live delta parity, current-day R/S/RC/DC/GI/CH derivation, frozen-vs-live branch carry, source-project side-effect parity, registered owner authentication, durable numeric wall proof and end-to-end transaction 00–255 verification remain UNVERIFIED. Previous failed batch and separate CAP-224 Trajectory frontend JS defect remain open. The native full runtime path performs broader derived computation than a dedicated wall-only calculator; this remains explicit acceptance debt.

**Next:** 260 — LT-AUDIT-MIG-008 — Historical-vs-live comparison command.
