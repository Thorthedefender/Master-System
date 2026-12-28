"""CAP-018: strict contextual continuation tied to one native event and scope.

Owner-declared chat scope is NOT an authenticated ChatGPT thread identity. A
confirmed pin is an append-only operator note, not evidence, a verified prior
assistant action, a Growth Engine head, or permission to execute the next task.
Resolution always requires explicit context_id, relation and scope role and
rechecks native source identity; ambiguous 'continue' never selects latest.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import uuid
from typing import Any

SCHEMA = "MSC-CONTEXTUAL-CONTINUATION-1.0"
CAPABILITY = "CAP-018"
AUDIT_UNIT = "LT-AUDIT-MIG-018"
PIN_COMMAND = "pin continuation context"
CONTINUE_COMMANDS = frozenset(("continue","go on","pick up where we left off"))
MAX_NOTE_BYTES = 4096


def _id(value: Any, field: str) -> str:
    if (not isinstance(value,str) or not value or len(value)>128
            or value.strip()!=value
            or any(ch.isspace() or ord(ch)<32 for ch in value)):
        raise ValueError("CAP-018 requires bounded explicit "+field)
    return value


def _note(value: Any, field: str) -> str:
    if (not isinstance(value,str) or not value.strip()
            or len(value.encode("utf-8"))>MAX_NOTE_BYTES):
        raise ValueError("CAP-018 requires bounded nonblank "+field)
    return value


def _hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(
        value,sort_keys=True,ensure_ascii=False,separators=(",",":")
    ).encode("utf-8")).hexdigest()


def _time(value: Any) -> dt.datetime | None:
    if not isinstance(value,str) or not value or len(value)>120:
        return None
    try:
        parsed=dt.datetime.fromisoformat(value.replace("Z","+00:00"))
    except (TypeError,ValueError):
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(dt.timezone.utc)


def _source(store: Any, relation_id: str, event_id: str) -> tuple[dict[str,Any],bool]:
    with store.connect() as con:
        row=con.execute(
            "SELECT event_id,relation_id,ingest_sequence,source_kind,source_ref,"
            "source_revision_id,evidence_unit_id,event_origin,source_tier,"
            "runtime_eligible,event_time,available_to_engine_at,ingested_at "
            "FROM evidence_events WHERE relation_id=? AND event_id=?",
            (relation_id,event_id),
        ).fetchone()
        if row is None:
            raise ValueError("CAP-018 native anchor unavailable within explicit relation")
        newer=con.execute(
            "SELECT 1 FROM evidence_events WHERE relation_id=?"
            " AND supersedes_event_id=? LIMIT 1",(relation_id,event_id)
        ).fetchone() is not None
    item=dict(row)
    clock=[_time(item[x]) for x in
           ("event_time","available_to_engine_at","ingested_at")]
    if any(x is None for x in clock):
        raise ValueError("CAP-018 anchor source clocks unresolved")
    source_identity={key:item[key] for key in
                     ("source_kind","source_ref","source_revision_id","evidence_unit_id")}
    anchor={
        "event_id":item["event_id"],"relation_id":item["relation_id"],
        "ingest_sequence":item["ingest_sequence"],
        "source_identity_sha256":_hash(source_identity),
        "event_origin":item["event_origin"],
        "source_tier":item["source_tier"],
        "runtime_eligible":bool(item["runtime_eligible"]),
        "event_time":item["event_time"],
        "available_to_engine_at":item["available_to_engine_at"],
        "ingested_at":item["ingested_at"],
    }
    return anchor,newer


def _verified(row: Any) -> tuple[dict[str,Any],dict[str,Any]]:
    record=dict(row)
    try:
        core=json.loads(record["payload_json"])
        anchor=json.loads(record["anchor_json"])
    except (ValueError,TypeError) as exc:
        raise RuntimeError("CAP-018 context JSON integrity failure") from exc
    if (not isinstance(core,dict) or not isinstance(anchor,dict)
            or _hash(core)!=record["payload_sha256"]
            or _hash(anchor)!=record["anchor_sha256"]
            or record["status"]!="OWNER_DECLARED_CONTEXT_UNVERIFIED"
            or any(core.get(k)!=record[k] for k in
                   ("relation_id","scope_id","scope_role","request_id","source_event_id"))
            or anchor.get("event_id")!=record["source_event_id"]
            or anchor.get("relation_id")!=record["relation_id"]
            or not isinstance(core.get("prior_task"),str)
            or not isinstance(core.get("next_step"),str)):
        raise RuntimeError("CAP-018 context readback integrity failure")
    return core,anchor


def _base(relation_id: str,scope_id: str,scope_role: str,context_id: str) -> dict[str,Any]:
    return {
        "ok":True,"schema":SCHEMA,"source_capability":CAPABILITY,
        "audit_unit":AUDIT_UNIT,"relation_id":relation_id,
        "scope_id":scope_id,"scope_role":scope_role,"context_id":context_id,
        "chat_scope_authenticated_by_platform":False,
        "private_project_chat_enumerated":False,
        "stored_note_is_independent_evidence":False,
        "stored_note_is_verified_system_instruction":False,
        "continuation_auto_executed":False,
        "external_connector_or_github_action_invoked":False,
        "live_formal_wall_or_eod_modified":False,
        "evidence_calibration_gate_or_consent_modified":False,
        "source_project_parity_verified":False,
        "owner_acceptance_verified":False,
    }


def execute_contextual_continuation_command(
    *, command: str, mode: str, relation_id: str, scope_id: str,
    scope_role: str, store: Any,
    request_id: str | None = None, source_event_id: str | None = None,
    prior_task: str | None = None, next_step: str | None = None,
    confirm_pin: bool | None = None, context_id: str | None = None,
) -> dict[str,Any]:
    if not isinstance(command,str) or len(command)>120:
        raise ValueError("CAP-018 invalid command")
    phrase=" ".join(command.strip().casefold().split()).rstrip(".!")
    relation_id=_id(relation_id,"relation_id")
    scope_id=_id(scope_id,"scope_id")
    scope_role=_id(scope_role,"scope_role")
    store.get_relation(relation_id)
    if mode=="pin":
        if phrase!=PIN_COMMAND or context_id is not None:
            raise ValueError("CAP-018 exact pin command and envelope required")
        if type(confirm_pin) is not bool or not confirm_pin:
            raise PermissionError("CAP-018 explicit pin confirmation required")
        request_id=_id(request_id,"request_id")
        source_event_id=_id(source_event_id,"source_event_id")
        prior_task=_note(prior_task,"prior_task")
        next_step=_note(next_step,"next_step")
        anchor,superseded=_source(store,relation_id,source_event_id)
        if superseded:
            raise ValueError("CAP-018 source event already superseded")
        if (_time(anchor["available_to_engine_at"])>dt.datetime.now(dt.timezone.utc)
                or _time(anchor["ingested_at"])>dt.datetime.now(dt.timezone.utc)):
            raise ValueError("CAP-018 native anchor not yet available/ingested")
        core={
            "relation_id":relation_id,"scope_id":scope_id,"scope_role":scope_role,
            "request_id":request_id,"source_event_id":source_event_id,
            "prior_task":prior_task,"next_step":next_step,
        }
        digest=_hash(core)
        with store.connect() as con:
            con.executescript("""
                CREATE TABLE IF NOT EXISTS cap018_continuation_context (
                    context_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    scope_id TEXT NOT NULL,
                    scope_role TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    source_event_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    anchor_json TEXT NOT NULL,
                    anchor_sha256 TEXT NOT NULL,
                    status TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    UNIQUE(relation_id,scope_id,request_id),
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(source_event_id) REFERENCES evidence_events(event_id)
                );
                CREATE TRIGGER IF NOT EXISTS cap018_context_no_update
                  BEFORE UPDATE ON cap018_continuation_context
                  BEGIN SELECT RAISE(ABORT,'CAP-018 context append-only'); END;
                CREATE TRIGGER IF NOT EXISTS cap018_context_no_delete
                  BEFORE DELETE ON cap018_continuation_context
                  BEGIN SELECT RAISE(ABORT,'CAP-018 context append-only'); END;
            """)
            existing=con.execute(
                "SELECT * FROM cap018_continuation_context"
                " WHERE relation_id=? AND scope_id=? AND request_id=?",
                (relation_id,scope_id,request_id),
            ).fetchone()
            if existing is not None:
                old,_=_verified(existing)
                if _hash(old)!=digest or existing["anchor_sha256"]!=_hash(anchor):
                    raise ValueError("CAP-018 request already bound to different context")
                saved=existing
                deduplicated=True
            else:
                new_id="cap018-context-"+uuid.uuid4().hex
                con.execute("""
                    INSERT OR IGNORE INTO cap018_continuation_context(
                      context_id,relation_id,scope_id,scope_role,request_id,
                      source_event_id,payload_json,payload_sha256,
                      anchor_json,anchor_sha256,status,recorded_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                """,(
                    new_id,relation_id,scope_id,scope_role,request_id,
                    source_event_id,json.dumps(core,ensure_ascii=False,sort_keys=True),
                    digest,json.dumps(anchor,ensure_ascii=False,sort_keys=True),
                    _hash(anchor),"OWNER_DECLARED_CONTEXT_UNVERIFIED",
                    dt.datetime.now(dt.timezone.utc).isoformat(),
                ))
                inserted=con.execute("SELECT changes()").fetchone()[0]==1
                saved=con.execute(
                    "SELECT * FROM cap018_continuation_context"
                    " WHERE relation_id=? AND scope_id=? AND request_id=?",
                    (relation_id,scope_id,request_id),
                ).fetchone()
                deduplicated=not inserted
        persisted,pinned_anchor=_verified(saved)
        if _hash(persisted)!=digest or _hash(pinned_anchor)!=_hash(anchor):
            raise RuntimeError("CAP-018 conflicting concurrent context pin")
        return {
            **_base(relation_id,scope_id,scope_role,saved["context_id"]),
            "mode":"pin","status":"OWNER_CONTEXT_CHECKPOINT_STAGED",
            "request_id":request_id,"source_event_id":source_event_id,
            "source_anchor_sha256":_hash(anchor),
            "payload_sha256":digest,"recorded_at":saved["recorded_at"],
            "deduplicated":deduplicated,"prior_task_or_next_step_returned":False,
            "next_step_ready_for_autoexecution":False,
        }
    if mode=="resolve":
        if phrase not in CONTINUE_COMMANDS:
            raise ValueError("CAP-018 unsupported continuation command")
        if any(v is not None for v in
               (request_id,source_event_id,prior_task,next_step,confirm_pin)):
            raise ValueError("CAP-018 resolve cannot contain pin fields")
        context_id=_id(context_id,"context_id")
        with store.connect() as con:
            has_table=con.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table'"
                " AND name='cap018_continuation_context'"
            ).fetchone() is not None
            saved=con.execute(
                "SELECT * FROM cap018_continuation_context"
                " WHERE relation_id=? AND scope_id=? AND scope_role=? AND context_id=?",
                (relation_id,scope_id,scope_role,context_id),
            ).fetchone() if has_table else None
        if saved is None:
            return {
                **_base(relation_id,scope_id,scope_role,context_id),
                "mode":"resolve","status":"CONTEXT_REQUIRED_OR_SCOPE_MISMATCH",
                "prior_task":None,"suggested_next_step":None,
                "no_context_inferred_from_other_chats":True,
            }
        core,pinned_anchor=_verified(saved)
        current_anchor,superseded=_source(store,relation_id,core["source_event_id"])
        if superseded or _hash(current_anchor)!=_hash(pinned_anchor):
            return {
                **_base(relation_id,scope_id,scope_role,context_id),
                "mode":"resolve","status":"CONTEXT_STALE_OR_SOURCE_SUPERSEDED",
                "prior_task":None,"suggested_next_step":None,
                "original_context_modified":False,
                "owner_repin_required":True,
            }
        return {
            **_base(relation_id,scope_id,scope_role,context_id),
            "mode":"resolve","status":"BOUNDED_OWNER_DECLARED_CONTINUATION_REVIEW",
            "prior_task":core["prior_task"],
            "suggested_next_step":core["next_step"],
            "suggested_next_step_authority":"UNVERIFIED_OWNER_STAGED_CONTEXT_NOTE",
            "source_event_id":core["source_event_id"],
            "source_anchor_sha256":_hash(pinned_anchor),
            "context_integrity_hash_verified":True,
            "native_source_metadata_rechecked":True,
            "source_content_semantics_verified":False,
            "continuation_requires_separate_explicit_action":True,
            "trusted_thread_identity_or_full_chat_history_verified":False,
        }
    raise ValueError("CAP-018 mode must be pin or resolve")
