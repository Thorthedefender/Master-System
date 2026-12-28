#!/usr/bin/env python3
"""Read-only reconciliation of PR51's frozen handoff and reviewed evidence reports.

This is a documentation index, not a test runner or acceptance decision.
It reads only the fixed documentation files and emits JSON to stdout.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path, PurePosixPath
import re

DOCS = Path(__file__).resolve().parents[1] / "docs/planning/pr37-follow-up"
INVENTORY = "UNFINISHED_DELIVERABLES.md"
INVENTORY_PIN = "81159e1a21da29ee8b67e0d276f79d6c8480724a"
# Exact evidence snapshot reviewed for this index. A future evidence batch
# must be reviewed and explicitly added, not silently inferred from prose.
EVIDENCE_PINS = {
    "FUNCTIONAL_DELIVERABLE_BATCH_62.md": "e5824223edc5d2e66335ca16c648845baa585bdd",
    "FUNCTIONAL_DELIVERABLE_BATCH_61.md": "fb6a619c0da96bd85751a815a49feb886d2df8bf",
    "FUNCTIONAL_DELIVERABLE_BATCH_60.md": "7c64bb370fc01208b723d4f79c1fd9403a6ca594",
    "FUNCTIONAL_DELIVERABLE_BATCH_59.md": "c0719be601dc7fcc9b72fbff0147420088b17bf5",
    "FUNCTIONAL_DELIVERABLE_BATCH_58.md": "fe1ed548f63767f1c05e5bc175343dcaea788e28",
    "FUNCTIONAL_DELIVERABLE_BATCH_57.md": "d7f5997252e9d641be85e6e37a534f0071322a19",
    "FUNCTIONAL_DELIVERABLE_BATCH_56.md": "d6b8573b293da92401cfaeb3d680abc20c3ea5fe",
    "FUNCTIONAL_DELIVERABLE_BATCH_55.md": "478e62298498c186ed50f388a6989766aeb7e0c0",
    "DEPENDENCY_BASE_PIN_EVIDENCE_20261227.json": "03634c2e59807b1be923b35b0d9af8db5ee3b21e",
    "DEPENDENCY_PROMOTION_EVIDENCE_20261227.json": "743edecd115f5846271ce6fdb7012d04363ef62c",

    "DEPENDENCY_CANDIDATE_20261227.json": "ea931275868b0e6d0ff5005a1638569b9a78f62d",
    "CONNECTOR_CANDIDATE_LOCK.txt": "0cd8bc8fc52c5cdd3d3a3a0782e2f2d9eb62d39b",
    "INGEST_CANDIDATE_LOCK.txt": "f926222f88f0c4ef7da45c01f9c89f68b7366f40",
    "DEPENDENCY_CANDIDATE_EVIDENCE_20261227.json": "8472c6cb771d7ab4f23aebe0468f8f6a909571b1",

    "STATIC_INVENTORY_318c1c2.json": "eecc04faa10f279744edadd6531d211606fd6e96",
    "STATIC_INVENTORY_318c1c2_EVIDENCE.json": "97b049d410a001b01a76a6dc636e6718e7f6138b",

    "STATIC_INVENTORY_02238e3.json": "65661e610b1bf5050500494043b9a91d01ec03a5",
    "STATIC_INVENTORY_02238e3_EVIDENCE.json": "5e98f0edc359f4709fa18b978508b7b22fea3278",

    "FUNCTIONAL_DELIVERABLE_BATCH_54.md": "2207b420479c015a4c5c688405f302f9fada411f",
    "FUNCTIONAL_DELIVERABLE_BATCH_53.md": "87f1c02dfb5122cbdc488967c005ec81524c178f",
    "FUNCTIONAL_DELIVERABLE_BATCH_52.md": "41d92136c16115cd4f85cc965c2650c29f48e4f6",
    "FUNCTIONAL_DELIVERABLE_BATCH_51.md": "c3f32ebc553597a0c1f1d6aaeff88140761833df",
    "FUNCTIONAL_DELIVERABLE_BATCH_50.md": "09efdefe9833ab0e773fa8376aa82824cecbde1e",
    "FUNCTIONAL_DELIVERABLE_BATCH_49.md": "70e2ec4b85c7c43fd6dcb59798c78df64b0a914f",
    "FUNCTIONAL_DELIVERABLE_BATCH_48.md": "0fef09eb27277c48df5a1c71e177cf46ca1ec366",
    "FUNCTIONAL_DELIVERABLE_BATCH_47.md": "6f0fe257a3823540fa5aa5d904cb1f68650301e0",
    "FUNCTIONAL_DELIVERABLE_BATCH_46.md": "3a4f5c530e88a988cae728ead8ad8011244fd98d",
    "FUNCTIONAL_DELIVERABLE_BATCH_45.md": "912e8cfd17ddf47cf6b5264a9aef65cac938f4ab",
    "FUNCTIONAL_DELIVERABLE_BATCH_44.md": "10ba914bd4ca8f6b2729f009e314a4314a22fe02",
    "FUNCTIONAL_DELIVERABLE_BATCH_43.md": "3d3066d24265f39231a5328ddc457d08bcc95e8d",
    "FUNCTIONAL_DELIVERABLE_BATCH_42.md": "101b04f4f4b7ed9f4b182b260608406ad48fdac3",
    "FUNCTIONAL_DELIVERABLE_BATCH_41.md": "2ab9307faeaf91e18bab975bbeca8436ee6c3519",
    "FUNCTIONAL_DELIVERABLE_BATCH_40.md": "ad886934d122710dae03fcd128adcdf70947b1b8",
    "FUNCTIONAL_DELIVERABLE_BATCH_39.md": "d2a8716a07d2a152cda4e9eafe2dc68d44c693df",
    "FUNCTIONAL_DELIVERABLE_BATCH_38.md": "44dcbde536c9c1a60c37bb90d2fbcfd2c954c8d8",
    "FUNCTIONAL_DELIVERABLE_BATCH_37.md": "fa66c1475bda88892aa0ae3989fbd7348b29490c",
    "FUNCTIONAL_DELIVERABLE_BATCH_36.md": "ddeed425e3e96873926ec30866b56c8d6880529c",
    "FUNCTIONAL_DELIVERABLE_BATCH_35.md": "fd56b4184b6f615282a62eeddbba3e81a8af3cd3",
    "FUNCTIONAL_DELIVERABLE_BATCH_34.md": "b3cf900655567bf5dd5073859b50361ab0e175fb",
    "FUNCTIONAL_DELIVERABLE_BATCH_33.md": "ad88451bc0b7815f758d845559d89e4188042bcb",
    "FUNCTIONAL_DELIVERABLE_BATCH_32.md": "542d4d41c9bc54c644d53ef8c8e75537994f9a18",
    "FUNCTIONAL_DELIVERABLE_BATCH_31.md": "e7eed0b1491d4ce14a00cc89d67f79a2e62949d0",
    "FUNCTIONAL_DELIVERABLE_BATCH_30.md": "2c76b7b23390df349a20fc535a7808d026e0aa39",
    "PARTIAL_EVIDENCE_BATCH_29.md": "37013eca83ac0fbed8181f46fab462847e71a1b3",
    "PARTIAL_EVIDENCE_BATCH_28.md": "87eea1bfc6425bdcd64d96546f203e95042eaa96",
    "PARTIAL_EVIDENCE_BATCH_27.md": "53582922667cd2ad0f2e62ffbc72cc41bfd02a1a",
    "PARTIAL_EVIDENCE_BATCH_26.md": "01d807aa15afac34d80c120137a0b05cd951e33e",
    "PARTIAL_EVIDENCE_BATCH_25.md": "7e137c66f81206c78c4799829f2e299a4aece755",
    "VALIDATION_BATCH_01.md": "c7b859762ba890de650bfae23dbd603ce72f0aca",
    "VALIDATION_BATCH_02.md": "85700807e3f393c7c3212fe2fa71bcaafd618307",
    "BATCH_01_SOURCE_PINS.json": "27083243a855e3cba0c36b7998dd8f2cade15a3d",
    "BATCH_02_SOURCE_PINS.json": "4c2bd10df2e5dcc354dba3dc01b8d796090edea4",
    "REPAIR_BATCH_03.md": "09071a5629c8bf88b57e4b85fccf8aa6eba389e6",
    "REPAIR_BATCH_04.md": "72b0188569e2dc62bb3b7a0f18e9b6dc216ab344",
    "TRANSACTION_CLOSURES.md": "cda6f9882475a56dc7858ad31856ec1b7b652778",
    "TRANSACTION_CLOSURES_BATCH_24.md": "caec8fef0ed5db26ecc416d32f6aee307c88f31b",
    "TRANSACTION_CLOSURES_BATCH_23.md": "e557fd92aacc230ac8e50b164e1bf9398c9014ee",
    "TRANSACTION_CLOSURES_BATCH_22.md": "8213a97f9ce037e0aac92569392cf9e27b046cdc",
    "TRANSACTION_CLOSURES_BATCH_21.md": "bdbf27e0e0f685353d73fddd8ce5594abd2acde8",
    "TRANSACTION_CLOSURES_BATCH_20.md": "4e446a4c1d0c651f470a0a39844136953a084d8d",
    "TRANSACTION_CLOSURES_BATCH_19.md": "d9ef1c20338a5da4728e41a4df63565747824931",
    "TRANSACTION_CLOSURES_BATCH_18.md": "d45e23016212a1988d4da2064967eb28578b1a05",
    "TRANSACTION_CLOSURES_BATCH_17.md": "282ba20c6ea29a2238cf0d76c0ed74ad59a52171",
    "TRANSACTION_CLOSURES_BATCH_16.md": "12b327f0727574b2dfa4d783426833c33d1ed1cc",
    "TRANSACTION_CLOSURES_BATCH_15.md": "2c101dcd30acfcd8a6d581447b687e74acaf5fdd",
    "TRANSACTION_CLOSURES_BATCH_14.md": "c34cab697b557fb469763911ac9b98082d6254f0",
    "TRANSACTION_CLOSURES_BATCH_13.md": "ee9adb2de47a1c81723c85874ff4ae36b5e9aae7",
    "TRANSACTION_CLOSURES_BATCH_12.md": "4f04348958104d1a3300ac495aa18175e0168db5",
    "TRANSACTION_CLOSURES_BATCH_11.md": "8076a4e65f4467e0c05b449090bdaf074cae043b",
}

STATUSES = {"IMPLEMENTED_VALIDATION_PENDING": 120, "PARTIAL_VALIDATION_PENDING": 64, "OPEN": 316}
BOUNDED = "BOUNDED_FIXTURE_VALIDATION_COMPLETE"
PARTIAL = "PARTIAL_LOCAL_EVIDENCE"
BATCHES = {
    "01": {"rows": 25, "passes": 77, "bounded": 16, "partial": 9, "pins": 53,
           "source": "82373ab728dd8877828e1894e5722d1264169801"},
    "02": {"rows": 17, "passes": 49, "bounded": 12, "partial": 5, "pins": 91,
           "source": "10eefe9c2598c5fb362c72dab4b79ba0ff185f0b"},
}
# The first evidence report explicitly says these two rows share six methods.
# No inference from method names or arithmetic is used to merge other rows.
SHARED_ROWS = {"01": ("PR37-010", "PR37-032"), "02": ()}
# The two repairs explicitly refer to these original IDs. Neither is a
# completed bounded validation suite or formal acceptance.
RELATED_REPAIRS = {
    "PR37-479": ("REPAIR_BATCH_03.md", "PARTIAL_IMPLEMENTATION_REPAIR"),
    "PR37-449": ("REPAIR_BATCH_04.md", "RELATED_PRESENTATION_REPAIR"),
}
STANDALONE_PARTIAL = {"PR37-382": "PARTIAL_EVIDENCE_BATCH_28.md", "PR37-372": "PARTIAL_EVIDENCE_BATCH_26.md", "PR37-385": "PARTIAL_EVIDENCE_BATCH_27.md"}
SUPPLEMENTAL_PARTIAL = {
    "PR37-039": ("PARTIAL_EVIDENCE_BATCH_29.md", 12, 0, "Isolated topology renderer/expiry tick repair; actual browser and native health/host acceptance pending"),
    "PR37-382": ("PARTIAL_EVIDENCE_BATCH_28.md", 8, 0, "Offline historical schema review; consistent native snapshot, actual migration admission and host pending"),
    "PR37-385": ("PARTIAL_EVIDENCE_BATCH_27.md", 10, 0, "Independent supplied backup-byte review; native archive, actual restore admission and host pending"),
    "PR37-372": ("PARTIAL_EVIDENCE_BATCH_26.md", 5, 0, "SQLite read-only integrity diagnostic; actual write preflight, locked store and host pending"),
    "PR37-035": ("PARTIAL_EVIDENCE_BATCH_25.md", 2, 2, "Five-lane read-only projection; actual native GET guard pending"),
    "PR37-037": ("PARTIAL_EVIDENCE_BATCH_25.md", 3, 4, "Local quarantine and bounded preview repair; native sync and proxy regression pending"),
}
STANDALONE_FUNCTIONAL = {"PR37-264": "FUNCTIONAL_DELIVERABLE_BATCH_62.md", "PR37-300": "FUNCTIONAL_DELIVERABLE_BATCH_61.md", "PR37-189": "FUNCTIONAL_DELIVERABLE_BATCH_60.md", "PR37-436": "FUNCTIONAL_DELIVERABLE_BATCH_59.md", "PR37-356": "FUNCTIONAL_DELIVERABLE_BATCH_58.md", "PR37-257": "FUNCTIONAL_DELIVERABLE_BATCH_57.md", "PR37-259": "FUNCTIONAL_DELIVERABLE_BATCH_56.md", "PR37-438": "FUNCTIONAL_DELIVERABLE_BATCH_55.md", "PR37-355": "FUNCTIONAL_DELIVERABLE_BATCH_54.md", "PR37-346": "FUNCTIONAL_DELIVERABLE_BATCH_53.md", "PR37-358": "FUNCTIONAL_DELIVERABLE_BATCH_52.md", "PR37-367": "FUNCTIONAL_DELIVERABLE_BATCH_51.md", "PR37-378": "FUNCTIONAL_DELIVERABLE_BATCH_50.md", "PR37-368": "FUNCTIONAL_DELIVERABLE_BATCH_49.md", "PR37-449": "FUNCTIONAL_DELIVERABLE_BATCH_48.md", "PR37-442": "FUNCTIONAL_DELIVERABLE_BATCH_47.md", "PR37-440": "FUNCTIONAL_DELIVERABLE_BATCH_46.md", "PR37-441": "FUNCTIONAL_DELIVERABLE_BATCH_45.md", "PR37-278": "FUNCTIONAL_DELIVERABLE_BATCH_44.md", "PR37-354": "FUNCTIONAL_DELIVERABLE_BATCH_43.md", "PR37-428": "FUNCTIONAL_DELIVERABLE_BATCH_42.md", "PR37-290": "FUNCTIONAL_DELIVERABLE_BATCH_41.md", "PR37-488": "FUNCTIONAL_DELIVERABLE_BATCH_40.md", "PR37-285": "FUNCTIONAL_DELIVERABLE_BATCH_39.md", "PR37-388": "FUNCTIONAL_DELIVERABLE_BATCH_38.md", "PR37-446": "FUNCTIONAL_DELIVERABLE_BATCH_37.md", "PR37-015": "FUNCTIONAL_DELIVERABLE_BATCH_36.md", "PR37-383": "FUNCTIONAL_DELIVERABLE_BATCH_35.md", "PR37-492": "FUNCTIONAL_DELIVERABLE_BATCH_34.md", "PR37-282": "FUNCTIONAL_DELIVERABLE_BATCH_33.md", "PR37-386": "FUNCTIONAL_DELIVERABLE_BATCH_32.md"}
FUNCTIONAL_INTEGRATIONS = {
    "FUNCTIONAL_DELIVERABLE_BATCH_62.md": {
        "ids": ("PR37-264",), "new_selected_methods": 11,
        "prior_methods_rerun": 7, "status": "READ_ONLY_TECHNICAL_GRAPH_PRESENTATION_PARTIAL",
        "remaining_gate": "Actual bounded native graph audit, independently scoped endpoint/provenance verification, authorized correction preview integration and host/browser acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_61.md": {
        "ids": ("PR37-300",), "new_selected_methods": 9,
        "prior_methods_rerun": 0, "status": "MANUAL_SUBSYSTEM_ACCEPTANCE_MATRIX_PARTIAL",
        "remaining_gate": "Authoritative subsystem coverage, independently authenticated native/permission/fault/migration/live-host receipts, operator review integration and owner acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_60.md": {
        "ids": ("PR37-189",), "new_selected_methods": 7,
        "prior_methods_rerun": 0, "status": "READ_ONLY_RUN_SUMMARY_RECONCILIATION_PARTIAL",
        "remaining_gate": "Actual independently authenticated durable receipt evidence, native outcome state completeness, bounded service query, freshness and host acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_59.md": {
        "ids": ("PR37-436",), "new_selected_methods": 7,
        "prior_methods_rerun": 0, "status": "ENROLLMENT_PRESENTATION_MINIMIZATION_PARTIAL",
        "remaining_gate": "Actual authenticated purpose-bound source projection, confirmed identity scope and native browser/host acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_58.md": {
        "ids": ("PR37-356",), "new_selected_methods": 8,
        "prior_methods_rerun": 0, "status": "MANUAL_DURABLE_INCIDENT_HISTORY_PARTIAL",
        "remaining_gate": "Authoritative incident identity, authenticated reviewer, independently verified postcondition, reviewed reopening semantics and native host acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_57.md": {
        "ids": ("PR37-257",), "new_selected_methods": 4,
        "prior_methods_rerun": 2, "status": "SOURCE_INTEGRITY_SIZE_METADATA_PARTIAL",
        "remaining_gate": "Actual independently verified source revision and authorized native handoff/commit boundary, service and host acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_56.md": {
        "ids": ("PR37-259",), "new_selected_methods": 5,
        "prior_methods_rerun": 7, "status": "FOLDER_FINALIZATION_UNCERTAINTY_HOLD_PARTIAL",
        "remaining_gate": "Authoritative durable source identity and receipt reconciliation after actual interruption, verified recovery and service/host acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_55.md": {
        "ids": ("PR37-438",), "new_selected_methods": 3,
        "prior_methods_rerun": 19, "status": "NOTIFICATION_INBOX_PRESENTATION_REDACTION_PARTIAL",
        "remaining_gate": "Actual approved recipient binding, redacted source-content admission, duplicate delivery receipts and authenticated integration/host acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_54.md": {
        "ids": ("PR37-355",), "new_selected_methods": 10,
        "prior_methods_rerun": 25, "status": "MANUAL_DECLARED_OCCURRENCE_REVIEW_PARTIAL",
        "remaining_gate": "Authoritative scoped incident identity, durable occurrence receipts, independently reviewed escalation policy/hysteresis and actual host acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_53.md": {
        "ids": ("PR37-346",), "new_selected_methods": 12,
        "prior_methods_rerun": 0, "status": "READ_ONLY_EVIDENCE_QUALITY_VIEW_PARTIAL",
        "remaining_gate": "Actual scoped effect/error-band receipts, independently evidenced freshness, authenticated browser and deployed-host acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_52.md": {
        "ids": ("PR37-358",), "new_selected_methods": 4,
        "prior_methods_rerun": 5, "status": "SYNTHETIC_RECOVERY_MEASUREMENT_PARTIAL",
        "remaining_gate": "Capability-specific owner-reviewed recovery objectives, representative workload and actual host recovery observations pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_51.md": {
        "ids": ("PR37-367",), "new_selected_methods": 6,
        "prior_methods_rerun": 25, "status": "CONFIG_LOCAL_POSTCONDITION_PARTIAL",
        "remaining_gate": "Independent actual health, broader recovery action receipts, authenticated owner review and managed host acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_50.md": {
        "ids": ("PR37-378",), "new_selected_methods": 6,
        "prior_methods_rerun": 28, "status": "CALENDAR_ATOMIC_PROJECTION_PARTIAL",
        "remaining_gate": "Actual multi-store effects, independently authorized compensation and correction receipts, host acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_49.md": {
        "ids": ("PR37-368",), "new_selected_methods": 6,
        "prior_methods_rerun": 10, "status": "LIFECYCLE_ESCALATION_REVIEW_PARTIAL",
        "remaining_gate": "Authenticated cross-component incident and repair-attempt evidence, owner-reviewed recovery options, managed UI and host acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_48.md": {
        "ids": ("PR37-449",), "new_selected_methods": 6,
        "prior_methods_rerun": 15, "status": "AUDIT_ACCOUNTABILITY_METADATA_PARTIAL",
        "remaining_gate": "Authenticated auditor scope, independent current grant/stop state, denial receipt links, server field minimization, browser and host acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_47.md": {
        "ids": ("PR37-442",), "new_selected_methods": 6,
        "prior_methods_rerun": 0, "status": "MANUAL_RETENTION_METADATA_PREVIEW_PARTIAL",
        "remaining_gate": "Owner-reviewed policy, authoritative hold/provenance source, separate archival/removal authorization and receipt, host acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_46.md": {
        "ids": ("PR37-440",), "new_selected_methods": 6,
        "prior_methods_rerun": 46, "status": "CALENDAR_AUDIT_READ_BOUNDARY_PARTIAL",
        "remaining_gate": "Actual auditor role, scoped pagination, independent operational write/repair/approval authorization and host acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_45.md": {
        "ids": ("PR37-441",), "new_selected_methods": 6,
        "prior_methods_rerun": 14, "status": "MANUAL_EXPORT_REVIEW_PARTIAL",
        "remaining_gate": "Independently authenticated scoped grant, approved destination, actual export/delivery and host acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_44.md": {
        "ids": ("PR37-278",), "new_selected_methods": 6,
        "prior_methods_rerun": 40, "status": "CALENDAR_BATCH_CAPACITY_PARTIAL",
        "remaining_gate": "Owner-reviewed capacity and retention policy, broader native intake, physical quota/pressure and host evidence pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_43.md": {
        "ids": ("PR37-354",), "new_selected_methods": 6,
        "prior_methods_rerun": 15, "status": "LIFECYCLE_FAULT_CORRELATION_PARTIAL",
        "remaining_gate": "Actual cross-component operation and cause identity, authenticated incident provenance, native fault routing and host evidence pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_42.md": {
        "ids": ("PR37-428",), "new_selected_methods": 7,
        "prior_methods_rerun": 55, "status": "MANUAL_DIAGNOSTIC_ARGUMENT_REDACTION_PARTIAL",
        "remaining_gate": "Actual application error, nested response/prompt, logs and telemetry redaction suite and wider tooling/host acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_41.md": {
        "ids": ("PR37-290",), "new_selected_methods": 10,
        "prior_methods_rerun": 0, "status": "LOCAL_SYNC_METADATA_PREVIEW_PARTIAL",
        "remaining_gate": "Authenticated ancestry, actual scoped sync transport and record retention, authorized resolution and host acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_40.md": {
        "ids": ("PR37-488",), "new_selected_methods": 8,
        "prior_methods_rerun": 8, "status": "CALENDAR_REGRESSION_THRESHOLD_PARTIAL",
        "remaining_gate": "Owner-reviewed representative thresholds, independent host resource limits and wider benchmark acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_39.md": {
        "ids": ("PR37-285",), "new_selected_methods": 6,
        "prior_methods_rerun": 14, "status": "CALENDAR_SOURCE_SCOPE_PARTIAL",
        "remaining_gate": "Trusted upstream project/principal context, cross-project native adapter/cache authorization and host acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_38.md": {
        "ids": ("PR37-388",), "new_selected_methods": 7,
        "prior_methods_rerun": 5, "status": "NATIVE_RECOVERY_FIXTURE_VIEW_PARTIAL",
        "remaining_gate": "Actual authenticated backup/restore/incident evidence, source age policy, native browser and host acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_37.md": {
        "ids": ("PR37-446",), "new_selected_methods": 23,
        "prior_methods_rerun": 19, "status": "HASH_LOCKED_DEPENDENCY_PROMOTION_PARTIAL",
        "remaining_gate": "Promoted exact hash-locked inputs and immutable Linux/amd64 base manifests; rootfs/build provenance, actual image and service/host acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_36.md": {
        "ids": ("PR37-015",), "new_selected_methods": 4,
        "prior_methods_rerun": 14, "status": "LOCAL_CLOCK_ARITHMETIC_PARTIAL",
        "remaining_gate": "Native cycle causal sequence and wider cross-service/host compatibility pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_35.md": {
        "ids": ("PR37-383",), "new_selected_methods": 4,
        "prior_methods_rerun": 16, "status": "LOCAL_INTERRUPTION_MATRIX_PARTIAL",
        "remaining_gate": "Actual process-death interruption witness at every migration stage and owner acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_34.md": {
        "ids": ("PR37-492",), "new_selected_methods": 15,
        "prior_methods_rerun": 8, "status": "LOCAL_STATIC_GATE_COMPLETE",
        "remaining_gate": "Declared static scope complete; broader historical semantics, actual runtime, cross-platform builds and formal acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_33.md": {
        "ids": ("PR37-282",), "new_selected_methods": 8,
        "prior_methods_rerun": 18, "status": "LOCAL_READ_ONLY_PROJECTION_COMPLETE",
        "remaining_gate": "Actual running image/commit and live readiness observation, independent authorization and host acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_32.md": {
        "ids": ("PR37-386",), "new_selected_methods": 6,
        "prior_methods_rerun": 18, "status": "MANUAL_LOCAL_COMMAND_COMPLETE",
        "remaining_gate": "Separate reviewed persistent restore target, continuity and host acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_31.md": {
        "ids": ("PR37-372",), "new_selected_methods": 7,
        "prior_methods_rerun": 11, "status": "MANUAL_LOCAL_COMMAND_COMPLETE",
        "remaining_gate": "Native live write-preflight admission, contention and host acceptance pending",
    },
    "FUNCTIONAL_DELIVERABLE_BATCH_30.md": {
        "ids": ("PR37-382", "PR37-385"), "new_selected_methods": 11,
        "prior_methods_rerun": 18, "status": "MANUAL_LOCAL_COMMAND_COMPLETE",
        "remaining_gate": "Native snapshot/restore and migration admission, host/owner acceptance pending",
    },
}
COMPLETED_ORIGINAL_PARTIAL_CLOSURES = {"PR37-046": "TRANSACTION_CLOSURES.md", "PR37-010": "TRANSACTION_CLOSURES.md", "PR37-001": "TRANSACTION_CLOSURES.md", "PR37-045": "TRANSACTION_CLOSURES.md", "PR37-012": "TRANSACTION_CLOSURES.md", "PR37-032": "TRANSACTION_CLOSURES.md"}
COMPLETED_PARTIAL_CLOSURES = {"PR37-372": "TRANSACTION_CLOSURES.md", "PR37-385": "TRANSACTION_CLOSURES.md", "PR37-382": "TRANSACTION_CLOSURES.md", "PR37-039": "TRANSACTION_CLOSURES.md", "PR37-035": "TRANSACTION_CLOSURES.md", "PR37-037": "TRANSACTION_CLOSURES.md"}
COMPLETED_REPAIR_CLOSURES = {"PR37-479": "TRANSACTION_CLOSURES.md"}
LOCAL_CLOSURES = {
    "PR37-492": ("TRANSACTION_CLOSURES.md", 2, 15, "Exact declared local static schema, route, migration, scripts and ledger gate; 1842 source syntax/strict JSON checks; broader historical semantics, actual runtime, cross-platform builds and formal acceptance pending"),
    "PR37-099": ("TRANSACTION_CLOSURES.md", 5, 0, "Declared local private volatile telemetry retention and primitive labels; actual native run wiring, classifier, other diagnostics and host/formal acceptance pending"),
    "PR37-042": ("TRANSACTION_CLOSURES.md", 5, 4, "Declared local static unavailable-interface metadata and immutable fixed descriptors; actual Lab runtime, authorized discovery, dispatch and host/formal acceptance remain unverified"),
    "PR37-046": ("TRANSACTION_CLOSURES.md", 6, 0, "Declared non-authorizing source-only integration map rejects nested and ambiguous evidence; actual adapter invocation, automatic worker, producer/memory bridges, authorization and host/formal acceptance pending"),
    "PR37-008": ("TRANSACTION_CLOSURES.md", 6, 23, "Declared local non-authorizing compatibility typed denial and immutable adapter metadata; broader peer handshake, transport, native effects and host acceptance pending"),
    "PR37-027": ("TRANSACTION_CLOSURES.md", 5, 21, "Detached immutable declared versioned contract metadata and local field-drift fixtures; complete cross-component catalog, native effects and host/formal acceptance pending"),
    "PR37-010": ("TRANSACTION_CLOSURES.md", 6, 27, "Declared local lifecycle durable generation admission fence and cooperative drain; actual managed process/worker lease, transport latency and host acceptance pending"),
    "PR37-007": ("TRANSACTION_CLOSURES.md", 7, 19, "Declared immutable revisioned descriptor metadata and typed local denial; full project catalog, actual invocation, authorization, scheduling and host acceptance pending"),
    "PR37-050": ("TRANSACTION_CLOSURES.md", 6, 14, "Native static matrix reconciles exact declared capability, lexical source and prerequisite ownership or explicit gaps; actual dynamic invocation, contract effects, host and formal acceptance pending"),
    "PR37-496": ("TRANSACTION_CLOSURES.md", 6, 121, "Executable exact closure table reconciliation and all 500 explicit local/formal dispositions with pinned evidence; underlying source and formal acceptance pending"),
    "PR37-001": ("TRANSACTION_CLOSURES.md", 6, 21, "Actual immutable portable owner manifest and full inventory conflict validation before path observation; separate process lease, deployed ownership and host acceptance pending"),
    "PR37-281": ("TRANSACTION_CLOSURES.md", 7, 17, "Native per-step receipt rollback and final consistent requested dependency scope completion; broader runtime and host pending"),
    "PR37-458": ("TRANSACTION_CLOSURES.md", 10, 25, "Native plain Calendar batch, per-record atomic effects and audit receipts, exact replay checkpoint and cooperative time/size budgets; physical host and wider writes pending"),
    "PR37-291": ("TRANSACTION_CLOSURES.md", 5, 25, "Native bounded inspection API revision and typed pagination errors, legacy parity; broader APIs and host pending"),
    "PR37-288": ("TRANSACTION_CLOSURES.md", 5, 9, "Native feature matrix fixed private declarations, unverified consent and generic tool unavailable; actual person grants and host pending"),
    "PR37-280": ("TRANSACTION_CLOSURES.md", 6, 24, "Manual pinned complete scope and nonselecting isolated-memory preview; actual authorized restore and host pending"),
    "PR37-018": ("TRANSACTION_CLOSURES.md", 5, 2, "Native bounded and unique degraded read eligibility; actual peer/HTTP/host pending and no new authority"),
    "PR37-399": ("TRANSACTION_CLOSURES.md", 5, 14, "Fixed independent local fixtures, explicit rollback-write and host acceptance hold; no operation authority"),
    "PR37-045": ("TRANSACTION_CLOSURES.md", 5, 6, "Native fixed-source lexical baseline shape and complete gap counts; actual dynamic invocation, recovery and host pending"),
    "PR37-357": ("TRANSACTION_CLOSURES.md", 5, 31, "Existing manual preview displays conservative declared impact priority; actual measured incident impact and host pending"),
    "PR37-371": ("TRANSACTION_CLOSURES.md", 3, 19, "Native bounded Master startup read sample holds observed malformed rows; other validators, unsampled rows and host pending"),
    "PR37-391": ("TRANSACTION_CLOSURES.md", 4, 9, "Fixed historical fixture dual pin gate and nonmutating reviewed change preview; wider fixtures and future owner repin pending"),
    "PR37-387": ("TRANSACTION_CLOSURES.md", 5, 5, "Manual versioned reviewer runbook and all adverse decision-point tabletop scenarios; actual recovery and owner acceptance pending"),
    "PR37-381": ("TRANSACTION_CLOSURES.md", 3, 8, "Native local consistent rollback record and held target evidence; actual host recovery pending"),
    "PR37-487": ("TRANSACTION_CLOSURES.md", 4, 13, "Actual fixed six-point two-repeat synthetic calendar capacity observations; whole-system/deployed host pending"),
    "PR37-352": ("TRANSACTION_CLOSURES.md", 3, 28, "Actual immutable local-owner registry and typed advisory scope; runtime ownership/impact and host pending"),
    "PR37-012": ("TRANSACTION_CLOSURES.md", 4, 4, "Native synthetic world-store local freshness holds invalid/expired/partial/reopened observations; broader context and host pending"),
    "PR37-351": ("TRANSACTION_CLOSURES.md", 3, 25, "Actual manual-only typed fault declaration classification; actual incident impact and deployed host pending"),
    "PR37-032": ("TRANSACTION_CLOSURES.md", 4, 11, "Actual retained typed journal and partial invalid-row projection; real host/worker/bootstrap pending"),
    "PR37-483": ("TRANSACTION_CLOSURES.md", 4, 16, "Actual three paired native fresh/existing-store migration and local readiness timings; process, OS cache and deployed host pending"),
    "PR37-353": ("TRANSACTION_CLOSURES.md", 6, 7, "Native separate versioned health observations, bounded historical boot check and held dependencies; live runtime and host pending"),
    "PR37-292": ("TRANSACTION_CLOSURES.md", 5, 29, "Actual Control Center bounded review overview, separate proposal/decision samples and stale/unknown evidence; authenticated sources/host pending"),
    "PR37-462": ("TRANSACTION_CLOSURES.md", 4, 16, "Actual topology structural cache encoded byte/count LRU bound with intact recomputation; other caches and host pending"),
    "PR37-479": ("TRANSACTION_CLOSURES.md", 6, 39, "Actual bounded dashboard automatic reads and native redacted structural projection reuse; other endpoints/host pending"),
    "PR37-276": ("TRANSACTION_CLOSURES.md", 5, 21, "Actual dashboard per-source coverage/local sample age, exact counts and partial attention; native sources/browser/host pending"),
    "PR37-467": ("TRANSACTION_CLOSURES.md", 4, 16, "Actual native migration threshold benchmark across three disposable sizes using simulated capacity; physical disk and host pending"),
    "PR37-478": ("TRANSACTION_CLOSURES.md", 5, 12, "Actual read-only bounded Control Center inspection panel, native large fixture and stub UI load; live browser/host pending"),
    "PR37-374": ("TRANSACTION_CLOSURES.md", 6, 27, "Actual native pending migration disk reserve and retained DB/sidecar estimate; other writes/calibration/host pending"),
    "PR37-466": ("TRANSACTION_CLOSURES.md", 5, 49, "Actual streaming archive staging benchmark with measured allocation/I/O and exact projection parity; wider disk and host pending"),
    "PR37-451": ("TRANSACTION_CLOSURES.md", 5, 12, "Actual common versioned synthetic performance baseline for two fixed calendar workloads; deployed budget and host pending"),
    "PR37-372": ("TRANSACTION_CLOSURES.md", 6, 29, "Actual pending startup migration query-only integrity/FK gate and changed-version recheck; other writes and host pending"),
    "PR37-431": ("TRANSACTION_CLOSURES.md", 5, 39, "Actual POSIX offline input lexical and no-follow handles plus archive root boundary; wider roots and host pending"),
    "PR37-385": ("TRANSACTION_CLOSURES.md", 5, 49, "Actual manual backup verification binds three exact independent pins and holds copy on mismatch; actual restore and host pending"),
    "PR37-382": ("TRANSACTION_CLOSURES.md", 4, 25, "Actual native startup whole-plan preflight before checkpoint or earlier DDL; actual historical host pending"),
    "PR37-493": ("TRANSACTION_CLOSURES.md", 5, 20, "Actual pinned historical base DDL, populated candidate migration and storage reopen; actual images/host pending"),
    "PR37-432": ("TRANSACTION_CLOSURES.md", 5, 34, "Actual archive data-only member policy and imported SQLite read-policy verification; wider ingestion and host pending"),
    "PR37-455": ("TRANSACTION_CLOSURES.md", 5, 13, "Actual read-only Calendar candidate queue age/arrival/review completion baseline; other queues and host pending"),
    "PR37-430": ("TRANSACTION_CLOSURES.md", 5, 34, "Actual bounded backup manifest admission rejects oversize/deep/wide input before decoding or archive work; wider host acceptance pending"),
    "PR37-039": ("TRANSACTION_CLOSURES.md", 7, 23, "Actual native topology metadata and dashboard refresh/age/expanded drilldown; actual browser/peer/host pending"),
    "PR37-463": ("TRANSACTION_CLOSURES.md", 5, 15, "Actual native calendar timeline allocation reduction measured with full ordered result parity, instrumented peak RSS; wider host acceptance pending"),
    "PR37-464": ("TRANSACTION_CLOSURES.md", 5, 9, "Actual bounded synthetic calendar resource-retention probe with steady-state RSS slope and final handle/thread/connection release; wider host acceptance pending"),
    "PR37-454": ("TRANSACTION_CLOSURES.md", 4, 10, "Actual bounded synthetic calendar replay volume, unique events/effects and retained bytes; broader event fabric and host pending"),
    "PR37-037": ("TRANSACTION_CLOSURES.md", 6, 9, "Actual native selected health read and quarantine preview; broader sync/proxy/native host and owner acceptance pending"),
    "PR37-035": ("TRANSACTION_CLOSURES.md", 4, 13, "Exact base inspection boundary and SQLite read-only guard; authenticated HTTP/full native legacy routes/host pending"),
    "PR37-459": ("TRANSACTION_CLOSURES.md", 6, 7, "Actual bounded keyset inspection pages in one read snapshot and concurrent mutation parity; wider pagination/native HTTP and host pending"),
    "PR37-439": ("TRANSACTION_CLOSURES.md", 6, 16, "Calendar append-only audit receipt chain and independent head checks; historical authenticity, native host and other audit surfaces pending"),
    "PR37-386": ("TRANSACTION_CLOSURES.md", 5, 28, "Separate persistent synthetic fixture restore, full known fixture parity, source preservation and promotion held; actual owner backup/target/host pending"),
    "PR37-489": ("TRANSACTION_CLOSURES.md", 5, 7, "Actual bounded synthetic profiler manifest and independent repeat parity/timing range; wider benchmark and deployed revision/host pending"),
    "PR37-393": ("TRANSACTION_CLOSURES.md", 4, 33, "Typed local evidence labels and held host gate on actual profiler, backup and SQLite health reports; additional native and reviewed live acceptance pending"),
    "PR37-456": ("TRANSACTION_CLOSURES.md", 3, 16, "Runnable bounded synthetic actual CalendarStore timeline profiling, baseline/candidate parity and measured amplification; other native workloads/host pending"),
    "PR37-392": ("TRANSACTION_CLOSURES.md", 6, 12, "Shared SQLite health report fixed redacted diagnostic with bounded markers and report digest; other native runner/host surfaces pending"),
    "PR37-460": ("TRANSACTION_CLOSURES.md", 5, 11, "CalendarStore managed connection cap and lifetime, stress and cleanup; broader native store/host acceptance pending"),
    "PR37-457": ("TRANSACTION_CLOSURES.md", 3, 8, "Measured active calendar timeline index, exact historical fixture row parity and write cost; deployed workload/host acceptance pending"),
    "PR37-373": ("TRANSACTION_CLOSURES.md", 7, 13, "Shared SQLite contention bounded per lock wait, typed health/competing writer; native caller and host acceptance pending"),
    "PR37-286": ("TRANSACTION_CLOSURES.md", 12, 20, "Calendar Node capability inventory, unsupported external operations unavailable and stale/missing catalog holds local UI requests; owner-authenticated native browser and host acceptance pending"),
    "PR37-009": ("TRANSACTION_CLOSURES_BATCH_24.md", 6, 3, "Declared local boot readiness state machine; actual startup, migrations, native HTTP and peer/host pending"),
    "PR37-026": ("TRANSACTION_CLOSURES_BATCH_23.md", 7, 2, "Declared disposable diagnostic fixture isolation; full application/OS/native HTTP and external identity pending"),
    "PR37-004": ("TRANSACTION_CLOSURES_BATCH_22.md", 4, 2, "Declared local inventory and injected evidence; actual peer/host, timeout, native HTTP and full inventory pending"),
    "PR37-006": ("TRANSACTION_CLOSURES_BATCH_22.md", 4, 3, "Declared local bounded dependency projection; actual native/host, peer timeout and observed topology pending"),
    "PR37-017": ("TRANSACTION_CLOSURES_BATCH_21.md", 6, 1, "Declared operation health diagnostic projection; actual native/peer/host and authenticated permission review pending"),
    "PR37-011": ("TRANSACTION_CLOSURES_BATCH_20.md", 5, 2, "Declared local committed snapshot persistence; actual managed startup, power-loss/host and historical acceptance pending"),
    "PR37-016": ("TRANSACTION_CLOSURES_BATCH_19.md", 5, 2, "Declared local expected-version persistence; actual native/host, cross-store and deployed historical acceptance pending"),
    "PR37-019": ("TRANSACTION_CLOSURES_BATCH_18.md", 4, 3, "Declared local audit metadata checkpoint; actual native/host, caller authorization and historical migration pending"),
    "PR37-020": ("TRANSACTION_CLOSURES_BATCH_18.md", 4, 2, "Declared local audit metadata reconciliation; actual native/host, wider reconciliation and historical-volume acceptance pending"),
    "PR37-021": ("TRANSACTION_CLOSURES.md", 6, 2, "Declared strict startup parser; native managed boot/host acceptance pending"),
    "PR37-022": ("TRANSACTION_CLOSURES.md", 6, 2, "Declared redacted startup provenance; actual HTTP/host acceptance pending"),
    "PR37-023": ("TRANSACTION_CLOSURES_BATCH_13.md", 3, 2, "Declared resource rollout preview; native peer/host and broader impact acceptance pending"),
    "PR37-024": ("TRANSACTION_CLOSURES_BATCH_13.md", 5, 0, "Declared durable resource revision/rollback; actual native/host and deployed-volume acceptance pending"),
    "PR37-025": ("TRANSACTION_CLOSURES_BATCH_12.md", 7, 2, "Declared feature dependency matrix; native integration and actual peer/host acceptance pending"),
    "PR37-031": ("TRANSACTION_CLOSURES_BATCH_11.md", 5, 3, "Declared composite per-store observations; actual HTTP/host and broader stores pending"),
    "PR37-033": ("TRANSACTION_CLOSURES_BATCH_17.md", 5, 6, "Declared local lifecycle state invariants; actual managed host/worker/lease acceptance pending"),
    "PR37-034": ("TRANSACTION_CLOSURES_BATCH_11.md", 5, 7, "Declared master.db migration registry; deployed historical-volume/rollback acceptance pending"),
    "PR37-036": ("TRANSACTION_CLOSURES_BATCH_14.md", 6, 6, "Declared redacted state export schema; actual HTTPS/host/native authorization acceptance pending"),
    "PR37-038": ("TRANSACTION_CLOSURES_BATCH_15.md", 6, 5, "Declared evidence-only reconstruction preview; actual native/host/owner and independent provenance pending"),
    "PR37-041": ("TRANSACTION_CLOSURES_BATCH_16.md", 6, 5, "Declared application environment-root guard; actual managed startup, OS isolation, host and owner acceptance pending"),
}
# Explicitly reviewed standalone report; do not manufacture prior batch evidence.
STANDALONE_LOCAL_CLOSURES = {"PR37-099": "TRANSACTION_CLOSURES.md", "PR37-050": "TRANSACTION_CLOSURES.md", "PR37-024": "TRANSACTION_CLOSURES_BATCH_13.md"}
STANDALONE_OPEN_CLOSURES = {"PR37-492": "TRANSACTION_CLOSURES.md", "PR37-496": "TRANSACTION_CLOSURES.md", "PR37-281": "TRANSACTION_CLOSURES.md", "PR37-458": "TRANSACTION_CLOSURES.md", "PR37-291": "TRANSACTION_CLOSURES.md", "PR37-288": "TRANSACTION_CLOSURES.md", "PR37-280": "TRANSACTION_CLOSURES.md", "PR37-399": "TRANSACTION_CLOSURES.md", "PR37-357": "TRANSACTION_CLOSURES.md", "PR37-371": "TRANSACTION_CLOSURES.md", "PR37-391": "TRANSACTION_CLOSURES.md", "PR37-387": "TRANSACTION_CLOSURES.md", "PR37-381": "TRANSACTION_CLOSURES.md", "PR37-487": "TRANSACTION_CLOSURES.md", "PR37-352": "TRANSACTION_CLOSURES.md", "PR37-351": "TRANSACTION_CLOSURES.md", "PR37-483": "TRANSACTION_CLOSURES.md", "PR37-353": "TRANSACTION_CLOSURES.md", "PR37-292": "TRANSACTION_CLOSURES.md", "PR37-462": "TRANSACTION_CLOSURES.md", "PR37-276": "TRANSACTION_CLOSURES.md", "PR37-467": "TRANSACTION_CLOSURES.md", "PR37-478": "TRANSACTION_CLOSURES.md", "PR37-374": "TRANSACTION_CLOSURES.md", "PR37-466": "TRANSACTION_CLOSURES.md", "PR37-451": "TRANSACTION_CLOSURES.md", "PR37-372": "TRANSACTION_CLOSURES.md", "PR37-431": "TRANSACTION_CLOSURES.md", "PR37-385": "TRANSACTION_CLOSURES.md", "PR37-382": "TRANSACTION_CLOSURES.md", "PR37-493": "TRANSACTION_CLOSURES.md", "PR37-432": "TRANSACTION_CLOSURES.md", "PR37-455": "TRANSACTION_CLOSURES.md", "PR37-430": "TRANSACTION_CLOSURES.md", "PR37-463": "TRANSACTION_CLOSURES.md", "PR37-464": "TRANSACTION_CLOSURES.md", "PR37-286": "TRANSACTION_CLOSURES.md", "PR37-373": "TRANSACTION_CLOSURES.md", "PR37-386": "TRANSACTION_CLOSURES.md", "PR37-392": "TRANSACTION_CLOSURES.md", "PR37-393": "TRANSACTION_CLOSURES.md", "PR37-439": "TRANSACTION_CLOSURES.md", "PR37-454": "TRANSACTION_CLOSURES.md", "PR37-456": "TRANSACTION_CLOSURES.md", "PR37-457": "TRANSACTION_CLOSURES.md", "PR37-459": "TRANSACTION_CLOSURES.md", "PR37-460": "TRANSACTION_CLOSURES.md", "PR37-489": "TRANSACTION_CLOSURES.md"}
CLOSED = "LOCAL_ENGINEERING_CLOSED"
HEX = re.compile(r"[0-9a-f]{40}")
ID = re.compile(r"PR37-[0-9]{3}")


def blob_sha(raw: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()


def read_docs(docs: Path = DOCS) -> dict[str, bytes]:
    names = [INVENTORY]
    for batch in BATCHES:
        names += [f"VALIDATION_BATCH_{batch}.md", f"BATCH_{batch}_SOURCE_PINS.json"]
    names += [path for path, _ in RELATED_REPAIRS.values()]
    names += sorted({entry[0] for entry in SUPPLEMENTAL_PARTIAL.values()})
    names += list(FUNCTIONAL_INTEGRATIONS)
    names += ['DEPENDENCY_CANDIDATE_20261227.json', 'CONNECTOR_CANDIDATE_LOCK.txt', 'INGEST_CANDIDATE_LOCK.txt', 'DEPENDENCY_CANDIDATE_EVIDENCE_20261227.json', 'DEPENDENCY_PROMOTION_EVIDENCE_20261227.json', 'DEPENDENCY_BASE_PIN_EVIDENCE_20261227.json']
    names += ["STATIC_INVENTORY_02238e3.json", "STATIC_INVENTORY_02238e3_EVIDENCE.json", "STATIC_INVENTORY_318c1c2.json", "STATIC_INVENTORY_318c1c2_EVIDENCE.json"]
    names += ["TRANSACTION_CLOSURES.md", "TRANSACTION_CLOSURES_BATCH_11.md", "TRANSACTION_CLOSURES_BATCH_12.md", "TRANSACTION_CLOSURES_BATCH_13.md", "TRANSACTION_CLOSURES_BATCH_14.md", "TRANSACTION_CLOSURES_BATCH_15.md", "TRANSACTION_CLOSURES_BATCH_16.md", "TRANSACTION_CLOSURES_BATCH_17.md", "TRANSACTION_CLOSURES_BATCH_18.md", "TRANSACTION_CLOSURES_BATCH_19.md", "TRANSACTION_CLOSURES_BATCH_20.md", "TRANSACTION_CLOSURES_BATCH_21.md", "TRANSACTION_CLOSURES_BATCH_22.md", "TRANSACTION_CLOSURES_BATCH_23.md", "TRANSACTION_CLOSURES_BATCH_24.md"]
    return {name: (docs / name).read_bytes() for name in names}


def table_rows(raw: bytes, width: int):
    # Both source tables use literal pipe-separated Markdown cells.
    for number, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        if not line.lstrip().startswith("| PR37-"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != width or not all(cells):
            raise ValueError(f"Malformed table row at line {number}")
        yield cells


def parse_inventory(raw: bytes) -> dict:
    rows = {}
    for id_, title, status, disposition in table_rows(raw, 4):
        if not ID.fullmatch(id_) or id_ in rows or status not in STATUSES:
            raise ValueError(f"Invalid inventory ID, status or duplicate: {id_}")
        rows[id_] = {"title": title, "original_status": status, "original_disposition": disposition}
    if list(rows) != [f"PR37-{i:03d}" for i in range(1, 501)]:
        raise ValueError("Inventory must contain ordered unique IDs 001–500")
    if Counter(r["original_status"] for r in rows.values()) != STATUSES:
        raise ValueError("Frozen inventory status totals do not match")
    return rows


def parse_batch(raw: bytes, batch: str, inventory: dict) -> tuple[dict, int]:
    rows = {}
    for label, counts, state, witness, remaining in table_rows(raw, 5):
        id_, separator, title = label.partition(" ")
        if not separator or id_ not in inventory or id_ in rows:
            raise ValueError(f"Unknown or repeated evidence ID: {id_}")
        if title != inventory[id_]["title"]:
            raise ValueError(f"Evidence title mismatch: {id_}")
        if state not in (BOUNDED, PARTIAL):
            raise ValueError(f"Unsupported evidence state: {id_}")
        match = re.fullmatch(r"([1-9][0-9]*)/([1-9][0-9]*)", counts)
        if not match or match[1] != match[2]:
            raise ValueError(f"Selected methods are not all passing: {id_}")
        rows[id_] = {
            "report": f"VALIDATION_BATCH_{batch}.md", "evidence_state": state,
            "selected_methods": int(match[1]), "witness": witness, "remaining_gate": remaining,
        }
    expected = BATCHES[batch]
    if len(rows) != expected["rows"] or Counter(r["evidence_state"] for r in rows.values()) != {
        BOUNDED: expected["bounded"], PARTIAL: expected["partial"],
    }:
        raise ValueError(f"Evidence row/state counts differ for batch {batch}")
    passes = sum(r["selected_methods"] for r in rows.values())
    shared = SHARED_ROWS[batch]
    if shared:
        first, second = shared
        if rows[first]["selected_methods"] != rows[second]["selected_methods"]:
            raise ValueError("Declared shared fixture method counts differ")
        rows[first]["shared_methods_with"] = second
        rows[second]["shared_methods_with"] = first
        passes -= rows[second]["selected_methods"]
    if passes != expected["passes"]:
        raise ValueError(f"Distinct selected method count differs for batch {batch}")
    return rows, passes


def parse_source_pins(raw: bytes, batch: str) -> dict:
    data = json.loads(raw)
    expected = BATCHES[batch]
    if data["reviewed_source"] != expected["source"]:
        raise ValueError("Reviewed source revision differs")
    paths = {}
    for row in data["files"]:
        path, sha = row["path"], row["sha"]
        p = PurePosixPath(path)
        if (not path or p.is_absolute() or p.as_posix() != path or ".." in p.parts or path in paths
                or not HEX.fullmatch(sha)):
            raise ValueError("Invalid or duplicate source pin")
        paths[path] = sha
    if len(paths) != expected["pins"]:
        raise ValueError("Source pin count differs")
    return paths


def parse_closure_register(raw: bytes) -> dict:
    """Reconcile machine-readable rows rather than searching prose for IDs.

    A newly reviewed document pin is necessary, but not sufficient to prove
    that a numbered item is actually closed. Reject duplicate, missing,
    unregistered and differently classified closure rows.
    """
    rows = {}
    for id_, label, remaining in table_rows(raw, 3):
        if (id_ not in LOCAL_CLOSURES or id_ in rows
                or not label.startswith(CLOSED + " — ")
                or not label[len(CLOSED) + 3:].strip()):
            raise ValueError("Invalid or duplicate local closure row")
        rows[id_] = {"declared_scope": label[len(CLOSED) + 3:],
                     "remaining_acceptance": remaining}
    if set(rows) != set(LOCAL_CLOSURES):
        raise ValueError("Closure register does not match indexed closure IDs")
    return rows


def explicit_disposition(item, inputs, closure_row):
    """Describe each original item's current evidence, not a new approval."""
    references = []
    gates = []
    def add(record, gate_key):
        if not record:
            return
        report = record.get("report")
        if report and not any(ref["report"] == report for ref in references):
            if report not in EVIDENCE_PINS or report not in inputs:
                raise ValueError("Unpinned disposition evidence")
            references.append({"report": report, "blob_sha": blob_sha(inputs[report])})
        if record.get(gate_key):
            gates.append(record[gate_key])
    add(item["follow_up_evidence"], "remaining_gate")
    add(item.get("supplemental_partial"), "remaining_gate")
    add(item.get("functional_integration"), "remaining_gate")
    if closure_row:
        # Historical evidence remains linked; the current closure gates
        # supersede its earlier (possibly repaired) limitations.
        gates.clear()
        add(item["closure"], "scope_and_remaining_gate")
        add({"report": "TRANSACTION_CLOSURES.md", **closure_row}, "remaining_acceptance")
        state = "LOCALLY_CLOSED_FORMAL_PENDING"
    elif references:
        state = "PARTIAL_PENDING"
    elif item["original_status"] == "IMPLEMENTED_VALIDATION_PENDING":
        state = "VALIDATION_PENDING"
    elif item["original_status"] == "PARTIAL_VALIDATION_PENDING":
        state = "PARTIAL_PENDING"
    else:
        state = "OPEN_PENDING"
    # Keep the frozen disposition even when this follow-up has more detail.
    return {"state": state, "formal_acceptance": "PENDING",
            "original_inventory_blob_sha": INVENTORY_PIN,
            "evidence": references,
            "remaining_gate": " | ".join(dict.fromkeys(gates)) or item["original_disposition"]}


