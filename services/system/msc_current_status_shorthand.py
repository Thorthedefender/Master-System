"""CAP-009 / CMD-010: read-only current-status shorthand.

Compose separately sourced native runtime head, frozen formal baseline, current
day live-snapshot reference, verified Conversation Meter receipt, and pending
branch inventory. No dashboard/absence/last-known value proves a fresh live
wall, counterpart intent, evidence, confidence, consent or model parity.
"""
from __future__ import annotations

import datetime as dt
from typing import Any
from zoneinfo import ZoneInfo

SCHEMA = "MSC-CURRENT-STATUS-SHORTHAND-1.0"
CAPABILITY = "CAP-009"
AUDIT_UNIT = "LT-AUDIT-MIG-009"
COMMANDS = frozenset({
    "show me where we're at", "where are we at", "where are we at?",
    "where are we at right now", "show current status", "status",
})
LOCAL_ZONE = ZoneInfo("America/Chicago")
MAX_BRANCHES = 200


def _identifier(value: Any) -> str:
    if (not isinstance(value, str) or not value or len(value) > 128
            or value != value.strip()
            or any(ch.isspace() or ord(ch) < 32 for ch in value)):
        raise ValueError("explicit bounded relation_id required")
    return value


def _optional_id(row: dict[str, Any] | None, key: str) -> str | None:
    value = row.get(key) if isinstance(row, dict) else None
    return value if isinstance(value, str) and value else None


