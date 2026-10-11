"""CAP-227 Unknowns/Confidence: relation-scoped, redacted dashboard projection.

Unknown, censored, conflicting and unsampled evidence is not negative evidence,
confidence and inference cannot be fabricated, and a source record is not
domain-validated knowledge. CAP-186 owns uncertainty policy; CAP-139 owns
qualitative confidence strengthening. This panel invokes neither.
"""
from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "MSC-RELATIONAL-UNKNOWNS-CONFIDENCE-PANEL-1.0"
ERROR = "MSC-UNKNOWNS-CONFIDENCE-PANEL-227"
SOURCE_FIELD = "unknowns_and_confidence"
STATUSES = ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")


def build_unknowns_confidence_panel(
    *, relation_id: str | None = None,
    relational_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Expose only typed source availability; never export raw unknowns or scores."""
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
    raw = state.get(SOURCE_FIELD) if relation_id else None
    if raw is not None and not isinstance(raw, dict):
        raise ValueError(ERROR + ": unknowns/confidence source must be an object")
    if raw is not None and "relation_id" in raw and raw["relation_id"] != relation_id:
        raise ValueError(ERROR + ": cross-relation unknowns/confidence source rejected")

    present = raw is not None
    slot_status = ("NO_OP" if relation_id is None else "UNKNOWN" if not present
                   else "NO_OP" if not raw else "PARTIAL")
    slot = {
        "field_id": SOURCE_FIELD,
        "status": slot_status,
        "source_present": present,
        "source_key": SOURCE_FIELD if present else None,
        "source_tier": "READ_ONLY_SOURCE_REFERENCE" if present else None,
        "source_scope": "VERIFIED_RELATION_BOUNDED_SNAPSHOT" if present else None,
        # Top-level keys are not observed unknowns, proof packets or scores.
        "record_count": len(raw) if present else None,
        "record_count_kind": "TOP_LEVEL_SOURCE_KEYS" if present else None,
        "value": None,
        "promoted_to_evidence": False,
        "completeness_verified": False,
    }
    counts = {key: int(slot_status == key) for key in STATUSES}
    panel_status = ("NO_OP" if relation_id is None else
                    "PARTIAL" if slot_status == "PARTIAL" else "UNKNOWN")
    return {
        "ok": True,
        "schema": SCHEMA,
        "source_capability": "CAP-227",
        "audit_unit": "LT-AUDIT-MIG-227",
        "source_ref": "GE_Dashboard_Schema.json",
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "status": panel_status,
        "slot_count": 1,
        "slots": [slot],
        "slot_status_counts": counts,
        "unknowns_confidence_source_found": present,
        "source_relation_id_verified": raw is not None and raw.get("relation_id") == relation_id,
        "unknowns_enumeration_verified": False,
        "missingness_coverage_verified": False,
        "censoring_and_conflicts_verified": False,
        "source_lineage_verified": False,
        "confidence_calibration_verified": False,
        "confidence_direction_verified": False,
        "historical_live_separation_verified": False,
        "domain_parity_verified": False,
        "full_run_passed": False,
        "missingness_interpreted_as_negative": False,
        "uncertainty_collapsed_to_certainty": False,
        "confidence_score_inferred": False,
        "uncertainty": (
            "Source availability is not evidence coverage, an enumerated unknown, "
            "a calibrated confidence estimate, a direction of change, or a "
            "verified source lineage. Missing and censored data stay unknown."
        ),
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED",
            "read_only": True,
            "mutates_observations_or_evidence": False,
            "mutates_counterpart_or_relationship_wall": False,
            "mutates_confidence_or_uncertainty_policy": False,
            "mutates_calibration_consent_or_gates": False,
            "runs_confidence_or_uncertainty_engine": False,
            "promotes_unknowns_to_negative_evidence": False,
            "fabricates_confidence_or_receipt": False,
        },
    }
