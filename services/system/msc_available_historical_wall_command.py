"""CAP-006 / CMD-007: source-bounded available historical wall command.

This is a guarded command adapter over the native CAP-232 Historical Wall
source-inventory report, not an unreviewed reconstructed wall. Migration
snapshots, current heads, and native EOD records must never be silently
treated as verified historical topology/frontier or promoted to live state.
No source, state, calibration, EOD, replay or receipt writes are performed.
"""
from __future__ import annotations

from typing import Any

from services.relational.msc_historical_wall_report import (
    SCHEMA as REPORT_SCHEMA,
    SOURCE_FIELDS,
    REPORT_OBLIGATIONS,
    build_historical_wall_report,
)

SCHEMA = "MSC-AVAILABLE-HISTORICAL-WALL-COMMAND-1.0"
COMMAND = "Run the available historical wall"
SOURCE_CAPABILITY = "CAP-006"
AUDIT_UNIT = "LT-AUDIT-MIG-006"
MAX_INVENTORY = 200
HISTORICAL_IMPORT_FIELDS = ("migration_wall_snapshots", "migration_head_seeds")


def execute_available_historical_wall_command(
    *, command: str, relation_id: str, relational_store: Any,
) -> dict[str, Any]:
    """Read a single scoped native source inventory, with no replay execution.

    Without a verified date/cutoff, decoder pin and reconstruction machinery,
    a historical wall remains UNKNOWN even if imported sources are populated.
    The report is explicitly non-executable as a wall model.
    """
    if not isinstance(command, str) or command.strip().casefold() != COMMAND.casefold():
        raise ValueError("unsupported historical wall command")
    if (
        not isinstance(relation_id, str)
        or not relation_id
        or len(relation_id) > 128
        or relation_id != relation_id.strip()
        or any(char.isspace() or ord(char) < 32 for char in relation_id)
    ):
        raise ValueError("bounded explicit relation_id required")

    # Only a documented read method. Never call replay/reconstruct/resolve
    # methods: most existing Historian computations persist native receipts.
    state = relational_store.state(relation_id=relation_id, limit=MAX_INVENTORY)
    report = build_historical_wall_report(
        relation_id=relation_id, relational_state=state,
    )
    if (
        report.get("schema") != REPORT_SCHEMA
        or report.get("relation_id") != relation_id
        or report.get("report_id") != "REP-019"
        or report.get("source_capability") != "CAP-232"
        or not isinstance(report.get("slots"), list)
        or [slot.get("field_id") for slot in report["slots"]] != list(SOURCE_FIELDS)
        or not isinstance(report.get("report_obligations"), list)
        or [item.get("field_id") for item in report["report_obligations"]]
           != list(REPORT_OBLIGATIONS)
        or report.get("legacy_import_promoted_to_native") is not False
        or report.get("historical_state_reconstructed_verified") is not False
        or report.get("authority", {}).get("read_only") is not True
        or report.get("authority", {}).get("mutates_live_or_formal_wall") is not False
    ):
        raise RuntimeError("CAP-232 source-audit authority contract is unverified")

    # The source-lane query is capped, but the cap is not global completeness.
    slots = []
    for slot in report["slots"]:
        count = slot.get("record_count")
        if count is not None and (type(count) is not int or not 0 <= count <= MAX_INVENTORY):
            raise RuntimeError("historical source slot exceeds bounded inventory")
        if slot.get("value") is not None or slot.get("promoted_to_evidence") is not False:
            raise RuntimeError("historical source report contains unapproved detail")
        slots.append({
            "source_field": slot["field_id"],
            "status": slot["status"],
            "bounded_record_count": count,
            "count_is_complete": False,
            "source_lane": (
                "HISTORICAL_IMPORT_REFERENCE"
                if slot["field_id"] in HISTORICAL_IMPORT_FIELDS
                else "UNCLASSIFIED_OR_NATIVE_REFERENCE_ONLY"
            ),
        })

    historical_candidates = sum(
        slot["bounded_record_count"] or 0 for slot in slots
        if slot["source_field"] in HISTORICAL_IMPORT_FIELDS
    )
    requirements = [
        {"obligation": item["field_id"], "status": "UNKNOWN",
         "verified": False, "value": None}
        for item in report["report_obligations"]
    ]
    if any(item.get("verified") is not False or item.get("value") is not None
           for item in report["report_obligations"]):
        raise RuntimeError("CAP-232 prematurely promoted unverified wall fields")

    return {
        "ok": True,
        "schema": SCHEMA,
        "source_capability": SOURCE_CAPABILITY,
        "audit_unit": AUDIT_UNIT,
        "command": COMMAND,
        "relation_id": relation_id,
        "status": (
            "HISTORICAL_IMPORT_REFERENCES_AVAILABLE_UNVERIFIED"
            if historical_candidates else "HISTORICAL_WALL_CONTEXT_UNKNOWN"
        ),
        "report_source_capability": "CAP-232",
        "report_id": "REP-019",
        "source_scope": "EXPLICIT_SINGLE_RELATION",
        "inventory_limit_per_source": MAX_INVENTORY,
        "historical_import_candidate_rows_bounded": historical_candidates,
        "inventory_complete": False,
        "source_slots": slots,
        "obligations": requirements,
        "historical_wall": None,
        "historical_topology": None,
        "historical_frontier": None,
        "historical_source_horizon": None,
        "calendar_cutoff_locked": False,
        "historical_wall_computed": False,
        "source_project_parity_verified": False,
        "native_historical_reconstruction_verified": False,
        "owner_acceptance_verified": False,
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED",
            "read_only": True,
            "historical_import_is_not_live_or_formal": True,
            "writes_historical_or_live_state": False,
            "writes_evidence_or_provenance": False,
            "writes_formal_eod_or_calibration": False,
            "runs_replay_or_recalibration": False,
            "promotes_consent_gates_or_counterpart_state": False,
            "infers_unobserved_events": False,
            "source_absence_proves_event_absence": False,
        },
    }
