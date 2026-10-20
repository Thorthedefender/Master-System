"""CAP-008/CMD-009: read-only native historical-versus-live comparison command.

Consult existing verified Historian calendar alignment, gap, velocity, and
morphology receipts; do not create any, infer missing source, or promote them
to source evidence. CAP-233/REP-020 audits bounded available sources. Native
receipt verification establishes internal consistency, not complete source
coverage, provenance, hindsight parity, or Learning Thor behavioral parity.
"""
from __future__ import annotations

import datetime as dt
import math
from typing import Any

from services.relational.msc_historical_live_comparison_report import (
    SCHEMA as REPORT_SCHEMA,
    SOURCE_FIELDS,
    REPORT_OBLIGATIONS,
    build_historical_live_comparison_report,
)

SCHEMA = "MSC-HISTORICAL-LIVE-COMPARISON-COMMAND-1.0"
CAPABILITY = "CAP-008"
AUDIT_UNIT = "LT-AUDIT-MIG-008"
COMMAND = "compare historical vs live"
ALIASES = frozenset((COMMAND, "look at the comparison"))
LIMIT = 200


def _id(value: Any) -> str:
    if (not isinstance(value, str) or not value or len(value) > 128
            or value != value.strip()
            or any(ch.isspace() or ord(ch) < 32 for ch in value)):
        raise ValueError("explicit bounded relation_id required")
    return value


def _date(value: Any) -> dt.date:
    if not isinstance(value, str) or len(value) != 10:
        raise ValueError("date must be YYYY-MM-DD")
    try:
        parsed = dt.date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("date must be YYYY-MM-DD") from exc
    if parsed.isoformat() != value:
        raise ValueError("date must be canonical YYYY-MM-DD")
    return parsed


def _verified(check: Any, relation_id: str) -> bool:
    return (isinstance(check, dict) and check.get("ok") is True
            and check.get("relation_id") == relation_id)


def _numeric_rows(rows: Any, status: str, field: str) -> list[dict[str, Any]]:
    if not isinstance(rows, list) or len(rows) > LIMIT:
        raise RuntimeError("native component rows unavailable or over limit")
    result = []
    for row in rows:
        if not isinstance(row, dict):
            raise RuntimeError("native component row malformed")
        value = row.get(field)
        if (row.get("status") == status and type(value) in (float, int)
                and math.isfinite(value) and isinstance(row.get("coordinate_key"), str)):
            result.append({"coordinate": row["coordinate_key"], field: value})
    return result


