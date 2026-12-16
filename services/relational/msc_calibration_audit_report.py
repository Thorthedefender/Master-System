"""CAP-235 / REP-024: relation-scoped Calibration Audit source report.

Residual and candidate records, replay attempts, and promotion records are
distinct native inventories. Their presence is not successful replay, owner
promotion, a calibrated change, correct residuals, or a verified report.
No calibration engine is invoked and no private payload is exported.
"""
from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "MSC-RELATIONAL-CALIBRATION-AUDIT-REPORT-1.0"
ERROR = "MSC-CALIBRATION-AUDIT-REPORT-235"
SOURCE_FIELDS = (
    ("calibration_residual_evaluations", "NATIVE_RESIDUAL_INVENTORY"),
    ("calibration_candidate_staging_evaluations", "STAGED_CANDIDATES_NOT_APPROVED"),
    ("calibration_historical_replay_validations", "REPLAY_ATTEMPTS_NOT_ACCEPTANCE"),
    ("calibration_append_only_promotions", "PROMOTION_RECORDS_NOT_VERIFIED_AUTHORITY"),
)
REPORT_OBLIGATIONS = (
    "old_calibration_baseline",
    "proposed_new_calibration",
    "source_grounded_anchors",
    "measured_residuals",
    "historical_replay_validation",
    "owner_promotion_decision",
    "append_only_version_lineage",
)
STATUSES = ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")


def build_calibration_audit_report(
    *, relation_id: str | None = None,
    relational_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Redacted native-source inventory for one already-verified relation."""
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
    slots: list[dict[str, Any]] = []
    for field, lane in SOURCE_FIELDS:
        source = state.get(field) if relation_id else None
        if source is not None and (
            not isinstance(source, list) or any(
                not isinstance(item, dict)
                or item.get("relation_id") != relation_id
                for item in source
            )
        ):
            raise ValueError(ERROR + ": requires relation-matched object rows for " + field)
        present = source is not None
        status = ("NO_OP" if relation_id is None else "UNKNOWN" if not present
                  else "NO_OP" if not source else "PARTIAL")
        slots.append({
            "field_id": field,
            "source_lane": lane,
            "status": status,
            "source_present": present,
            "source_key": field if present else None,
            "source_tier": "READ_ONLY_SOURCE_REFERENCE" if present else None,
            "source_scope": "VERIFIED_RELATION_BOUNDED_SNAPSHOT" if present else None,
            "record_count": len(source) if present else None,
            "record_count_kind": "BOUNDED_INVENTORY_ROWS" if present else None,
            "value": None,
            "promoted_to_evidence": False,
            "completeness_verified": False,
        })
    counts = {k: sum(x["status"] == k for x in slots) for k in STATUSES}
    status = "NO_OP" if relation_id is None else "PARTIAL" if counts["PARTIAL"] else "UNKNOWN"
    obligations = [
        {"field_id": key, "status": "NO_OP" if relation_id is None else "UNKNOWN",
         "verified": False, "value": None}
        for key in REPORT_OBLIGATIONS
    ]
    return {
        "ok": True,
        "schema": SCHEMA,
        "source_capability": "CAP-235",
        "audit_unit": "LT-AUDIT-MIG-235",
        "source_ref": "Learning Thor / REP-024 Calibration Audit",
        "report_id": "REP-024",
        "report_kind": "CALIBRATION_AUDIT_SOURCE_INVENTORY_ONLY",
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "status": status,
        "slot_count": len(slots),
        "slots": slots,
        "slot_status_counts": counts,
        "report_obligations": obligations,
        "report_obligation_count": len(obligations),
        "native_residual_inventory_found": slots[0]["source_present"],
        "native_staging_inventory_found": slots[1]["source_present"],
        "native_replay_inventory_found": slots[2]["source_present"],
        "native_promotion_inventory_found": slots[3]["source_present"],
        "old_new_parameter_parity_verified": False,
        "anchor_eligibility_verified": False,
        "residual_accuracy_verified": False,
        "replay_validation_verified": False,
        "owner_promotion_verified": False,
        "consent_gates_verified": False,
        "append_only_lineage_verified": False,
        "historical_live_separation_verified": False,
        "bounded_inventories_complete": False,
        "source_project_parity_verified": False,
        "cross_relation_exposure": False,
        "staging_treated_as_promotion": False,
        "replay_attempt_treated_as_validation": False,
        "domain_parity_verified": False,
        "full_run_passed": False,
        "uncertainty": (
            "Native calibration inventories are not proof of valid old/new "
            "parameters, eligible anchors, accurate residuals, passed historical "
            "replay, owner-authorized promotion or complete append-only lineage."
        ),
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED",
            "read_only": True,
            "mutates_calibration_profiles_or_candidates": False,
            "mutates_replay_validations_or_promotions": False,
            "mutates_relational_wall_or_live_state": False,
            "mutates_evidence_or_provenance": False,
            "mutates_consent_or_gates": False,
            "executes_calibration_replay_or_promotion": False,
            "fabricates_replay_pass_or_promotion_receipt": False,
        },
    }
