# PR33 Transaction 261 — LT-AUDIT-MIG-009 / CAP-009 Current-Status Shorthand

**Disposition:** IMPLEMENTED_BOUNDED_READ_ONLY_STATUS_ORCHESTRATION / SOURCE_PARITY_PENDING / EXECUTABLE_ACCEPTANCE_PENDING  
**Date:** 2026-10-18  
**Source:** Learning Thor Volume 01 CMD-010; Volume 02 C01/C04/C06, CAP-009 and CO-008.

## Scope and implementation

Recovered intent of \`show me where we're at\` / \`where are we at?\` / \`status\`: summarize current heads, wall, Conversation Meter, open branches and unresolved unknowns without re-running Growth Engine, recalibration or formal EOD. The existing native runtime head, EOD formal freeze, snapshot inventory, today-scoped CAP-179 Conversation Meter and cross-day branch manager exist, but the canonical dashboard's CAP-216/CAP-221/CAP-230/CAP-227 panels are **source inventories** and cannot certify live state from section presence. CAP-009 composes only read-only, explicitly classified native source references rather than claiming an all-good live report.

New exact-fields POST \`/api/relational/status/shorthand\` with \`command\`, \`relation_id\` under existing relational device role policy. Accepted phrases include \`status\`, \`where are we at?\`, \`show me where we're at\`, and \`show current status\`. A timezone-aware America/Chicago clock selects **today**, and every source is limited to the provided relation.

The command inspects persisted runtime head and optionally verifies native runtime consistency without starting a run. It keeps the latest frozen formal EOD only if a native matching FROZEN receipt exists, separately identifies a today-dated snapshot explicitly marked \`live\` as a **candidate reference**, and reports bounded runtime event pointers without copying event contents or interpreting missing messages. Today-only CAP-179 meter is included only after independent receipt verification; verified meter receipt still has an unverified *current packet horizon*. Open branch inventory is limited to 200 registered OPEN branches, redacts private details, and cannot prove complete coverage or relational intent. Every category has a distinct source/verified/unknown status, and deterministic prose summarizes those statuses without inferred counterpart state.

Native \`verify_consistency\` on the latest runtime run establishes internal readback only; no source-project semantics, current numeric live-wall delta, complete packet horizon, model parity or new source truth is certified. Missing/older evidence never becomes a zero, no-contact, negative inference or consent. The 28-section dashboard registry is unmodified. No Growth Engine, EOD, wall, meter evaluation, calibration, event, or branch mutator is invoked.

Files: \`services/system/msc_current_status_shorthand.py\`, \`tests/test_current_status_shorthand.py\` (**17 focused mock + isolated SQLite tests, not executed**), strict handler and relational route contract v1.208.0, ledger and repair register. No GitHub Actions launched.

## Outstanding acceptance

Live on-host native status readbacks, exact source head currentness, source-event bitemporal and packet horizon parity, quantitative wall reconstruction, meter horizon parity, complete branch coverage, private source C01/C04/C06 behavior, owner authentication and acceptance and the previous postrepair 00–255 executable verification remain UNVERIFIED. Previously FAILED validation #14 and separately identified CAP-224 Trajectory JS index issue are not resolved by this command.

**Next:** transaction 262 — LT-AUDIT-MIG-010 — Packet auto-ingest shorthand.
