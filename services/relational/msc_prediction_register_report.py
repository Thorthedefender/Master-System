"""CAP-234 / REP-021: prediction register report, read-only bounded projection.

Native CAP-191 preregistrations and forecasts may be inventoried here, but
entry presence is not authenticated scoring, resolved outcomes, a valid
falsifier, or proof of the source-project report. Prediction contents stay
confidential; this projection never preregisters, scores or reclassifies.
"""
from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "MSC-RELATIONAL-PREDICTION-REGISTER-REPORT-1.0"
ERROR = "MSC-PREDICTION-REGISTER-REPORT-234"
SOURCE_FIELDS = (
    ("prediction_register_entries", "NATIVE_PREREGISTRATION_INVENTORY"),
    ("forecasts", "FORECAST_CONTEXT_NOT_PREDICTION_OUTCOMES"),
)
REPORT_OBLIGATIONS = (
    "preregistered_claim",
    "frozen_evidence_cutoff",
    "explicit_falsifier",
    "naturalistic_outcome",
    "score_and_error",
    "resolution_status",
    "append_only_lineage",
)
STATUSES = ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")


def build_prediction_register_report(
    *, relation_id: str | None = None,
    relational_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Expose availability only from a verified one-relation snapshot."""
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
        raw = state.get(field) if relation_id else None
        if raw is not None and (
            not isinstance(raw, list)
            or any(not isinstance(item, dict) or
                   item.get("relation_id") != relation_id for item in raw)
        ):
            raise ValueError(ERROR + ": requires relation-matched object rows for " + field)
        present = raw is not None
        slot_status = ("NO_OP" if relation_id is None else "UNKNOWN" if not present
                       else "NO_OP" if not raw else "PARTIAL")
        slots.append({
            "field_id": field,
            "source_lane": lane,
            "status": slot_status,
            "source_present": present,
            "source_key": field if present else None,
            "source_tier": "READ_ONLY_SOURCE_REFERENCE" if present else None,
            "source_scope": "VERIFIED_RELATION_BOUNDED_SNAPSHOT" if present else None,
            "record_count": len(raw) if present else None,
            "record_count_kind": "BOUNDED_INVENTORY_ROWS" if present else None,
            "value": None,
            "promoted_to_evidence": False,
            "completeness_verified": False,
        })
    counts = {name: sum(item["status"] == name for item in slots) for name in STATUSES}
    status = "NO_OP" if relation_id is None else "PARTIAL" if counts["PARTIAL"] else "UNKNOWN"
    obligations = [
        {"field_id": key, "status": "NO_OP" if relation_id is None else "UNKNOWN",
         "verified": False, "value": None}
        for key in REPORT_OBLIGATIONS
    ]
    return {
        "ok": True,
        "schema": SCHEMA,
        "source_capability": "CAP-234",
        "audit_unit": "LT-AUDIT-MIG-234",
        "source_ref": "Learning Thor / REP-021 Prediction Register",
        "report_id": "REP-021",
        "report_kind": "PREDICTION_REGISTER_SOURCE_AUDIT_ONLY",
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "status": status,
        "slot_count": len(slots),
        "slots": slots,
        "slot_status_counts": counts,
        "report_obligations": obligations,
        "report_obligation_count": len(obligations),
        "native_register_source_found": slots[0]["source_present"],
        "forecast_context_source_found": slots[1]["source_present"],
        "preregistered_claims_verified": False,
        "frozen_cutoffs_verified": False,
        "falsifiers_verified": False,
        "naturalistic_outcomes_verified": False,
        "score_error_verified": False,
        "resolution_status_verified": False,
        "append_only_lineage_verified": False,
        "snapshot_inventory_complete": False,
        "source_project_parity_verified": False,
        "cross_relation_exposure": False,
        "confidence_or_forecast_promoted_to_outcome": False,
        "domain_parity_verified": False,
        "full_run_passed": False,
        "uncertainty": (
            "Bounded native register entries and contextual forecasts do not "
            "authenticate claims, frozen cutoffs, falsifiers, naturalistic outcomes, "
            "calibration score/error, resolution state, append-only integrity, or "
            "source-project parity."
        ),
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED",
            "read_only": True,
            "mutates_preregistration_or_scores": False,
            "mutates_predictions_or_forecasts": False,
            "mutates_evidence_or_provenance": False,
            "mutates_consent_gates_or_relational_wall": False,
            "runs_scoring_or_outcome_adjudication": False,
            "fabricates_prediction_outcome_or_receipt": False,
            "promotes_forecasts_to_outcome_evidence": False,
        },
    }
