"""CAP-011: append-only migration-freeze Save/Update/Integrate proposals.

A confirmed request stores only bounded, explicitly named proposed changes.
It never edits deployed source, inferred evidence, calibration, model registry,
formal state or feature configurations. The authorized owner can later review
these proposals in a separate post-freeze governance transaction.
"""
from __future__ import annotations
import datetime as dt
import hashlib
import json
import sqlite3
from typing import Any

SCHEMA = "MSC-SAVE-UPDATE-INTEGRATE-COMMAND-1.0"
COMMANDS = frozenset(("save update and integrate","save, update and integrate","save/update/integrate"))
AREAS = frozenset(("model","learning","architecture","runtime","documentation"))
MAX_CHANGE_BYTES = 16384

def _identifier(value: Any, field: str) -> str:
    if (not isinstance(value,str) or not value or len(value)>128
            or value != value.strip()
            or any(ch.isspace() or ord(ch)<32 for ch in value)):
        raise ValueError("bounded "+field+" required")
    return value

def execute_save_update_integrate(
    *,command: str,relation_id: str,request_id: str,
    change_area: str,proposed_change: str,confirm_stage: bool,
    store: Any,
) -> dict[str,Any]:
    if (not isinstance(command,str) or
        " ".join(command.casefold().strip().split()).rstrip(".!")
        not in COMMANDS):
        raise ValueError("unsupported CAP-011 command")
    relation_id=_identifier(relation_id,"relation_id")
    request_id=_identifier(request_id,"request_id")
    if type(confirm_stage) is not bool or not confirm_stage:
        raise PermissionError("literal staging acknowledgement required")
    if not isinstance(change_area,str) or change_area not in AREAS:
        raise ValueError("explicit supported change_area required")
    if (not isinstance(proposed_change,str)
        or not proposed_change.strip()
        or len(proposed_change.encode("utf-8"))>MAX_CHANGE_BYTES):
        raise ValueError("nonempty bounded proposed_change required")
    store.get_relation(relation_id)
    digest=hashlib.sha256(proposed_change.encode("utf-8")).hexdigest()
    timestamp=dt.datetime.now(dt.timezone.utc).isoformat()
    with store.connect() as con:
        con.execute("""
           CREATE TABLE IF NOT EXISTS cap011_migration_freeze_proposals (
             relation_id TEXT NOT NULL,request_id TEXT NOT NULL,
             change_area TEXT NOT NULL,proposed_change TEXT NOT NULL,
             change_sha256 TEXT NOT NULL,stage_status TEXT NOT NULL,
             recorded_at TEXT NOT NULL,
             PRIMARY KEY(relation_id,request_id)
           )
        """)
        existing=con.execute("""
            SELECT change_area,change_sha256,stage_status,recorded_at
            FROM cap011_migration_freeze_proposals
            WHERE relation_id=? AND request_id=?
        """,(relation_id,request_id)).fetchone()
        if existing is None:
            try:
                con.execute("""
                    INSERT INTO cap011_migration_freeze_proposals
                      VALUES(?,?,?,?,?,?,?)
                """,(relation_id,request_id,change_area,proposed_change,
                      digest,"PENDING_POST_FREEZE_OWNER_REVIEW",timestamp))
                status="STAGED_FOR_POST_FREEZE_REVIEW"
                deduplicated=False
            except sqlite3.IntegrityError:
                raise RuntimeError("CAP-011 concurrent request collision") from None
        else:
            if existing["change_area"]!=change_area or existing["change_sha256"]!=digest:
                raise ValueError("request_id already bound to another change")
            status="ALREADY_STAGED"
            deduplicated=True
            timestamp=existing["recorded_at"]
    return {
        "ok":True,"schema":SCHEMA,"source_capability":"CAP-011",
        "audit_unit":"LT-AUDIT-MIG-011","relation_id":relation_id,
        "request_id":request_id,"change_area":change_area,
        "change_sha256":digest,"status":status,"deduplicated":deduplicated,
        "recorded_at":timestamp,
        "owner_review_status":"PENDING_POST_FREEZE_OWNER_REVIEW",
        "change_applied":False,"model_promoted":False,
        "migration_freeze_preserved":True,
        "source_project_parity_verified":False,"owner_acceptance_verified":False,
        "proposed_change_exposed_in_receipt":False,
        "authority":{"staging_only":True,"source_evidence_mutated":False,
          "live_or_formal_state_mutated":False,"calibration_mutated":False,
          "deployed_code_changed":False,"consent_or_gates_mutated":False}
    }
