"""CAP-215 Morning Operating Brief: source-bounded, read-only projection.

The forensic register ties this capability to C02/C03. An explicitly sourced
brief is not automatically present in MSC state. This renderer exposes a
bounded field audit and availability, not a fictional morning run or narrative.
"""
from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "MSC-RELATIONAL-MORNING-OPERATING-BRIEF-1.0"
ERROR = "MSC-MORNING-BRIEF-215"
SOURCE_CAPABILITY = "CAP-215"

# Stable source-contract slots. Separate native domains remain independently
# owned; none is recomputed, certified, or promoted by the report renderer.
BRIEF_SLOTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("boot_status", ("boot_status",)),
    ("pre_analytic_boot_receipt", ("pre_analytic_boot_receipt",)),
    ("day_rollover_status", ("day_rollover_status",)),
    ("current_heads", ("current_heads",)),
    ("data_horizons", ("data_horizons", "events")),
    ("system_health", ("system_health",)),
    ("thor_runtime", ("thor_runtime",)),
    ("observable_evidence", ("events",)),
    ("boundary_and_gates", ("active_gates",)),
    ("weekly_growth_objective", ("weekly_growth_objective",)),
    ("target_language_word_of_day", ("target_language_word_of_day",)),
    ("language_retention_credit", ("language_retention_credit",)),
    ("vocabulary_weekly_state", ("vocabulary_weekly_state",)),
    ("writeback_verification", ("writeback_verification",)),
    ("final_run_receipt", ("final_run_receipt",)),
)


def build_morning_operating_brief(
    *, relation_id: str | None = None,
    relational_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Only inspect a single explicitly verified relation-scoped snapshot."""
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
    slots: list[dict[str, Any]] = []
    for field_id, aliases in BRIEF_SLOTS:
        source_key = next((key for key in aliases if key in state and state[key] is not None), None) if relation_id else None
        value = state[source_key] if source_key is not None else None
        # An explicit empty source list is known empty *within this bounded
        # snapshot*, not proof of lifetime absence or a successfully run panel.
        empty = isinstance(value, (list, dict, str)) and not bool(value)
        status = ("NO_OP" if not relation_id else "UNKNOWN" if source_key is None
                  else "NO_OP" if empty else "PARTIAL")
        slots.append({
            "field_id": field_id,
            "status": status,
            "source_present": source_key is not None,
            "source_key": source_key,
            "source_tier": "READ_ONLY_SOURCE_REFERENCE" if source_key else None,
            "record_count": len(value) if isinstance(value, (list, dict)) else None,
            "value": None,  # Never render unrestricted text or inferred internals.
            "source_scope": "VERIFIED_RELATION_BOUNDED_SNAPSHOT" if source_key else None,
            "promoted_to_evidence": False,
            "completeness_verified": False,
        })
    counts = {s: sum(item["status"] == s for item in slots)
              for s in ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")}
    status = "NO_OP" if not relation_id else "PARTIAL" if counts["PARTIAL"] else "UNKNOWN"
    return {
        "ok": True,
        "schema": SCHEMA,
        "audit_unit": "LT-AUDIT-MIG-215",
        "source_capability": SOURCE_CAPABILITY,
        "source_evidence_register": "C02/C03",
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "status": status,
        "slots": slots,
        "slot_count": len(slots),
        "slot_status_counts": counts,
        "source_morning_brief_found": bool(relation_id and state.get("morning_operating_brief") is not None),
        "source_morning_brief_validated": False,
        "report_date": None,
        "narrative": None,
        "domain_parity_verified": False,
        "full_run_passed": False,
        "uncertainty": "Missing source slots remain UNKNOWN; populated slots are PARTIAL until validated.",
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED",
            "read_only": True,
            "mutates_evidence": False,
            "mutates_live_or_master_wall": False,
            "mutates_consent_or_gates": False,
            "infers_counterpart_private_state": False,
            "auto_executes_objectives": False,
            "fabricates_morning_receipt_or_writeback": False,
        },
    }
