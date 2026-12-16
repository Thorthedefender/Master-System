"""Read-only migration bootstrap acceptance check against native runtime readback."""
from __future__ import annotations

import sqlite3


def verify_migration_bootstrap(controller, *, plan_id, relation_id, run_id):
    """A saved PASS is only a claim; verify its identity and current native state.

    The native consistency verifier checks current heads, not historical parity.
    A superseded or unavailable run is unverified, not permission to replay it.
    """
    def result(issues):
        return {"schema": "MSC-LT-BOOTSTRAP-READBACK-1.0",
                "ok": not issues, "issues": issues,
                "run_id": run_id, "relation_id": relation_id,
                "migration_plan_id": plan_id,
                "native_acceptance_certified": False}
    if any(not isinstance(x, str) or not x.strip() for x in
           (plan_id, relation_id, run_id)):
        return result(["missing_bound_identity"])
    try:
        state = controller.run_state(run_id)
        run = state.get("run") or {}
        metadata = run.get("metadata") or {}
        if (run.get("run_id") != run_id or run.get("relation_id") != relation_id
                or metadata.get("migration_plan_id") != plan_id
                or run.get("mode") != "learning_thor_migration_bootstrap"):
            return result(["runtime_binding_mismatch"])
        if run.get("status") != "PASS" or state.get("ok") is not True:
            return result(["native_run_not_passed"])
        receipts = state.get("receipts") or []
        for field, kind in (("boot_receipt_id", "BOOT"),
                            ("writeback_receipt_id", "WRITEBACK")):
            receipt_id = run.get(field)
            if not receipt_id or sum(
                row.get("receipt_id") == receipt_id
                and row.get("receipt_kind") == kind
                and row.get("run_id") == run_id
                and row.get("relation_id") == relation_id
                and row.get("status") == "PASS"
                for row in receipts
            ) != 1:
                return result(["missing_or_mismatched_" + kind.lower() + "_receipt"])
        audit = controller.verify_consistency(relation_id, run_id=run_id)
        if (audit.get("ok") is not True or audit.get("errors") != []
                or audit.get("run_id") != run_id
                or audit.get("relation_id") != relation_id):
            return result(["native_consistency_not_verified"])
        checks = audit.get("checks") or {}
        issues = []
        for key in ("boot_receipt_match", "boot_receipt_readback_verified",
                    "writeback_receipt_match", "health_no_verified_pending_contradiction"):
            if checks.get(key) is not True:
                issues.append("unverified_" + key)
        for key in ("persistence_readback_status", "health_reconciliation_status",
                    "receipt_coherence_status"):
            if checks.get(key) != "PASS":
                issues.append("unverified_" + key)
        if (checks.get("dashboard_section_count") != 28
                or checks.get("expected_dashboard_section_count") != 28):
            issues.append("dashboard_contract_incomplete")
        features = checks.get("feature_count")
        if (type(features) is not int or features <= 0
                or features != checks.get("expected_feature_count")):
            issues.append("feature_contract_incomplete")
        return result(issues)
    except (KeyError, ValueError, RuntimeError, TypeError, AttributeError, OSError, sqlite3.Error):
        return result(["native_readback_unavailable"])
