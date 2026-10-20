"""CAP-236 Repair/Regression report: bounded source audit, never test execution.

Learning Thor C03 and repair artifacts do not establish an authenticated native
repair-results producer. Source inventory is not a PASS, fixed fault, accepted
regression, owner review, or approval to clear a migration freeze.
"""
from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "MSC-RELATIONAL-REPAIR-REGRESSION-REPORT-1.0"
ERROR = "MSC-REPAIR-REGRESSION-REPORT-236"
SOURCE_FIELDS = (("repair_cases","REPAIR_CASE_SOURCE_NOT_VERIFIED_FIX"),("focused_regression_runs","FOCUSED_TEST_SOURCE_NOT_VERIFIED_PASS"),("cross_regression_runs","CROSS_REGRESSION_SOURCE_NOT_VERIFIED_PASS"),("pending_live_validations","PENDING_VALIDATION_NOT_ACCEPTANCE"))
REPORT_OBLIGATIONS = ("source_grounded_fault_and_reproduction","scoped_repair_and_change_lineage","focused_regression_fixture_and_result","cross_regression_side_effect_check","regression_failure_and_reopen_policy","pending_live_validation_resolution","migration_freeze_defect_disposition","owner_review_and_native_receipt",)
STATUSES = ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")
MAX_ROWS = 200


def build_repair_regression_report(
    *, relation_id: str | None = None,
    relational_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Strict relation-bound, redacted optional inventory; never run a repair."""
    relation_id = str(relation_id or "").strip() or None
    if relation_id is not None and len(relation_id) > 300:
        raise ValueError(ERROR + ": invalid relation scope")
    if relational_state is not None and (
        not isinstance(relational_state, Mapping)
        or not relation_id
        or relational_state.get("ok") is not True
        or not isinstance(relational_state.get("relations"), list)
        or len(relational_state["relations"]) != 1
        or not isinstance(relational_state["relations"][0], dict)
        or relational_state["relations"][0].get("relation_id") != relation_id
    ):
        raise ValueError(ERROR + ": requires verified single-relation source")
    state: Mapping[str, Any] = relational_state or {}
    slots = []
    for field, lane in SOURCE_FIELDS:
        rows = state.get(field) if relation_id else None
        if rows is not None and (
            not isinstance(rows, list)
            or len(rows) > MAX_ROWS
            or any(not isinstance(row, dict) or
                   row.get("relation_id") != relation_id for row in rows)
        ):
            raise ValueError(ERROR + ": invalid bounded relation-matched rows for " + field)
        present = rows is not None
        status = ("NO_OP" if relation_id is None else
                  "UNKNOWN" if not present else
                  "NO_OP" if not rows else "PARTIAL")
        slots.append({
            "field_id": field, "source_lane": lane, "status": status,
            "source_present": present,
            "source_key": field if present else None,
            "source_tier": "READ_ONLY_SOURCE_REFERENCE" if present else None,
            "source_scope": "VERIFIED_RELATION_BOUNDED_SNAPSHOT" if present else None,
            "record_count": len(rows) if present else None,
            "record_count_kind": "BOUNDED_INVENTORY_ROWS" if present else None,
            "value": None, "promoted_to_evidence": False,
            "completeness_verified": False,
        })
    counts = {name: sum(x["status"] == name for x in slots) for name in STATUSES}
    status = "NO_OP" if relation_id is None else "PARTIAL" if counts["PARTIAL"] else "UNKNOWN"
    checks = [{"field_id": name, "status": "NO_OP" if relation_id is None else "UNKNOWN",
               "verified": False, "value": None} for name in REPORT_OBLIGATIONS]
    return {
        "ok": True, "schema": SCHEMA,
        "source_capability": "CAP-236", "audit_unit": "LT-AUDIT-MIG-236",
        "source_ref": "Learning Thor C03 + repair artifacts",
        "report_kind": "REPAIR_REGRESSION_SOURCE_AUDIT_ONLY",
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "status": status, "slot_count": len(slots), "slots": slots,
        "slot_status_counts": counts, "report_obligations": checks,
        "report_obligation_count": len(checks),
        "native_repair_source_wired": False,
        "focused_regression_executed": False,
        "cross_regression_executed": False,
        "live_validation_executed": False,
        "repair_verified": False,
        "fix_authorized": False,
        "regression_result_verified": False,
        "migration_freeze_cleared": False,
        "bounded_inventories_complete": False,
        "source_project_parity_verified": False,
        "cross_relation_exposure": False,
        "claimed_pass_treated_as_verified": False,
        "source_artifact_treated_as_executable_result": False,
        "domain_parity_verified": False,
        "full_run_passed": False,
        "uncertainty": (
            "C03 repair artifacts are not verified native repair outputs. "
            "No repair producer is wired: optional source rows cannot prove a "
            "focused/cross-regression PASS, live-validation closure, freeze "
            "clearance, owner approval, or behavioral source parity."
        ),
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED", "read_only": True,
            "executes_focused_or_cross_regressions": False,
            "executes_or_approves_repairs": False,
            "mutates_evidence_or_provenance": False,
            "mutates_relational_wall_or_calibration": False,
            "mutates_consent_or_gates": False,
            "clears_migration_freeze_defects": False,
            "fabricates_pass_or_repair_receipts": False,
        },
    }
