# PR33 Transaction 248 — LT-AUDIT-MIG-239 / CAP-239 Regression Fixture Registry

**Disposition:** IMPLEMENTED_NATIVE_BASELINE_REGISTRY / PRIVATE_SOURCE_PARITY_PENDING / RUNNERS_PENDING  
**Source:** Learning Thor C03 regression fixture registry  
**Date:** 2026-10-18

## Reconciled foundation

CAP-238 provides deterministic local-fault routing to eight MSC subsystem owners and planned regression scope but explicitly does not register, execute, or approve tests. This CAP-239 receipt provides the missing native baseline fixture catalog, not CAP-240/241 runner execution or approval.

## Registered definition inventory

`services/system/msc_regression_fixture_registry.py` provides a deterministic catalog with one source-confirmed checked-in test module per owner. The following eight source paths and blob identities were inspected on the current PR33 branch:

- `INGEST`: `tests/ingest/test_ingest_workflow_lifecycle.py` — Git blob `b8a2d2bc7d8ab0301692a752684be2f649db3748`
- `RELATIONAL`: `tests/test_relational_runtime.py` — Git blob `31c5b9493dc6b9112c17d333d0011a42d12a8090`
- `IDENTITY`: `tests/test_identity_store.py` — Git blob `21ed52b51b65738b598db8da7fe2cf90d6ea83b8`
- `LEARNING`: `tests/test_learning_runtime.py` — Git blob `c254b0a24aa10ed8e1626501bceaccb322e93270`
- `PROVENANCE`: `tests/ingest/test_provenance_lineage_graph.py` — Git blob `cda6bc9e0d13b79dbc173671d51eae70da2b6842`
- `RUNTIME`: `tests/test_canonical_routes.py` — Git blob `00eddda2cfbf841db730afb1ebe44f749b8507e9`
- `MIGRATION`: `tests/test_migration_runtime.py` — Git blob `3b13a1b99f5b49557c4b56feb3751a6be3fc15fa`
- `CONNECTOR`: `tests/test_secure_connector.py` — Git blob `4776c1977e81d9beb956781d873086106055937d`

Each static definition includes an exact local-owner/fixture family, reference to its test module path, Git blob identity pin, planned cross-regression scope, nonexecution/owner-gate indicators and explicit C03 parity uncertainty. File inspection is bounded at 2 MB; missing, overlarge, unreadable or drifted test files fail closed. Git SHA-1 object matching verifies unchanged repository bytes **only**; it is not source authenticity, successful test results or source-project fixture parity. No private corpus samples are registered.

Read-only `GET /api/repair/fixture-registry` and a three-label CAP-238 routing preview expose only baseline catalog metadata. Dedicated `tests/test_regression_fixture_registry.py` contains 25 regression methods including pin drift/size checks, safety review, nonexecution assertions and narrow API wiring. No fixture content is displayed, imported or run.

## Open acceptance

Actual private Learning Thor C03 fixture reproduction and parity, complete fault/cross-domain coverage, native owner decisions, CAP-240/241 executable regression runners, real result receipt verification, live validation, freeze disposition, durable registry extension and full PR33 acceptance remain **UNVERIFIED**. Historical owner-triggered verification run #14 remains **FAILED**. No GitHub Actions were launched; commit uses `[skip ci]`.

**Next:** transaction 249 — Focused regression runner. Stop after 248.
