# PR51 batch 12 — PR37-025 feature dependency matrix

Reviewed parent `d2aaaa4bf3c43a61e3e11eb1a97c05e24fa62fe6`. Original PR37-025 implementation `acaef73041c9e8bdb19cbb6d014bd2d719cdcd44`. Minimum: invalid feature combinations rejected. Mandatory package: declarative requirements/exclusions, compatibility validation and readiness impact, including cyclic dependencies and mutually exclusive toggles. Existing declared Master subset only.

## Repair and local acceptance

A synthetic three-level declaration exposed a diagnostic inconsistency: with an enabled dependent and an enabled prerequisite missing its own prerequisite, the outer feature was incorrectly reported as declared dependencies observed. Baseline: eight of nine methods passed; the inherited-incompatibility assertion failed. Corrected the read-only diagnostic projection to propagate incompatibility through declared dependencies to a fixed point. No changes to configuration parser, admission, authority, network, feature activation, external services or host setup.

Nine of nine selected methods passed after correction (seven new, two prior methods rerun). They cover duplicate/unknown/self/contradictory/cyclic declarations; unknown enabled features and immutable graph; mutually exclusive and missing requirements; inherited incompatibility; conservative fixture readiness; prior configured-invalid combinations rejected; and static native parser/GET wiring and inheritance. Synthetic observed peer state never attests permission or host acceptance. All 16 previously selected PR37-021/022 configuration/provenance checks also passed against the new matrix blob, preserving those local closures. Total 25/25 targeted methods; zero forbidden socket/subprocess/process execution attempts in the audited fixture run. Server sources were inspected as AST only. No actual HTTP, boot, remote access, real credentials, host or CI.

PR37-025 is **LOCAL_ENGINEERING_CLOSED** for the originally declared feature matrix and diagnostic subset. Native integration, real peer readiness and host approval remain pending. Original frozen status and formal VERIFIED remain unchanged. PR37-037 remains partial: its previous four pure quarantine/validation methods do not establish native synchronization exclusion or the separate persisted rollout checks. The native synchronization witness requires importing the actual server and invoking work synchronization; that unexecuted runtime gate is not silently replaced by a pure fixture. Continue independent eligible transactions.

## Exact tested file blobs

Feature module parent blob `775cd56c5bc9677d7880ebc55d3ca45f53a660d2`; candidate replaces only the diagnostic report. The candidate's matrix blob below supersedes the historical batch 10 matrix input for the rerun of 021/022, not its original evidence record.

| Path | Git blob |
|---|---|
| services/system/msc_master_config.py | `28854d3e3b8036ee7e321c8a53204aa822eb3f0d` |
| services/system/msc_master_config_provenance.py | `6a9649f90833a3c53acceb0c400a51be8707ade2` |
| services/system/msc_master_ownership.py | `26055814070e978512000929ece40edbcb7ca4b8` |
| services/system/msc_master_feature_matrix.py | `94c376a31ca21a0d590a8b968a4c211b15d69400` |
| tests/test_pr37_feature_matrix.py | `6c7b18689a7ec925e96ba6250fdf4da2575a6c14` |
| tests/test_pr51_feature_matrix_closure.py | `1cee145a222d4c713fb60d22d81bfef9f1c76361` |
| tests/test_pr37_master_config.py | `8e1d34812018d0201d3fcb1211a552289e221b2d` |
| tests/test_pr37_config_provenance.py | `d306a6fc9bb276a336ac4a4dc2f31f1564808f26` |
| tests/test_pr51_config_transaction_closure.py | `407f1ae9265c7ff573d76da0fe87bb8d2fe87a13` |
| server.py | `496cf48dabbf7234a88f02d12462665d04e05434` |
| server_integrated.py | `9974a16ab60a241c6eb58753c260f5a80004aa72` |
| server_attention_integrated.py | `2f768b3d258f473ff947d05fa44cfbe5f39fa8e3` |
| server_runtime.py | `4cf40e34368b3611a06edc879b6f09829e5d89e3` |