def build_index(inputs: dict[str, bytes]) -> dict:
    inventory = parse_inventory(inputs[INVENTORY])
    if blob_sha(inputs[INVENTORY]) != INVENTORY_PIN:
        raise ValueError("Frozen inventory content differs from handoff pin")
    selected = {}
    batches = {}
    pins = {}
    for batch in BATCHES:
        report = f"VALIDATION_BATCH_{batch}.md"
        pin_file = f"BATCH_{batch}_SOURCE_PINS.json"
        rows, passes = parse_batch(inputs[report], batch, inventory)
        sources = parse_source_pins(inputs[pin_file], batch)
        if selected.keys() & rows.keys():
            raise ValueError("An evidence ID appears across multiple batches")
        for path in pins.keys() & sources.keys():
            if pins[path] != sources[path]:
                raise ValueError("Shared input source pin differs across batches")
        selected.update(rows)
        pins.update(sources)
        batches[batch] = {"ids": len(rows), "distinct_selected_methods": passes,
                          "reviewed_source": BATCHES[batch]["source"],
                          "declared_source_pins": len(sources),
                          "report_blob_sha": blob_sha(inputs[report]),
                          "pin_manifest_blob_sha": blob_sha(inputs[pin_file])}
    for id_, (report, state) in RELATED_REPAIRS.items():
        if id_ in selected or id_ not in inventory or id_ not in inputs[report].decode("utf-8"):
            raise ValueError(f"Repair reference unavailable or ambiguous: {id_}")
        selected[id_] = {"report": report, "evidence_state": state,
                         "report_blob_sha": blob_sha(inputs[report])}
    for name, expected in EVIDENCE_PINS.items():
        if blob_sha(inputs[name]) != expected:
            raise ValueError(f"Evidence document differs from reviewed pin: {name}")
    closure_rows = parse_closure_register(inputs["TRANSACTION_CLOSURES.md"])
    for id_, item in inventory.items():
        item["follow_up_evidence"] = selected.get(id_, {"evidence_state": "NO_INDEXED_BATCH_EVIDENCE"})
        item["local_engineering_status"] = "NOT_CLOSED_IN_PR51"
        if id_ in SUPPLEMENTAL_PARTIAL:
            report, new_checks, old_checks, scope = SUPPLEMENTAL_PARTIAL[id_]
            prior_state = item["follow_up_evidence"]["evidence_state"]
            prior_or_standalone = (prior_state == PARTIAL or
                (prior_state == "NO_INDEXED_BATCH_EVIDENCE" and old_checks == 0 and new_checks > 0
                 and STANDALONE_PARTIAL.get(id_) == report))
            if (not prior_or_standalone or (id_ in LOCAL_CLOSURES and id_ not in COMPLETED_PARTIAL_CLOSURES)
                    or id_ not in inputs[report].decode("utf-8")):
                raise ValueError(f"Missing or inconsistent supplemental partial evidence: {id_}")
            item["supplemental_partial"] = {"report": report, "new_selected_methods": new_checks,
                                            "previous_methods_rerun": old_checks, "remaining_gate": scope}

        if id_ in LOCAL_CLOSURES:
            report, new_checks, old_checks, scope = LOCAL_CLOSURES[id_]
            prior_state = item["follow_up_evidence"]["evidence_state"]
            prior_or_standalone = (prior_state == BOUNDED or
                (prior_state == "NO_INDEXED_BATCH_EVIDENCE" and old_checks >= 0 and new_checks > 0
                 and STANDALONE_LOCAL_CLOSURES.get(id_) == report))
            implemented_from_open = (item["original_status"] == "OPEN"
                and prior_state == "NO_INDEXED_BATCH_EVIDENCE" and new_checks > 0
                and STANDALONE_OPEN_CLOSURES.get(id_) == report)
            completed_repair = (item["original_status"] == "OPEN" and prior_state == "PARTIAL_IMPLEMENTATION_REPAIR"
                                and COMPLETED_REPAIR_CLOSURES.get(id_) == report and new_checks > 0)
            completed_partial = (prior_state == PARTIAL and id_ in SUPPLEMENTAL_PARTIAL
                                 and COMPLETED_PARTIAL_CLOSURES.get(id_) == report and new_checks > 0)
            completed_original_partial = (prior_state == PARTIAL and id_ not in SUPPLEMENTAL_PARTIAL
                                 and COMPLETED_ORIGINAL_PARTIAL_CLOSURES.get(id_) == report and new_checks > 0)
            if (id_ not in closure_rows or id_ not in inputs[report].decode("utf-8") or
                    not (implemented_from_open or completed_repair or (item["original_status"] == "IMPLEMENTED_VALIDATION_PENDING"
                                                   and (prior_or_standalone or completed_partial or completed_original_partial)))):
                raise ValueError(f"Missing closure reference or prerequisite: {id_}")
            item["local_engineering_status"] = CLOSED
            item["closure"] = {"report": report, "new_selected_methods": new_checks,
                               "previous_methods_rerun": old_checks, "scope_and_remaining_gate": scope,
                               "formal_acceptance": "PENDING"}
    for report, integration in FUNCTIONAL_INTEGRATIONS.items():
        for id_ in integration["ids"]:
            if ((id_ not in SUPPLEMENTAL_PARTIAL and STANDALONE_FUNCTIONAL.get(id_) != report)
                    or id_ not in inventory or id_ not in inputs[report].decode("utf-8")):
                raise ValueError(f"Missing functional integration reference: {id_}")
            inventory[id_]["functional_integration"] = {
                "report": report, "status": integration["status"],
                "remaining_gate": integration["remaining_gate"],
            }
    for id_, item in inventory.items():
        item["disposition"] = explicit_disposition(item, inputs, closure_rows.get(id_))
    return {
        "disposition_counts": dict(Counter(r["disposition"]["state"] for r in inventory.values())),
        "inventory_blob_sha": INVENTORY_PIN,
        "original_status_counts": dict(Counter(r["original_status"] for r in inventory.values())),
        "follow_up_evidence_counts": dict(Counter(r["follow_up_evidence"]["evidence_state"] for r in inventory.values())),
        "distinct_selected_fixture_methods": sum(b["distinct_selected_methods"] for b in batches.values()),
        "unique_declared_source_pins": len(pins),
        "local_engineering_closed": len(LOCAL_CLOSURES),
        "local_engineering_not_closed": len(inventory) - len(LOCAL_CLOSURES),
        "additional_distinct_closure_checks": sum(entry[1] for entry in LOCAL_CLOSURES.values()),
        "additional_distinct_partial_checks": sum(entry[1] for entry in SUPPLEMENTAL_PARTIAL.values()),
        "functional_integration_distinct_new_checks": sum(i["new_selected_methods"] for i in FUNCTIONAL_INTEGRATIONS.values()),
        "functional_integrations": FUNCTIONAL_INTEGRATIONS,
        "formal_verified": 0,
        "batches": batches,
        "note": "Recorded evidence only; no tests rerun, input source files read, formal status promoted, or deployment authorized.",
        "transactions": inventory,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", help="Show just one original ID, e.g. PR37-010")
    parser.add_argument("--summary", action="store_true", help="Omit individual transaction rows")
    args = parser.parse_args()
    try:
        report = build_index(read_docs())
        if args.id:
            if args.summary:
                parser.error("Choose --id or --summary, not both")
            if args.id not in report["transactions"]:
                parser.error("Unknown original transaction ID")
            report = {"id": args.id, **report["transactions"][args.id]}
        elif args.summary:
            report.pop("transactions")
        print(json.dumps(report, indent=2, ensure_ascii=False))
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(1, f"Evidence index unavailable: {exc}\n")


if __name__ == "__main__":
    main()
