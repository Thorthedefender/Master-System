"""CAP-224 Trajectory: bounded read-only source availability for one relation.

Availability is not a delta, velocity, acceleration, timebase or confidence
measurement. Native trajectory engines retain computation and writeback authority.
"""
from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "MSC-RELATIONAL-TRAJECTORY-PANEL-1.0"
ERROR = "MSC-TRAJECTORY-224"
SOURCE_FIELD = "trajectory_delta_velocity_acceleration"
STATUSES = ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")


def build_trajectory_panel(
    *, relation_id: str | None = None,
    relational_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Audit one verified relation's opaque trajectory source without interpreting it."""
    relation_id = str(relation_id or "").strip() or None
    if relation_id is not None and len(relation_id) > 300:
        raise ValueError(ERROR + ": invalid relation scope")
    if relational_state is not None and (
        not relation_id or relational_state.get("ok") is not True
        or not isinstance(relational_state.get("relations"), list)
        or len(relational_state["relations"]) != 1
        or not isinstance(relational_state["relations"][0], dict)
        or relational_state["relations"][0].get("relation_id") != relation_id
    ):
        raise ValueError(ERROR + ": requires verified single-relation source")

    state: Mapping[str, Any] = relational_state or {}
    raw = state.get(SOURCE_FIELD) if relation_id else None
    if raw is not None and not isinstance(raw, dict):
        raise ValueError(ERROR + ": trajectory source must be an object")
    if raw is not None and "relation_id" in raw and raw["relation_id"] != relation_id:
        raise ValueError(ERROR + ": cross-relation trajectory source rejected")

    present = raw is not None
    status = ("NO_OP" if relation_id is None else "UNKNOWN" if not present
              else "NO_OP" if not raw else "PARTIAL")
    slot = {
        "field_id": SOURCE_FIELD,
        "status": status,
        "source_present": present,
        "source_key": SOURCE_FIELD if present else None,
        "source_tier": "READ_ONLY_SOURCE_REFERENCE" if present else None,
        "source_scope": "VERIFIED_RELATION_BOUNDED_SNAPSHOT" if present else None,
        # This counts top-level source keys, never verified trajectory samples.
        "record_count": len(raw) if present else None,
        "record_count_kind": "TOP_LEVEL_SOURCE_KEYS" if present else None,
        "value": None,
        "promoted_to_evidence": False,
        "completeness_verified": False,
    }
    counts = {key: int(status == key) for key in STATUSES}
    panel_status = ("NO_OP" if relation_id is None else
                    "PARTIAL" if status == "PARTIAL" else "UNKNOWN")
    return {
        "ok": True,
        "schema": SCHEMA,
        "source_capability": "CAP-224",
        "audit_unit": "LT-AUDIT-MIG-224",
        "source_ref": "GE_Dashboard_Schema.json",
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "status": panel_status,
        "slot_count": 1,
        "slots": [slot],
        "slot_status_counts": counts,
        "trajectory_source_found": present,
        "source_relation_id_verified": (
            raw is not None and raw.get("relation_id") == relation_id
        ),
        "delta_verified": False,
        "velocity_verified": False,
        "acceleration_verified": False,
        "baseline_timebase_verified": False,
        "historical_live_separation_verified": False,
        "gate_and_consent_verified": False,
        "domain_parity_verified": False,
        "full_run_passed": False,
        "uncertainty": (
            "Trajectory source presence does not verify measured change, "
            "delta, velocity, acceleration, trend, baseline, confidence, "
            "valid timebase, gate clearance or an executed receipt."
        ),
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED",
            "read_only": True,
            "mutates_trajectory_or_historical_state": False,
            "mutates_evidence_or_observations": False,
            "mutates_relational_wall_or_calibration": False,
            "mutates_consent_or_gates": False,
            "runs_trajectory_engine": False,
            "fabricates_trajectory_or_receipt": False,
        },
    }
