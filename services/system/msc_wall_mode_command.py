"""CAP-015 / CMD-016: bounded, context-aware, read-only wall-mode alias.

Reuse canonical MSC CAP-009 current/formal status and CAP-006 historical
source inspection. A source or frozen-head *reference* does not establish
observed numeric wall, frontier, topology, source parity or consent. There is
no new wall engine, inference, replay, source ingestion or mutation here.
"""
from __future__ import annotations

from typing import Any, Callable

from services.system.msc_current_status_shorthand import (
    execute_current_status_shorthand,
)
from services.system.msc_available_historical_wall_command import (
    execute_available_historical_wall_command,
)

SCHEMA = "MSC-WALL-MODE-COMMAND-1.0"
SOURCE_CAPABILITY = "CAP-015"
AUDIT_UNIT = "LT-AUDIT-MIG-015"
COMMAND = "wall"
LANES = frozenset({"current", "formal", "historical"})
WALL_AXES = ("C", "F", "I", "CP", "Aff", "R", "S", "RC")
HISTORICAL_CAP = 200


def _relation(value: Any) -> str:
    if (not isinstance(value, str) or not value or len(value) > 128
            or value != value.strip()
            or any(ch.isspace() or ord(ch) < 32 for ch in value)):
        raise ValueError("CAP-015 requires bounded explicit relation_id")
    return value


def _readonly_contract(authority: Any, *, historical: bool) -> None:
    if not isinstance(authority, dict) or authority.get("read_only") is not True:
        raise RuntimeError("CAP-015 native source is not proven read-only")
    if historical:
        required = ("writes_historical_or_live_state",
                    "writes_evidence_or_provenance",
                    "writes_formal_eod_or_calibration",
                    "runs_replay_or_recalibration",
                    "promotes_consent_gates_or_counterpart_state")
    else:
        required = ("writes_formal_or_live_wall",
                    "creates_or_relabels_evidence",
                    "mutates_calibration_or_gate_or_consent",
                    "runs_growth_or_historian_engines",
                    "infers_counterpart_private_state")
    if any(authority.get(field) is not False for field in required):
        raise RuntimeError("CAP-015 source lacks required no-mutation guarantees")


def _empty_axes() -> dict[str, dict[str, Any]]:
    return {
        axis: {"status": "UNKNOWN_UNVERIFIED",
               "value": None, "source_grounded_numeric": False}
        for axis in WALL_AXES
    }


def _current_projection(source: dict[str, Any], lane: str) -> dict[str, Any]:
    if (source.get("schema") != "MSC-CURRENT-STATUS-SHORTHAND-1.0"
            or source.get("source_capability") != "CAP-009"
            or source.get("status") != "PARTIAL_SOURCE_BOUNDED_CURRENT_STATUS"
            or source.get("source_project_parity_verified") is not False):
        raise RuntimeError("CAP-015 current status provenance incompatible")
    _readonly_contract(source.get("authority"), historical=False)
    heads = source.get("canonical_heads")
    if not isinstance(heads, dict):
        raise RuntimeError("CAP-015 missing canonical heads")
    formal = heads.get("formal_eod")
    runtime_head = heads.get("current_runtime")
    live = heads.get("current_live_wall")
    if not all(isinstance(x, dict) for x in (formal,runtime_head,live)):
        raise RuntimeError("CAP-015 incomplete canonical head projection")
    if (formal.get("live_state_substituted_for_formal") is not False
            or live.get("live_wall_values_verified") is not False
            or live.get("live_wall_currentness_verified") is not False):
        raise RuntimeError("CAP-015 source wrongly promotes wall authority")
    if lane == "current":
        return {
            "status": "CURRENT_LIVE_SNAPSHOT_REFERENCE_WALL_UNKNOWN",
            "source_lanes": ["CAP-009_CURRENT_RUNTIME", "CAP-009_CURRENT_LIVE_SNAPSHOT"],
            "local_date": source.get("local_date"),
            "snapshot_id": live.get("snapshot_id"),
            "snapshot_as_of_time": live.get("snapshot_as_of_time"),
            "latest_eligible_event_id": live.get("latest_eligible_event_id"),
            "native_runtime_receipt_integrity_verified": (
                runtime_head.get("native_receipts_verified") is True),
            "native_runtime_horizon_matches_latest_eligible_event": (
                live.get("native_runtime_horizon_matches_latest_eligible_event") is True),
            "wall_source_horizon_verified": False,
            "source_date_is_numerical_wall_validation": False,
            "pending_branch_inventory_complete": False,
            "underlying_native_state": source.get("status"),
            "unknowns": list(source.get("unknowns") or []),
        }
    return {
        "status": "FORMAL_FROZEN_REFERENCE_WALL_CONTENT_UNKNOWN",
        "source_lanes": ["CAP-009_FORMAL_FROZEN_BASELINE_REFERENCE"],
        "local_date": source.get("local_date"),
        "formal_close_id": formal.get("close_id"),
        "formal_close_date": formal.get("close_date"),
        "formal_snapshot_id": formal.get("snapshot_id"),
        "native_freeze_reference_present": (
            formal.get("native_freeze_reference_verified") is True),
        "full_formal_wall_freeze_readback_verified": False,
        "formal_wall_source_horizon_verified": False,
        "formal_wall_values_verified": False,
        "live_snapshot_promoted_to_formal": False,
        "underlying_native_state": formal.get("status"),
        "unknowns": [
            "full_formal_wall_freeze_readback",
            "source_project_formal_wall_values_and_morphology",
            "source_cutoff_and_branch_carry_parity",
        ],
    }