def execute_current_status_shorthand(
    *, command: str, relation_id: str,
    relational_store: Any, runtime: Any, meter: Any,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    if (not isinstance(command, str) or not command or len(command) > 160
            or " ".join(command.casefold().strip().split()).rstrip(".!")
               not in COMMANDS):
        raise ValueError("unsupported status shorthand")
    relation_id = _identifier(relation_id)
    clock = now if now is not None else dt.datetime.now(LOCAL_ZONE)
    if not isinstance(clock, dt.datetime) or clock.tzinfo is None or clock.utcoffset() is None:
        raise ValueError("timezone-aware status clock required")
    today = clock.astimezone(LOCAL_ZONE).date().isoformat()
    relational_store.get_relation(relation_id)

    # A single scoped native snapshot of provenance references, not any
    # raw source payload, dashboard projection or newly computed wall.
    with relational_store.connect() as con:
        head_row = con.execute("""
            SELECT relation_id,local_date,status,latest_run_id,
                   latest_event_sequence,latest_snapshot_id,
                   latest_boot_receipt_id,latest_writeback_receipt_id
            FROM relational_runtime_heads WHERE relation_id=?
        """, (relation_id,)).fetchone()
        head = dict(head_row) if head_row is not None else None
        formal_row = con.execute("""
            SELECT e.relation_id,e.close_id,e.close_date,e.snapshot_id,
                   e.source_horizon,f.status AS freeze_status,
                   f.freeze_sha256
            FROM eod_closes e
            LEFT JOIN relational_formal_eod_freezes f
              ON f.close_id=e.close_id AND f.relation_id=e.relation_id
            WHERE e.relation_id=? AND e.close_date<=? AND e.frozen=1
            ORDER BY e.close_date DESC LIMIT 1
        """, (relation_id, today)).fetchone()
        formal = dict(formal_row) if formal_row is not None else None
        snapshot_row = con.execute("""
            SELECT snapshot_id,relation_id,as_of_time,snapshot_kind,
                   measurement_architecture,model_epoch
            FROM snapshots
            WHERE relation_id=? AND snapshot_kind='live'
              AND substr(as_of_time,1,10)=?
            ORDER BY as_of_time DESC,created_at DESC LIMIT 1
        """, (relation_id,today)).fetchone()
        snapshot = dict(snapshot_row) if snapshot_row is not None else None
        event_row = con.execute("""
            SELECT event_id,ingest_sequence,event_time,available_to_engine_at
            FROM evidence_events WHERE relation_id=? AND runtime_eligible=1
            ORDER BY ingest_sequence DESC LIMIT 1
        """, (relation_id,)).fetchone()
        event = dict(event_row) if event_row is not None else None

    runtime_state = "UNKNOWN_NO_RUNTIME_HEAD"
    runtime_verified = False
    if head is not None:
        if head["local_date"] != today:
            runtime_state = "STALE_PRIOR_DAY_RUNTIME_HEAD"
        elif head["status"] != "PASS_VERIFIED_READBACK" or not head["latest_run_id"]:
            runtime_state = "CURRENT_DAY_RUNTIME_HEAD_UNVERIFIED"
        else:
            try:
                check = runtime.verify_consistency(
                    relation_id,run_id=head["latest_run_id"])
                runtime_verified = isinstance(check,dict) and check.get("ok") is True
            except (KeyError,ValueError,RuntimeError):
                runtime_verified = False
            runtime_state = (
                "CURRENT_DAY_NATIVE_RUNTIME_RECEIPTS_VERIFIED"
                if runtime_verified else "CURRENT_DAY_RUNTIME_RECEIPTS_UNVERIFIED"
            )
    runtime_head = {
        "status": runtime_state,
        "head_date": head["local_date"] if head else None,
        "run_id": _optional_id(head,"latest_run_id"),
        "boot_receipt_id": _optional_id(head,"latest_boot_receipt_id"),
        "writeback_receipt_id": _optional_id(head,"latest_writeback_receipt_id"),
        "native_receipts_verified": runtime_verified,
        "source_project_parity_verified": False,
    }

    formal_verified = bool(
        formal and formal.get("freeze_status") == "FROZEN"
        and formal.get("freeze_sha256") and formal.get("close_id")
    )
    formal_head = {
        "status": (
            "FROZEN_NATIVE_FORMAL_BASELINE_REFERENCE" if formal_verified
            else "FORMAL_BASELINE_UNVERIFIED" if formal
            else "UNKNOWN_NO_FROZEN_FORMAL_BASELINE"
        ),
        "close_id": _optional_id(formal,"close_id"),
        "close_date": formal["close_date"] if formal else None,
        "snapshot_id": _optional_id(formal,"snapshot_id"),
        "native_freeze_reference_verified": formal_verified,
        "live_state_substituted_for_formal": False,
    }

    latest_event_seq = event["ingest_sequence"] if event else None
    head_event_seq = head["latest_event_sequence"] if head else None
    live_head = {
        "status": (
            "TODAY_LIVE_SNAPSHOT_REFERENCE_WALL_UNVERIFIED"
            if snapshot else "UNKNOWN_NO_TODAY_LIVE_SNAPSHOT"
        ),
        "snapshot_id": _optional_id(snapshot,"snapshot_id"),
        "snapshot_as_of_time": snapshot["as_of_time"] if snapshot else None,
        "measurement_architecture": snapshot["measurement_architecture"] if snapshot else None,
        "runtime_head_refers_to_snapshot": bool(
            snapshot and head and head.get("latest_snapshot_id") == snapshot["snapshot_id"]
        ),
        "latest_eligible_event_id": _optional_id(event,"event_id"),
        "latest_eligible_ingest_sequence": latest_event_seq,
        "persisted_runtime_event_sequence": head_event_seq,
        "native_runtime_horizon_matches_latest_eligible_event": bool(
            runtime_verified and type(latest_event_seq) is int
            and type(head_event_seq) is int and latest_event_seq == head_event_seq
        ),
        "live_wall_values_verified": False,
        "live_wall_currentness_verified": False,
    }

    meter_receipt = meter.latest_evaluation(relation_id,local_date=today)
    meter_verified = False
    if meter_receipt is not None:
        meter_id = meter_receipt.get("evaluation_id")
        if (isinstance(meter_id,str) and meter_id
                and meter_receipt.get("relation_id") == relation_id
                and meter_receipt.get("local_date") == today):
            try:
                check = meter.verify_evaluation(meter_id)
                meter_verified = isinstance(check,dict) and check.get("ok") is True
            except (KeyError,RuntimeError,ValueError):
                meter_verified = False
    meter_status = (
        "VERIFIED_TODAY_NATIVE_RECEIPT_HORIZON_UNVERIFIED" if meter_verified
        else "UNVERIFIED_METER_RECEIPT" if meter_receipt is not None
        else "UNKNOWN_NO_TODAY_METER_RECEIPT"
    )
    meter_state = {
        "status": meter_status,
        "evaluation_id": (
            meter_receipt["evaluation_id"] if meter_verified else None),
        "today_receipt_verified": meter_verified,
        "meter_state": meter_receipt.get("meter_state") if meter_verified else None,
        "traffic_event_count": (
            meter_receipt.get("traffic_event_count") if meter_verified else None),
        "action_observation_count": (
            meter_receipt.get("action_observation_count") if meter_verified else None),
        "current_source_horizon_verified": False,
        "meter_is_relationship_or_consent_evidence": False,
    }

    branches = runtime.list_pending_branches(
        relation_id,status="OPEN",limit=MAX_BRANCHES)
    if (not isinstance(branches,list) or len(branches)>MAX_BRANCHES
            or any(not isinstance(b,dict)
                   or b.get("relation_id") != relation_id
                   or b.get("status") != "OPEN"
                   for b in branches)):
        raise RuntimeError("CAP-009 cross-relation or unbounded branch read")
    branch_state = {
        "status": ("REGISTERED_OPEN_BRANCHES_PRESENT" if branches
                   else "NO_REGISTERED_OPEN_BRANCHES_IN_NATIVE_STORE"),
        "bounded_open_branch_count": len(branches),
        "inventory_complete": False,
        "branch_contents_or_counterpart_state_disclosed": False,
        "unobserved_reply_treated_as_negative": False,
    }

    unknowns = []
    if not runtime_verified:
        unknowns.append("native_current_day_runtime_readback")
    if not formal_verified:
        unknowns.append("native_formal_freeze_reference")
    if snapshot is None:
        unknowns.append("current_day_live_snapshot")
    unknowns += [
        "source_project_live_wall_numeric_parity",
        "current_live_wall_packet_horizon_and_decoder_parity",
        "current_day_meter_source_horizon",
        "complete_open_branch_coverage",
        "counterpart_hidden_state_unobservable",
        "full_source_provenance_and_owner_acceptance",
    ]
    if not meter_verified:
        unknowns.append("today_conversation_meter_receipt")
    if event is None:
        unknowns.append("latest_eligible_evidence_event")

    # Prose only describes the verified status cards above. It cannot promote
    # missing observations to a rejection, receipt to source, or a wall to formal.
    summary = (
        "Formal baseline: " + formal_head["status"] + ". "
        "Runtime head: " + runtime_head["status"] + ". "
        "Live wall: " + live_head["status"] + ". "
        "Conversation Meter: " + meter_state["status"] + ". "
        "Pending branches: " + branch_state["status"] + ". "
        "Unknowns remain explicit; no inferred counterpart intent or consent."
    )
    return {
        "ok": True,"schema":SCHEMA,
        "source_capability":CAPABILITY,"audit_unit":AUDIT_UNIT,
        "command":"show me where we're at",
        "relation_id":relation_id,"local_date":today,
        "status":"PARTIAL_SOURCE_BOUNDED_CURRENT_STATUS",
        "scope":"EXPLICIT_SINGLE_RELATION_READ_ONLY",
        "canonical_heads": {
            "formal_eod":formal_head,
            "current_runtime":runtime_head,
            "current_live_wall":live_head,
        },
        "conversation_meter":meter_state,
        "pending_branches":branch_state,
        "unknowns":unknowns,"unknown_count":len(unknowns),
        "summary":summary,
        "source_project_parity_verified":False,
        "owner_acceptance_verified":False,
        "all_current_state_verified":False,
        "authority": {
            "output_tier":"TIER3 / MODEL-DERIVED","read_only":True,
            "runs_growth_or_historian_engines":False,
            "writes_formal_or_live_wall":False,
            "creates_or_relabels_evidence":False,
            "mutates_calibration_or_gate_or_consent":False,
            "updates_current_day_meter":False,
            "resolves_pending_branch":False,
            "infers_counterpart_private_state":False,
            "missing_communication_is_rejection":False,
        },
    }
