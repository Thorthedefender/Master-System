"""CAP-217 Data Horizons: verified relation-scoped source availability only.

The source dashboard requires a Data Horizons section, but no source-run
horizon values are certified here. Known native writeback horizon field names
are inspected as references; event inventory is separately identified and must
never be presented as a validated event-ledger horizon.
"""
from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "MSC-RELATIONAL-DATA-HORIZONS-PANEL-1.0"
ERROR = "MSC-DATA-HORIZONS-217"
HORIZON_FIELDS = (
    "event_ledger_horizon", "timeline_index_horizon",
    "temporal_learning_horizon", "event_register_horizon",
    "daily_state_date", "runtime_state_date", "current_heads_date",
    "observed_event_inventory",
)
STATUS_SET = ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")


def build_data_horizons_panel(
    *, relation_id: str | None = None,
    relational_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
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
    raw = state.get("data_horizons") if relation_id else None
    events = state.get("events") if relation_id else None
    if raw is not None and not isinstance(raw, dict):
        raise ValueError(ERROR + ": data_horizons source must be an object")
    if events is not None and (
        not isinstance(events, list) or any(
            not isinstance(item, dict) or (
                item.get("relation_id") is not None
                and item["relation_id"] != relation_id
            ) for item in events
        )
    ):
        raise ValueError(ERROR + ": events require a bounded single-relation list")
    horizons: Mapping[str, Any] = raw or {}
    slots: list[dict[str, Any]] = []
    for field in HORIZON_FIELDS:
        inventory = field == "observed_event_inventory"
        available = events if inventory else horizons.get(field)
        present = bool(relation_id) and (
            events is not None if inventory else field in horizons and available is not None
        )
        empty = isinstance(available, (list, dict, str)) and not bool(available)
        status = ("NO_OP" if relation_id is None else "UNKNOWN" if not present
                  else "NO_OP" if empty else "PARTIAL")
        key = "events" if inventory else "data_horizons"
        slots.append({
            "field_id": field,
            "status": status,
            "source_present": bool(present),
            "source_key": key if present else None,
            "source_tier": "READ_ONLY_SOURCE_REFERENCE" if present else None,
            "source_scope": "VERIFIED_RELATION_BOUNDED_SNAPSHOT" if present else None,
            "record_count": len(available) if present and isinstance(available, (list, dict)) else None,
            "value": None,
            "promoted_to_evidence": False,
            "completeness_verified": False,
        })
    counts = {status: sum(x["status"] == status for x in slots) for status in STATUS_SET}
    status = "NO_OP" if relation_id is None else "PARTIAL" if counts["PARTIAL"] else "UNKNOWN"
    return {
        "ok": True,
        "schema": SCHEMA,
        "source_capability": "CAP-217",
        "audit_unit": "LT-AUDIT-MIG-217",
        "source_ref": "GE_Dashboard_Schema.json",
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "status": status,
        "slot_count": len(slots),
        "slots": slots,
        "slot_status_counts": counts,
        "data_horizons_source_found": raw is not None,
        "event_inventory_source_found": events is not None,
        "domain_parity_verified": False,
        "full_run_passed": False,
        "uncertainty": "Event inventory is not an event-ledger horizon; head dates and source-run completeness are unverified.",
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED",
            "read_only": True,
            "mutates_evidence": False,
            "mutates_runtime_or_history": False,
            "mutates_live_or_master_wall": False,
            "mutates_consent_or_gates": False,
            "fabricates_horizon_or_receipt": False,
        },
    }
