# PR33 Transaction 258 — LT-AUDIT-MIG-006 / CAP-006 Available Historical Wall command

**Disposition:** IMPLEMENTED_BOUNDED_READ_ONLY_COMMAND / HISTORICAL_WALL_RECONSTRUCTION_UNVERIFIED / ACCEPTANCE_PENDING
**Date:** 2026-10-18
**Source:** Learning Thor C05; Volume 01 CMD-007; Volume 02 CAP-006.

## Reconciliation and implementation

CAP-232 / REP-019 already inventories the relation-scoped historical source slots (migration wall snapshots, migration head seeds, ordinary snapshots, EOD closes and measurement cutovers). Its contract explicitly marks historical horizon, topology, frontier, calendar cutoff, model/decoder pin and numeric support UNKNOWN. The corresponding native Historian has separate outcome-blind, source-bounded and cursor evidence/receipt methods; these do not in isolation prove the exact historic wall and may write native historian receipts. CAP-006 does **not** silently execute those or promote legacy migration source references into historical/live authority.

New exact command \`Run the available historical wall\` at guarded POST \`/api/relational/historian/available-wall/command\` requires exactly \`command\` and \`relation_id\` with the existing relational device role policy. The handler calls only \`RELATIONAL_STORE.state(relation_id, limit=200)\`, then the existing read-only \`build_historical_wall_report\`. It verifies the source report schema, single relation and CAP-232 authority guardrails, redacts raw source rows, enforces per-slot inventory bound and distinguishes imported historical *references* from unclassified/native source inventories. It never returns raw content, imported wall numbers, names, times or unknown frontier/topology as facts.

If imported source rows exist, the command reports \`HISTORICAL_IMPORT_REFERENCES_AVAILABLE_UNVERIFIED\`; otherwise \`HISTORICAL_WALL_CONTEXT_UNKNOWN\`. Both have \`historical_wall=None\`, topology/frontier/horizon UNKNOWN, no calendar cutoff lock or completeness claim, and no mutation, source/evidence upgrade, replay or consent change. A user may safely interrogate available native historical references without a fabricated wall.

Files: \`services/system/msc_available_historical_wall_command.py\`, \`tests/test_available_historical_wall_command.py\` (14 nonexecuting mock fixtures), guarded server route and relational route contract v1.205.0. No GitHub Actions manually started; new fixtures are prepared, not recorded as having passed.

## Acceptance debt

True date-bounded historical reconstruction, topology/frontier, native source and decoder pinning, C05 behavioral parity, source-sample completeness, supported numeric historical wall, persistence/readback of computed wall, proper owner acceptance and full PR33 verification remain UNVERIFIED. Existing CAP-224 trajectory panel frontend defect and failed prior owner-triggered validation remain separate.

**Next:** Transaction 259 — LT-AUDIT-MIG-007 / CAP-007 Live wall recalculation command.