def execute_historical_live_comparison_command(
    *, command: str, relation_id: str, relational_store: Any, historian: Any,
    historical_date: str | None = None, live_date: str | None = None,
) -> dict[str, Any]:
    if (not isinstance(command, str) or len(command) > 160
            or " ".join(command.strip().casefold().split()).rstrip(".!")
               not in ALIASES):
        raise ValueError("unsupported historical-versus-live command")
    relation_id = _id(relation_id)
    if (historical_date is None) != (live_date is None):
        raise ValueError("historical_date and live_date must be specified together")
    if historical_date is not None:
        historical, live = _date(historical_date), _date(live_date)
        if historical.year >= live.year or (historical.month, historical.day) != (live.month, live.day):
            raise ValueError("primary cross-era comparison must calendar-lock month and day")
    # No implicit phase-shift, no latest snapshot converted to a canonical era
    # by inference, no cross-relation source mixing.
    state = relational_store.state(relation_id=relation_id, limit=LIMIT)
    audit = build_historical_live_comparison_report(
        relation_id=relation_id, relational_state=state,
    )
    if (
        audit.get("schema") != REPORT_SCHEMA
        or audit.get("source_capability") != "CAP-233"
        or audit.get("report_id") != "REP-020"
        or audit.get("relation_id") != relation_id
        or audit.get("historical_source_promoted_to_live") is not False
        or audit.get("state_delta_verified") is not False
        or audit.get("authority", {}).get("read_only") is not True
        or audit.get("authority", {}).get("runs_replay_decode_or_recalibration") is not False
        or not isinstance(audit.get("slots"), list)
        or [(x.get("field_id"), x.get("source_lane")) for x in audit["slots"]]
           != list(SOURCE_FIELDS)
        or not isinstance(audit.get("report_obligations"), list)
        or [x.get("field_id") for x in audit["report_obligations"]]
           != list(REPORT_OBLIGATIONS)
        or any(x.get("verified") is not False or x.get("value") is not None
               for x in audit["report_obligations"])
    ):
        raise RuntimeError("CAP-233 source-only comparison report contract violated")

    inventory = []
    for slot in audit["slots"]:
        count = slot.get("record_count")
        if (count is not None and (type(count) is not int
                                  or count < 0 or count > LIMIT)
                or slot.get("promoted_to_evidence") is not False
                or slot.get("value") is not None):
            raise RuntimeError("CAP-233 inventory scope/authority violated")
        inventory.append({
            "source_field": slot["field_id"],
            "source_lane": slot["source_lane"],
            "status": slot["status"],
            "bounded_source_count": count,
            "inventory_complete": False,
        })
    obligations = [
        {"name": field, "status": "UNKNOWN", "native_receipt_verified": False,
         "value": None}
        for field in REPORT_OBLIGATIONS
    ]
    by_name = {x["name"]: x for x in obligations}
    status = "COMPARISON_CONTEXT_UNKNOWN"
    alignment_reference = None
    gap_reference = None
    velocity_reference = None
    morphology_reference = None
    gap_values: list[dict[str, Any]] = []
    velocity_values: list[dict[str, Any]] = []
    morphology_status = None

    alignments = historian.list_calendar_alignments(relation_id, limit=LIMIT)
    if not isinstance(alignments, list) or len(alignments) > LIMIT:
        raise RuntimeError("native comparison alignment inventory invalid")
    matches = [
        x for x in alignments if isinstance(x, dict)
        and (historical_date is None
             or (x.get("historical_calendar_date") == historical_date
                 and x.get("current_calendar_date") == live_date))
    ]
    if matches:
        # Native list returns latest first; never fall back silently from an
        # invalid newest candidate to a potentially stale older context.
        x = matches[0]
        aid = x.get("alignment_id")
        if (x.get("relation_id") != relation_id or not isinstance(aid, str) or not aid
                or x.get("status") != "ALIGNED_CALENDAR_LOCK"
                or not _verified(historian.verify_calendar_alignment(aid), relation_id)):
            status = "COMPARISON_ALIGNMENT_UNVERIFIED"
        else:
            hdate, ldate = _date(x.get("historical_calendar_date")), _date(x.get("current_calendar_date"))
            if hdate.year >= ldate.year or (hdate.month, hdate.day) != (ldate.month, ldate.day):
                status = "COMPARISON_ALIGNMENT_UNVERIFIED"
            else:
                status = "VERIFIED_NATIVE_ALIGNMENT_SOURCE_PARITY_PENDING"
                alignment_reference = {
                    "alignment_id": aid,
                    "historical_date": hdate.isoformat(),
                    "live_date": ldate.isoformat(),
                    "calendar_lock_native_verified": True,
                    "historical_snapshot_id": x.get("historical_snapshot_id"),
                    "live_snapshot_id": x.get("current_snapshot_id"),
                    "source_cutoff_verified": False,
                }
                by_name["calendar_locked_alignment"].update(
                    status="VERIFIED_NATIVE_RECEIPT", native_receipt_verified=True)

                gaps = historian.list_gap_calculations(relation_id, alignment_id=aid, limit=LIMIT)
                if not isinstance(gaps, list) or len(gaps) > LIMIT:
                    raise RuntimeError("native gap inventory invalid")
                if gaps:
                    gap = gaps[0]
                    gid = gap.get("gap_id") if isinstance(gap, dict) else None
                    if (isinstance(gid, str) and gid
                            and gap.get("relation_id") == relation_id
                            and gap.get("alignment_id") == aid
                            and _verified(historian.verify_gap_calculation(gid), relation_id)):
                        gap_values = _numeric_rows(gap.get("coordinate_results"), "NUMERIC_GAP", "gap")
                        gap_reference = {
                            "gap_id": gid,
                            "native_verified": True,
                            "numeric_coordinate_count": len(gap_values),
                            "missing_coordinate_values_are_zero": False,
                            "gap_formula": "C(d) - H(d)",
                            "native_status": gap.get("status"),
                        }
                        for name in ("state_delta", "gap_inventory"):
                            by_name[name].update(
                                status="VERIFIED_NATIVE_RECEIPT_PARTIAL",
                                native_receipt_verified=True)
                        status = "VERIFIED_NATIVE_COMPONENTS_SOURCE_PARITY_PENDING"

                        velocities = historian.list_gap_velocities(
                            relation_id, later_gap_id=gid, limit=LIMIT)
                        if not isinstance(velocities, list) or len(velocities) > LIMIT:
                            raise RuntimeError("native velocity inventory invalid")
                        if velocities:
                            vel = velocities[0]
                            vid = vel.get("velocity_id") if isinstance(vel, dict) else None
                            if (isinstance(vid, str) and vid
                                    and vel.get("relation_id") == relation_id
                                    and vel.get("later_gap_id") == gid
                                    and _verified(historian.verify_gap_velocity(vid), relation_id)):
                                velocity_values = _numeric_rows(
                                    vel.get("coordinate_results"),
                                    "NUMERIC_GAP_VELOCITY", "gap_velocity")
                                velocity_reference = {
                                    "velocity_id": vid, "native_verified": True,
                                    "prior_gap_id": vel.get("prior_gap_id"),
                                    "later_gap_id": gid,
                                    "numeric_coordinate_count": len(velocity_values),
                                    "normalized_per_day": False,
                                }
                                by_name["gap_velocity"].update(
                                    status="VERIFIED_NATIVE_RECEIPT_PARTIAL",
                                    native_receipt_verified=True)

                shapes = historian.list_morphology_comparisons(
                    relation_id, alignment_id=aid, limit=LIMIT)
                if not isinstance(shapes, list) or len(shapes) > LIMIT:
                    raise RuntimeError("native morphology inventory invalid")
                if shapes:
                    shape = shapes[0]
                    mid = shape.get("morphology_id") if isinstance(shape, dict) else None
                    if (isinstance(mid, str) and mid
                            and shape.get("relation_id") == relation_id
                            and shape.get("alignment_id") == aid
                            and _verified(historian.verify_morphology_comparison(mid), relation_id)):
                        morphology_reference = {
                            "morphology_id": mid,
                            "native_verified": True,
                            "knowledge_cutoff": shape.get("knowledge_cutoff"),
                            "structural_only_not_outcome_prediction": True,
                        }
                        morphology_status = shape.get("status")
                        by_name["morphology_comparison"].update(
                            status="VERIFIED_NATIVE_RECEIPT_PARTIAL",
                            native_receipt_verified=True)
                        status = "VERIFIED_NATIVE_COMPONENTS_SOURCE_PARITY_PENDING"

    return {
        "ok": True, "schema": SCHEMA, "source_capability": CAPABILITY,
        "audit_unit": AUDIT_UNIT, "command": COMMAND,
        "relation_id": relation_id, "status": status,
        "selection_mode": "EXACT_CALENDAR_PAIR" if historical_date is not None
                          else "LATEST_PERSISTED_NATIVE_ALIGNMENT_IF_VERIFIED",
        "requested_historical_date": historical_date,
        "requested_live_date": live_date,
        "report_id": "REP-020", "report_source_capability": "CAP-233",
        "source_slots": inventory, "source_inventory_complete": False,
        "obligations": obligations,
        "alignment": alignment_reference,
        "gap_receipt": gap_reference, "numeric_gaps": gap_values,
        "velocity_receipt": velocity_reference, "numeric_gap_velocities": velocity_values,
        "morphology_receipt": morphology_reference,
        "morphology_native_status": morphology_status,
        "global_historical_and_live_heads_verified": False,
        "source_project_parity_verified": False,
        "owner_acceptance_verified": False,
        "phase_shift_applied": False,
        "outcome_hindsight_imported": False,
        "source_evidence_promoted": False,
        "authority": {
            "output_tier": "TIER3 / MODEL-DERIVED",
            "read_only": True, "native_receipts_are_not_source_truth": True,
            "mutates_historical_or_live_wall": False,
            "mutates_formal_heads_or_source_cursors": False,
            "mutates_evidence_or_lineage": False,
            "mutates_consent_or_gates": False,
            "executes_replay_or_recalibration": False,
            "writes_new_alignment_gap_velocity_morphology_receipts": False,
            "infers_unobserved_coverage_or_private_state": False,
            "numerical_similarity_is_outcome_probability": False,
        },
    }
