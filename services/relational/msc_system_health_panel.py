"""CAP-218 System Health: source-bounded read-only availability panel.

GE_Dashboard_Schema.json names SYSTEM_HEALTH but does not define an
authoritative health-metric schema. Do not invent health checks, an all-clear
status, a green heartbeat, or a successful system run from mere source presence.
"""
from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "MSC-RELATIONAL-SYSTEM-HEALTH-PANEL-1.0"
ERROR = "MSC-SYSTEM-HEALTH-218"
STATUSES = ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")
SOURCE_FIELD = "system_health"


def build_system_health_panel(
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
    raw = state.get(SOURCE_FIELD) if relation_id else None
    if raw is not None and not isinstance(raw, dict):
        raise ValueError(ERROR + ": system_health source must be an object")
    present = raw is not None
    empty = present and not raw
    status = ("NO_OP" if not relation_id else "UNKNOWN" if not present
              else "NO_OP" if empty else "PARTIAL")
    slots = [{
        "field_id": SOURCE_FIELD,
        "status": status,
        "source_present": present,
        "source_key": SOURCE_FIELD if present else None,
        "source_tier": "READ_ONLY_SOURCE_REFERENCE" if present else None,
        "source_scope": "VERIFIED_RELATION_BOUNDED_SNAPSHOT" if present else None,
        "record_count": len(raw) if present else None,
        "value": None,
        "promoted_to_evidence": False,
        "completeness_verified": False,
    }]
    counts = {key: sum(x["status"] == key for x in slots) for key in STATUSES}
    panel_status = ("NO_OP" if not relation_id else
                    "PARTIAL" if counts["PARTIAL"] else "UNKNOWN")
    return {
        "ok": True,
        "schema": SCHEMA,
        "source_capability": "CAP-218",
        "audit_unit": "LT-AUDIT-MIG-218",
        "source_ref": "GE_Dashboard_Schema.json",
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "status": panel_status,
        "slot_count": len(slots),
        "slots": slots,
        "slot_status_counts": counts,
        "system_health_source_found": present,
        "health_checks_passed": None,
        "source_health_report_verified": False,
        "domain_parity_verified": False,
        "full_run_passed": False,
        "uncertainty": "Health source availability does not prove health, freshness, passing checks, or a successful run.",
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED",
            "read_only": True,
            "mutates_health_or_runtime": False,
            "mutates_evidence": False,
            "mutates_live_or_master_wall": False,
            "mutates_consent_or_gates": False,
            "fabricates_health_status_or_receipt": False,
        },
    }
