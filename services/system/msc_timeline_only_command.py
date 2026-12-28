"""CAP-014 / CMD-015: guarded timeline-only chronology and annotation.

Native evidence_events owns the source chronology. This command lists a bounded,
source-clock-aware projection and can append an owner *annotation* to an existing
event. It cannot create evidence, repair source clocks, advance timeline cursors,
run a model, or mutate a current/live/frozen wall.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import uuid
from typing import Any

SCHEMA = "MSC-TIMELINE-ONLY-COMMAND-1.0"
CAPABILITY = "CAP-014"
AUDIT_UNIT = "LT-AUDIT-MIG-014"
COMMANDS = frozenset({"timeline-only", "timeline only"})
MAX_LIMIT = 100
MAX_ANNOTATION_BYTES = 4096


def _id(value: Any, field: str) -> str:
    if (not isinstance(value, str) or not value or len(value) > 128
            or value.strip() != value
            or any(ch.isspace() or ord(ch) < 32 for ch in value)):
        raise ValueError("CAP-014 requires bounded " + field)
    return value


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def _clock(value: Any) -> dt.datetime | None:
    if not isinstance(value, str) or not value or len(value) > 120:
        return None
    try:
        timestamp = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return timestamp if timestamp.tzinfo and timestamp.utcoffset() is not None else None


def _source_anchor(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "event_id": row["event_id"], "relation_id": row["relation_id"],
        "ingest_sequence": row["ingest_sequence"],
        "event_time": row["event_time"],
        "available_to_engine_at": row["available_to_engine_at"],
        "ingested_at": row["ingested_at"],
        "source_ref_sha256": hashlib.sha256(row["source_ref"].encode("utf-8")).hexdigest(),
        "source_revision_id": row["source_revision_id"],
        "evidence_unit_id": row["evidence_unit_id"],
        "event_origin": row["event_origin"],
        "source_tier": row["source_tier"],
        "runtime_eligible": bool(row["runtime_eligible"]),
    }


def _verified_annotation(row: Any) -> dict[str, Any]:
    saved = dict(row)
    try:
        intent = json.loads(saved["intent_json"])
        anchor = json.loads(saved["source_anchor_json"])
    except (TypeError, ValueError) as exc:
        raise RuntimeError("CAP-014 annotation record JSON malformed") from exc
    if (not isinstance(intent, dict) or not isinstance(anchor, dict)
            or saved["intent_sha256"] != _digest(intent)
            or saved["source_anchor_sha256"] != _digest(anchor)
            or saved["annotation_sha256"] != hashlib.sha256(
                saved["annotation"].encode("utf-8")).hexdigest()
            or saved["status"] != "OWNER_ANNOTATION_NOT_EVIDENCE"
            or intent.get("event_id") != saved["event_id"]
            or intent.get("annotation_sha256") != saved["annotation_sha256"]
            or anchor.get("event_id") != saved["event_id"]
            or anchor.get("relation_id") != saved["relation_id"]):
        raise RuntimeError("CAP-014 annotation readback integrity failed")
    return saved


def _annotation_receipt(row: Any, *, deduplicated: bool) -> dict[str, Any]:
    saved = _verified_annotation(row)
    return {
        "ok": True, "schema": SCHEMA, "source_capability": CAPABILITY,
        "audit_unit": AUDIT_UNIT, "mode": "annotate",
        "status": saved["status"],
        "relation_id": saved["relation_id"],
        "event_id": saved["event_id"],
        "request_id": saved["request_id"],
        "annotation_id": saved["annotation_id"],
        "annotation_sha256": saved["annotation_sha256"],
        "source_anchor_sha256": saved["source_anchor_sha256"],
        "recorded_at": saved["recorded_at"],
        "deduplicated": deduplicated,
        "annotation_source_claim_verified": False,
        "annotation_is_new_evidence": False,
        "timestamp_or_actor_attribution_modified": False,
        "live_or_formal_wall_mutated": False,
        "evidence_event_mutated": False,
        "timeline_cursor_advanced": False,
        "calibration_or_consent_mutated": False,
        "github_actions_started": False,
        "source_project_parity_verified": False,
        "owner_acceptance_verified": False,
        "raw_annotation_returned": False,
    }


def _inspect(*, relation_id: str, store: Any,
             limit: int, knowledge_cutoff: str | None) -> dict[str, Any]:
    if type(limit) is not int or not 1 <= limit <= MAX_LIMIT:
        raise ValueError("CAP-014 requires integer limit from 1 to 100")
    cutoff = None
    if knowledge_cutoff is not None:
        cutoff = _clock(knowledge_cutoff)
        if cutoff is None:
            raise ValueError("CAP-014 requires timezone-aware knowledge_cutoff")
    with store.connect() as con:
        conditions = [
            "relation_id=?",
            "julianday(event_time) IS NOT NULL",
            "julianday(available_to_engine_at) IS NOT NULL",
            "julianday(ingested_at) IS NOT NULL",
        ]
        args: list[Any] = [relation_id]
        if cutoff is not None:
            # Both availability and actual ingestion must have occurred by the
            # cutoff; never retroactively count newly imported history as known.
            conditions += ["julianday(available_to_engine_at) <= julianday(?)",
                           "julianday(ingested_at) <= julianday(?)"]
            args += [cutoff.isoformat(), cutoff.isoformat()]
        rows = con.execute(
            "SELECT event_id,relation_id,ingest_sequence,event_time,"
            "available_to_engine_at,ingested_at,source_ref,event_origin,"
            "source_tier,modality,runtime_eligible,channel "
            "FROM evidence_events WHERE " + " AND ".join(conditions) +
            " ORDER BY julianday(event_time),ingest_sequence LIMIT ?",
            [*args, limit + 1],
        ).fetchall()
        trimmed = rows[:limit]
        # Schema existence inspection is strictly read-only. A fresh inspect
        # must not create a mutation table just to answer a timeline query.
        has_annotations = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='cap014_timeline_annotations'"
        ).fetchone() is not None
        annotation_counts: dict[str, int] = {}
        if trimmed and has_annotations:
            ids = [row["event_id"] for row in trimmed]
            placeholders = ",".join("?" for _ in ids)
            count_rows = con.execute(
                "SELECT event_id,COUNT(*) AS n FROM cap014_timeline_annotations"
                " WHERE relation_id=? AND event_id IN (" + placeholders + ")"
                " GROUP BY event_id", [relation_id, *ids],
            ).fetchall()
            annotation_counts = {row["event_id"]: row["n"] for row in count_rows}
    out = []
    all_clocks_valid = True
    for original in trimmed:
        item = dict(original)
        valid = all(_clock(item[name]) is not None for name in
                    ("event_time","available_to_engine_at","ingested_at"))
        all_clocks_valid = all_clocks_valid and valid
        out.append({
            "event_id": item["event_id"],
            "ingest_sequence": item["ingest_sequence"],
            "event_time": item["event_time"],
            "available_to_engine_at": item["available_to_engine_at"],
            "ingested_at": item["ingested_at"],
            "source_ref_sha256": hashlib.sha256(
                item["source_ref"].encode("utf-8")).hexdigest(),
            "event_origin": item["event_origin"],
            "source_tier": item["source_tier"],
            "modality": item["modality"],
            "runtime_eligible": bool(item["runtime_eligible"]),
            "channel": item["channel"],
            "clock_valid": valid,
            "owner_annotation_count_not_evidence": annotation_counts.get(item["event_id"], 0),
        })
    return {
        "ok": True, "schema": SCHEMA, "source_capability": CAPABILITY,
        "audit_unit": AUDIT_UNIT, "mode": "inspect",
        "status": "BOUNDED_CHRONOLOGY_VIEW",
        "relation_id": relation_id, "knowledge_cutoff": knowledge_cutoff,
        "chronology_axis": "EventTime",
        "knowledge_axis": "AvailableToEngineAt_AND_IngestedAt",
        "event_count": len(out), "limit": limit,
        "truncated": len(rows) > limit,
        "full_source_horizon_verified": False,
        "all_returned_source_clocks_valid": all_clocks_valid,
        "invalid_or_unavailable_source_rows_outside_view_unmeasured": True,
        "events": out,
        "owner_annotations_are_evidence": False,
        "live_or_formal_wall_mutated": False,
        "evidence_event_mutated": False,
        "timeline_cursor_advanced": False,
        "github_actions_started": False,
        "source_project_parity_verified": False,
        "owner_acceptance_verified": False,
        "private_event_summary_returned": False,
    }


def _annotate(*, relation_id: str, request_id: str, event_id: str,
              annotation: str, confirm_annotation: bool, store: Any) -> dict[str, Any]:
    request_id = _id(request_id, "request_id")
    event_id = _id(event_id, "event_id")
    if type(confirm_annotation) is not bool or not confirm_annotation:
        raise PermissionError("CAP-014 explicit append-only annotation confirmation required")
    if (not isinstance(annotation, str) or not annotation.strip()
            or len(annotation.encode("utf-8")) > MAX_ANNOTATION_BYTES):
        raise ValueError("CAP-014 bounded nonblank annotation required")
    with store.connect() as con:
        event = con.execute(
            "SELECT event_id,relation_id,ingest_sequence,event_time,"
            "available_to_engine_at,ingested_at,source_ref,source_revision_id,"
            "evidence_unit_id,event_origin,source_tier,runtime_eligible "
            "FROM evidence_events WHERE event_id=? AND relation_id=?",
            (event_id,relation_id),
        ).fetchone()
    if event is None:
        raise ValueError("CAP-014 event unavailable within relation")
    event = dict(event)
    if not all(_clock(event[k]) is not None for k in
               ("event_time","available_to_engine_at","ingested_at")):
        raise ValueError("CAP-014 event clocks need independent source repair")
    anchor = _source_anchor(event)
    note_hash = hashlib.sha256(annotation.encode("utf-8")).hexdigest()
    intent = {"event_id": event_id, "annotation_sha256": note_hash}
    intent_hash = _digest(intent)
    with store.connect() as con:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS cap014_timeline_annotations (
                annotation_id TEXT PRIMARY KEY,
                relation_id TEXT NOT NULL,
                request_id TEXT NOT NULL,
                event_id TEXT NOT NULL,
                annotation TEXT NOT NULL,
                annotation_sha256 TEXT NOT NULL,
                intent_json TEXT NOT NULL,
                intent_sha256 TEXT NOT NULL,
                source_anchor_json TEXT NOT NULL,
                source_anchor_sha256 TEXT NOT NULL,
                status TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                UNIQUE(relation_id,request_id),
                FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                FOREIGN KEY(event_id) REFERENCES evidence_events(event_id)
            );
            CREATE TRIGGER IF NOT EXISTS cap014_annotation_immutable_update
            BEFORE UPDATE ON cap014_timeline_annotations
            BEGIN SELECT RAISE(ABORT,'CAP-014 append-only annotation'); END;
            CREATE TRIGGER IF NOT EXISTS cap014_annotation_immutable_delete
            BEFORE DELETE ON cap014_timeline_annotations
            BEGIN SELECT RAISE(ABORT,'CAP-014 append-only annotation'); END;
        """)
        old = con.execute(
            "SELECT * FROM cap014_timeline_annotations WHERE relation_id=? AND request_id=?",
            (relation_id,request_id),
        ).fetchone()
        if old is not None:
            saved = _verified_annotation(old)
            if (saved["intent_sha256"] != intent_hash
                    or saved["source_anchor_sha256"] != _digest(anchor)):
                raise ValueError("CAP-014 request_id already binds a different event/annotation")
            return _annotation_receipt(saved,deduplicated=True)
        new_id = "cap014-timeline-" + uuid.uuid4().hex
        con.execute("""
            INSERT OR IGNORE INTO cap014_timeline_annotations (
                annotation_id,relation_id,request_id,event_id,annotation,
                annotation_sha256,intent_json,intent_sha256,
                source_anchor_json,source_anchor_sha256,status,recorded_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
        """,(
            new_id,relation_id,request_id,event_id,annotation,note_hash,
            json.dumps(intent,sort_keys=True),intent_hash,
            json.dumps(anchor,sort_keys=True,ensure_ascii=False),_digest(anchor),
            "OWNER_ANNOTATION_NOT_EVIDENCE",dt.datetime.now(dt.timezone.utc).isoformat(),
        ))
        inserted = con.execute("SELECT changes()").fetchone()[0] == 1
        stored = con.execute(
            "SELECT * FROM cap014_timeline_annotations WHERE relation_id=? AND request_id=?",
            (relation_id,request_id),
        ).fetchone()
    saved = _verified_annotation(stored)
    if (saved["intent_sha256"] != intent_hash
            or saved["source_anchor_sha256"] != _digest(anchor)):
        raise ValueError("CAP-014 conflicting concurrent request")
    return _annotation_receipt(saved,deduplicated=not inserted)


