"""CAP-216 Current Heads: a bounded source-availability panel, never a head writer.

GE_Dashboard_Schema.json enumerates eight head fields. This projection inspects
only a verified single-relation current_heads mapping. It never returns raw
head payloads, fabricates frozen heads, or certifies full domain parity.
"""
from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "MSC-RELATIONAL-CURRENT-HEADS-PANEL-1.0"
ERROR = "MSC-CURRENT-HEADS-216"
HEAD_FIELDS = (
    "formal_eod_head", "current_timeline_head", "current_live_wall_head",
    "master_wall_overlay", "weekly_goals_head", "calibration_state_head",
    "simulator_head", "action_calibration_head",
)
STATUSES = ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")


def build_current_heads_panel(
    *, relation_id: str | None = None,
    relational_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Bounded relation-scoped head references; no cross-relation fallback."""
    relation_id = str(relation_id or "").strip() or None
    if relation_id is not None and len(relation_id) > 300:
        raise ValueError(ERROR + ": invalid relation scope")
    if relational_state is not None and (
        not relation_id
        or relational_state.get("ok") is not True
        or not isinstance(relational_state.get("relations"), list)
        or len(relational_state["relations"]) != 1
        or not isinstance(relational_state["relations"][0], dict)
        or relational_state["relations"][0].get("relation_id") != relation_id
    ):
        raise ValueError(ERROR + ": requires verified single-relation source")
    state: Mapping[str, Any] = relational_state or {}
    raw = state.get("current_heads") if relation_id else None
    if raw is not None and not isinstance(raw, dict):
        raise ValueError(ERROR + ": current_heads source must be an object")
    heads: Mapping[str, Any] = raw or {}
    slots: list[dict[str, Any]] = []
    for field_id in HEAD_FIELDS:
        present = relation_id is not None and field_id in heads and heads[field_id] is not None
        value = heads[field_id] if present else None
        known_empty = isinstance(value, (list, dict, str)) and not bool(value)
        status = ("NO_OP" if relation_id is None else "UNKNOWN" if not present
                  else "NO_OP" if known_empty else "PARTIAL")
        slots.append({
            "field_id": field_id,
            "status": status,
            "source_present": bool(present),
            "source_key": "current_heads" if present else None,
            "source_tier": "READ_ONLY_SOURCE_REFERENCE" if present else None,
            "source_scope": "VERIFIED_RELATION_BOUNDED_SNAPSHOT" if present else None,
            "record_count": len(value) if isinstance(value, (list, dict)) else None,
            "value": None,
            "promoted_to_evidence": False,
            "completeness_verified": False,
        })
    counts = {status: sum(slot["status"] == status for slot in slots) for status in STATUSES}
    status = "NO_OP" if relation_id is None else "PARTIAL" if counts["PARTIAL"] else "UNKNOWN"
    return {
        "ok": True,
        "schema": SCHEMA,
        "source_capability": "CAP-216",
        "audit_unit": "LT-AUDIT-MIG-216",
        "source_ref": "GE_Dashboard_Schema.json",
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "status": status,
        "slots": slots,
        "slot_count": len(slots),
        "slot_status_counts": counts,
        "source_current_heads_found": raw is not None,
        "domain_parity_verified": False,
        "full_run_passed": False,
        "uncertainty": "Source head presence is not current-head accuracy, full-run validation, or writeback.",
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED",
            "read_only": True,
            "mutates_evidence": False,
            "mutates_live_or_master_wall": False,
            "mutates_consent_or_gates": False,
            "promotes_calibration": False,
            "fabricates_head_or_receipt": False,
        },
    }