def _historical_projection(source: dict[str, Any]) -> dict[str, Any]:
    if (source.get("schema") != "MSC-AVAILABLE-HISTORICAL-WALL-COMMAND-1.0"
            or source.get("source_capability") != "CAP-006"
            or source.get("report_source_capability") != "CAP-232"
            or source.get("report_id") != "REP-019"
            or source.get("historical_wall_computed") is not False
            or source.get("native_historical_reconstruction_verified") is not False
            or source.get("calendar_cutoff_locked") is not False
            or source.get("source_project_parity_verified") is not False
            or source.get("inventory_complete") is not False):
        raise RuntimeError("CAP-015 historical wall report provenance incompatible")
    _readonly_contract(source.get("authority"), historical=True)
    slots = source.get("source_slots")
    if (not isinstance(slots, list) or len(slots) != 5
            or source.get("inventory_limit_per_source") != HISTORICAL_CAP):
        raise RuntimeError("CAP-015 historical source slots are unbounded/incompatible")
    safe_slots = []
    expected_names = {
        "migration_wall_snapshots", "migration_head_seeds",
        "snapshots", "eod_closes", "measurement_cutovers",
    }
    if {item.get("source_field") for item in slots if isinstance(item, dict)} != expected_names:
        raise RuntimeError("CAP-015 wrong historical inventory source fields")
    for item in slots:
        n = item.get("bounded_record_count")
        if (item.get("count_is_complete") is not False
                or (n is not None and (type(n) is not int or not 0 <= n <= HISTORICAL_CAP))):
            raise RuntimeError("CAP-015 inflated historical completeness")
        safe_slots.append({
            "source_field": item["source_field"],
            "source_lane": item.get("source_lane"),
            "bounded_record_count": n,
            "inventory_complete": False,
        })
    return {
        "status": "HISTORICAL_SOURCE_INVENTORY_WALL_UNKNOWN",
        "source_lanes": ["CAP-006_HISTORICAL_SOURCE_REFERENCE", "CAP-232_REPORT_AUDIT"],
        "historical_reference_rows_bounded": source.get(
            "historical_import_candidate_rows_bounded"),
        "bounded_source_slots": safe_slots,
        "source_horizon": None,
        "requested_calendar_cutoff_applied": False,
        "calendar_cutoff_locked": False,
        "native_historical_reconstruction_verified": False,
        "historical_topology_verified": False,
        "historical_frontier_verified": False,
        "inventory_complete": False,
        "unknowns": [
            "historical_calendar_cutoff_and_model_decoder_pins",
            "source_project_historical_wall_reconstruction",
            "historical_topology_and_frontier",
            "supported_numeric_wall_axes",
        ],
    }


def execute_wall_mode_command(
    *, command: str, relation_id: str, lane: str,
    relational_store: Any, runtime: Any, meter: Any,
    read_current: Callable[..., dict[str, Any]] = execute_current_status_shorthand,
    read_historical: Callable[..., dict[str, Any]] = execute_available_historical_wall_command,
) -> dict[str, Any]:
    if (not isinstance(command, str) or len(command) > 64
            or " ".join(command.strip().casefold().split()).rstrip(".!") != COMMAND):
        raise ValueError("CAP-015 accepts exact wall command only")
    relation_id = _relation(relation_id)
    if type(lane) is not str or lane not in LANES:
        raise ValueError("CAP-015 explicit current, formal or historical lane required")
    relational_store.get_relation(relation_id)

    if lane == "historical":
        native = read_historical(
            command="Run the available historical wall",
            relation_id=relation_id,
            relational_store=relational_store,
        )
        if not isinstance(native, dict) or native.get("relation_id") != relation_id:
            raise RuntimeError("CAP-015 historical source scope mismatch")
        projection = _historical_projection(native)
    else:
        native = read_current(
            command="show me where we're at", relation_id=relation_id,
            relational_store=relational_store, runtime=runtime, meter=meter,
        )
        if not isinstance(native, dict) or native.get("relation_id") != relation_id:
            raise RuntimeError("CAP-015 current source scope mismatch")
        projection = _current_projection(native,lane)

    return {
        "ok": True, "schema": SCHEMA,
        "source_capability": SOURCE_CAPABILITY, "audit_unit": AUDIT_UNIT,
        "relation_id": relation_id, "command": COMMAND, "lane": lane,
        "status": projection["status"],
        "wall": {
            "state_class": "DERIVED_UNVERIFIED_REFERENCE_ONLY",
            "wall_values": _empty_axes(),
            "topology": None, "frontier": None,
            "confidence": None, "observed_change": None,
            "selection_or_enactment": None,
            "numeric_wall_computed": False,
            "hidden_counterpart_state_inferred": False,
        },
        "source_context": projection,
        "wall_lane_interchanged": False,
        "independent_source_project_parity_verified": False,
        "full_source_horizon_verified": False,
        "owner_acceptance_verified": False,
        "github_actions_started": False,
        "authority": {
            "read_only": True,
            "presentation_is_evidence": False,
            "source_inventory_is_verified_numeric_wall": False,
            "starts_growth_engine_or_historical_replay": False,
            "ingests_evidence_or_changes_provenance": False,
            "writes_current_historical_or_formal_wall": False,
            "changes_eod_calibration_or_consent": False,
            "promotes_historical_import_to_live": False,
            "auto_approves_hidden_state_or_relationship_actions": False,
        },
    }