def execute_timeline_only_command(
    *, command: str, relation_id: str, mode: str, store: Any,
    limit: int | None = None, knowledge_cutoff: str | None = None,
    event_id: str | None = None, request_id: str | None = None,
    annotation: str | None = None, confirm_annotation: bool | None = None,
) -> dict[str, Any]:
    if (not isinstance(command, str) or len(command) > 80
            or " ".join(command.strip().casefold().split()).rstrip(".!") not in COMMANDS):
        raise ValueError("unsupported CAP-014 timeline-only command")
    relation_id = _id(relation_id, "relation_id")
    store.get_relation(relation_id)
    if mode == "inspect":
        if any(x is not None for x in (event_id,request_id,annotation,confirm_annotation)):
            raise ValueError("CAP-014 inspect must not include mutation arguments")
        return _inspect(relation_id=relation_id,store=store,
                        limit=50 if limit is None else limit,
                        knowledge_cutoff=knowledge_cutoff)
    if mode == "annotate":
        if limit is not None or knowledge_cutoff is not None:
            raise ValueError("CAP-014 annotate must not include inspection fields")
        return _annotate(relation_id=relation_id,request_id=request_id,
                         event_id=event_id,annotation=annotation,
                         confirm_annotation=confirm_annotation,store=store)
    raise ValueError("CAP-014 mode must be inspect or annotate")
