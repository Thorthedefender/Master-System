#!/usr/bin/env python3
"""Persistent Attention + Metacognition Fabric for MSC.

This store represents the system's current cognitive focus without confusing
working context with durable truth.  Each cognitive cycle refreshes one active
context containing the goal, selected evidence, constraints, uncertainty and
metacognitive alerts.  The context is inspectable, bounded and Master-owned.

It does not execute external actions, mutate the connector, or write to the
World Model.  Durable learning remains the responsibility of Memory Fabric and
explicit feedback paths.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path

from services.storage.msc_sqlite import durable_connect
from typing import Any, Iterable


SCHEMA = "MSC-ATTENTION-METACOGNITION-1.0"
RUN_TTL_SECONDS=900
RUN_PREFIX='run:'
from services.system.msc_master_runtime_context import RuntimeContext,current_context
from services.system.msc_clock_integrity import utc_timestamp
from services.fabric.msc_context_compression import preview_reference


def _run_slot():
    try:
        return RUN_PREFIX+current_context().validate('cycle').run_id
    except ValueError:
        raise PermissionError("working_context_scope_denied") from None


def _unexpired(row,now):
    try:
        created=utc_timestamp(row['created_at'])
        observed=utc_timestamp(now)
        return timedelta(0)<=observed-created<timedelta(seconds=RUN_TTL_SECONDS)
    except (ValueError,TypeError,OverflowError):
        return False


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def _safe(value: Any, depth: int = 0) -> Any:
    if depth > 4:
        return str(value)[:500]
    if value is None or isinstance(value, (bool, int, float, str)):
        return value if not isinstance(value, str) else value[:5000]
    if isinstance(value, list):
        return [_safe(x, depth + 1) for x in value[:100]]
    if isinstance(value, dict):
        return {str(k)[:120]: _safe(v, depth + 1) for k, v in list(value.items())[:200]}
    return str(value)[:1000]


class AttentionFabricStore:
    """Master-local active context and metacognitive monitor."""

    def __init__(self, db_path: str | Path, fabric: Any | None = None):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.fabric = fabric
        self._lock = threading.RLock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return durable_connect(self.db_path, timeout=10.0)

    def _init_db(self) -> None:
        with self._lock, self._connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS attention_sessions (
                    session_id TEXT PRIMARY KEY,
                    slot TEXT NOT NULL UNIQUE,
                    goal TEXT NOT NULL,
                    cycle_id TEXT,
                    status TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    load_score REAL NOT NULL,
                    observations_json TEXT NOT NULL,
                    constraints_json TEXT NOT NULL,
                    unresolved_json TEXT NOT NULL,
                    outcome_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS attention_items (
                    item_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    item_type TEXT NOT NULL,
                    ref_id TEXT,
                    label TEXT NOT NULL,
                    detail TEXT NOT NULL,
                    weight REAL NOT NULL,
                    status TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(session_id) REFERENCES attention_sessions(session_id)
                );
                CREATE INDEX IF NOT EXISTS idx_attention_items_session ON attention_items(session_id,weight DESC,updated_at DESC);
                CREATE TABLE IF NOT EXISTS meta_observations (
                    meta_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    code TEXT NOT NULL,
                    message TEXT NOT NULL,
                    evidence_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(session_id) REFERENCES attention_sessions(session_id)
                );
                CREATE INDEX IF NOT EXISTS idx_meta_session ON meta_observations(session_id,status,severity,updated_at DESC);
                CREATE TABLE IF NOT EXISTS attention_events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    session_id TEXT,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_attention_events_created ON attention_events(created_at DESC);
                """
            )

    def _pulse(self, source: str, target: str, strength: float, kind: str, payload: dict[str, Any]) -> None:
        if self.fabric is None:
            return
        try:
            self.fabric.pulse(source, target, strength=_clamp(strength), kind=kind, payload=payload)
        except (TypeError, ValueError):
            return

    def _event(self, con: sqlite3.Connection, event_type: str, session_id: str | None, payload: dict[str, Any]) -> None:
        con.execute(
            "INSERT INTO attention_events VALUES(?,?,?,?,?)",
            (str(uuid.uuid4()), event_type, session_id, json.dumps(_safe(payload), sort_keys=True), _now()),
        )

    @staticmethod
    def _session(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "session_id": row["session_id"],
            "slot": row["slot"],
            "goal": row["goal"],
            "cycle_id": row["cycle_id"],
            "status": row["status"],
            "confidence": float(row["confidence"]),
            "load_score": float(row["load_score"]),
            "observations": json.loads(row["observations_json"] or "{}"),
            "constraints": json.loads(row["constraints_json"] or "[]"),
            "unresolved": json.loads(row["unresolved_json"] or "[]"),
            "outcome": json.loads(row["outcome_json"] or "null") if row["outcome_json"] else None,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    @staticmethod
    def _item(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "item_id": row["item_id"],
            "session_id": row["session_id"],
            "item_type": row["item_type"],
            "ref_id": row["ref_id"],
            "label": row["label"],
            "detail": row["detail"],
            "weight": float(row["weight"]),
            "status": row["status"],
            "payload": json.loads(row["payload_json"] or "{}"),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    @staticmethod
    def _meta(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "meta_id": row["meta_id"],
            "session_id": row["session_id"],
            "severity": row["severity"],
            "code": row["code"],
            "message": row["message"],
            "evidence": json.loads(row["evidence_json"] or "{}"),
            "status": row["status"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def _upsert_item(
        self,
        con: sqlite3.Connection,
        *,
        session_id: str,
        item_type: str,
        ref_id: str | None,
        label: str,
        detail: str,
        weight: float,
        payload: dict[str, Any] | None = None,
    ) -> None:
        now = _now()
        existing = con.execute(
            "SELECT item_id FROM attention_items WHERE session_id=? AND item_type=? AND COALESCE(ref_id,'')=COALESCE(?, '') AND label=?",
            (session_id, item_type, ref_id, label),
        ).fetchone()
        if existing:
            con.execute(
                "UPDATE attention_items SET detail=?,weight=?,status='active',payload_json=?,updated_at=? WHERE item_id=?",
                (detail[:4000], _clamp(weight), json.dumps(_safe(payload or {}), sort_keys=True), now, existing["item_id"]),
            )
        else:
            con.execute(
                "INSERT INTO attention_items VALUES(?,?,?,?,?,?,?,'active',?,?,?)",
                (
                    str(uuid.uuid4()), session_id, item_type[:60], str(ref_id)[:240] if ref_id else None,
                    label[:300], detail[:4000], _clamp(weight), json.dumps(_safe(payload or {}), sort_keys=True), now, now,
                ),
            )

    def _add_meta(
        self,
        con: sqlite3.Connection,
        *,
        session_id: str,
        severity: str,
        code: str,
        message: str,
        evidence: dict[str, Any] | None = None,
    ) -> None:
        now = _now()
        existing = con.execute(
            "SELECT meta_id FROM meta_observations WHERE session_id=? AND code=? AND status='open'",
            (session_id, code),
        ).fetchone()
        if existing:
            con.execute(
                "UPDATE meta_observations SET severity=?,message=?,evidence_json=?,updated_at=? WHERE meta_id=?",
                (severity, message[:2000], json.dumps(_safe(evidence or {}), sort_keys=True), now, existing["meta_id"]),
            )
        else:
            con.execute(
                "INSERT INTO meta_observations VALUES(?,?,?,?,?,?,'open',?,?)",
                (str(uuid.uuid4()), session_id, severity, code[:100], message[:2000], json.dumps(_safe(evidence or {}), sort_keys=True), now, now),
            )

    def focus_cycle(
        self,
        *,
        cycle_id: str,
        goal: str,
        observations: dict[str, Any],
        constraints: list[str],
        confidence: float,
        memory_items: Iterable[dict[str, Any]] = (),
        world_entities: Iterable[dict[str, Any]] = (),
        risks: Iterable[str] = (),
        world_summary: dict[str, Any] | None = None,
        slot: str = "primary",
    ) -> dict[str, Any]:
        if slot.startswith(RUN_PREFIX) and slot!=_run_slot():
            raise PermissionError("working_context_scope_denied")
        if slot.startswith(RUN_PREFIX):
            if type(cycle_id) is not str or not cycle_id.strip() or len(cycle_id)>128:
                raise ValueError("invalid_working_cycle_reference")
            from services.fabric.msc_reasoning_request import validate_inputs
            inputs,_=validate_inputs(goal,observations,constraints)
            goal,observations,constraints=inputs["goal"],inputs["observations"],inputs["constraints"]
        goal = str(goal or "").strip()[:4000]
        if not goal:
            raise ValueError("goal is required")
        confidence = _clamp(confidence)
        memory_items = list(memory_items or [])[:20]
        world_entities = list(world_entities or [])[:20]
        risks = [str(x).strip()[:1000] for x in risks if str(x).strip()][:32]
        world_summary = _safe(world_summary or {})
        unresolved: list[str] = []
        if confidence < 0.45:
            unresolved.append("Confidence is below the preferred reasoning threshold; gather additional evidence.")
        if not memory_items:
            unresolved.append("No differentiated durable memory matched the active goal.")
        if not world_entities:
            unresolved.append("No relevant World Model entity was identified for the active goal.")
        if int(world_summary.get("open_predictions") or 0):
            unresolved.append(f"{int(world_summary.get('open_predictions') or 0)} World Model prediction(s) still await observed outcomes.")
        if float(world_summary.get("average_prediction_error") or 0.0) >= 0.45:
            unresolved.append("World Model prediction calibration is weak enough to warrant extra verification.")
        unresolved.extend(risks[:8])
        unresolved = list(dict.fromkeys(unresolved))[:24]

        evidence_count = len(memory_items) + len(world_entities) + len(observations)
        load_score = _clamp((evidence_count + len(constraints) + len(unresolved) * 1.5) / 30.0)
        now = _now()
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            existing = con.execute("SELECT * FROM attention_sessions WHERE slot=?", (slot,)).fetchone()
            if existing and slot.startswith(RUN_PREFIX):
                raise ValueError("working_context_run_already_exists")
            if existing:
                session_id = existing["session_id"]
                con.execute(
                    """UPDATE attention_sessions SET goal=?,cycle_id=?,status='active',confidence=?,load_score=?,
                       observations_json=?,constraints_json=?,unresolved_json=?,outcome_json=NULL,updated_at=? WHERE session_id=?""",
                    (
                        goal, cycle_id, confidence, load_score, json.dumps(observations if slot.startswith(RUN_PREFIX) else _safe(observations), sort_keys=True),
                        json.dumps(constraints if slot.startswith(RUN_PREFIX) else _safe(constraints)), json.dumps(unresolved), now, session_id,
                    ),
                )
                con.execute("UPDATE attention_items SET status='stale',weight=weight*0.72,updated_at=? WHERE session_id=?", (now, session_id))
                con.execute("UPDATE meta_observations SET status='resolved',updated_at=? WHERE session_id=? AND status='open'", (now, session_id))
            else:
                session_id = str(uuid.uuid4())
                con.execute(
                    "INSERT INTO attention_sessions VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        session_id, slot, goal, cycle_id, "active", confidence, load_score,
                        json.dumps(observations if slot.startswith(RUN_PREFIX) else _safe(observations), sort_keys=True), json.dumps(constraints if slot.startswith(RUN_PREFIX) else _safe(constraints)),
                        json.dumps(unresolved), None, now, now,
                    ),
                )

            self._upsert_item(
                con, session_id=session_id, item_type="goal", ref_id=cycle_id, label=goal[:300],
                detail="Current desired outcome / problem under active consideration.", weight=1.0,
                payload={"cycle_id": cycle_id},
            )
            for index, constraint in enumerate(constraints if slot.startswith(RUN_PREFIX) else constraints[:16]):
                self._upsert_item(
                    con, session_id=session_id, item_type="constraint", ref_id=f"constraint:{index}",
                    label=str(constraint)[:300], detail="Active planning constraint.", weight=0.88,
                    payload={"constraint": constraint},
                )
            for item in memory_items:
                self._upsert_item(
                    con, session_id=session_id, item_type="memory", ref_id=item.get("memory_id"),
                    label=str(item.get("subject") or item.get("memory_id") or "memory")[:300],
                    detail=str(item.get("content") or "")[:4000],
                    weight=min(0.92, 0.45 + float(item.get("retrieval_score") or 0.0)),
                    payload={"kind": item.get("kind"), "confidence": item.get("confidence"), "retrieval_score": item.get("retrieval_score"),
                             **({"evidence_reference":preview_reference(item,cycle_id,"memory")} if slot.startswith(RUN_PREFIX) else {})},
                )
            for entity in world_entities:
                self._upsert_item(
                    con, session_id=session_id, item_type="world_entity", ref_id=entity.get("entity_id"),
                    label=str(entity.get("name") or entity.get("entity_id") or "world entity")[:300],
                    detail=json.dumps(_safe(entity.get("state") or {}), sort_keys=True)[:4000],
                    weight=min(0.90, 0.48 + float(entity.get("salience") or 0.0) * 0.35),
                    payload={"kind": entity.get("kind"), "confidence": entity.get("confidence"), "salience": entity.get("salience"),
                             **({"evidence_reference":preview_reference(entity,cycle_id,"world")} if slot.startswith(RUN_PREFIX) else {})},
                )
            for index, unresolved_item in enumerate(unresolved):
                self._upsert_item(
                    con, session_id=session_id, item_type="question", ref_id=f"question:{index}",
                    label=unresolved_item[:300], detail="Unresolved uncertainty requiring evidence, outcome, or review.",
                    weight=0.80 if index < 4 else 0.65, payload={"unresolved": True},
                )

            if confidence < 0.45:
                self._add_meta(
                    con, session_id=session_id, severity="warning", code="low_confidence",
                    message=f"Cycle confidence is {confidence:.2f}; additional evidence should be preferred before escalation.",
                    evidence={"confidence": confidence},
                )
            if load_score >= 0.80:
                self._add_meta(
                    con, session_id=session_id, severity="warning", code="high_context_load",
                    message="Active working context is dense; attention should favor the highest-weight evidence and unresolved items.",
                    evidence={"load_score": load_score, "evidence_count": evidence_count},
                )
            world_error = float(world_summary.get("average_prediction_error") or 0.0)
            if world_error >= 0.45:
                self._add_meta(
                    con, session_id=session_id, severity="warning", code="world_model_calibration",
                    message=f"Historical World Model prediction error is {world_error:.2f}; model-derived expectations need extra verification.",
                    evidence={"average_prediction_error": world_error},
                )
            if not memory_items:
                self._add_meta(
                    con, session_id=session_id, severity="info", code="memory_gap",
                    message="No differentiated memory was recalled for this goal; curiosity/information gathering may be useful.",
                    evidence={"goal": goal[:500]},
                )
            self._event(con, "FOCUS_CYCLE", session_id, {"cycle_id": cycle_id, "goal": goal, "confidence": confidence, "load_score": load_score, "unresolved": unresolved})

        self._pulse("attention", "working_memory", 0.82, "attention-focus", {"session_id": session_id, "cycle_id": cycle_id})
        self._pulse("metacognition", "attention", max(0.35, load_score), "context-monitor", {"session_id": session_id, "load_score": load_score})
        if unresolved:
            self._pulse("metacognition", "uncertainty", min(0.9, 0.4 + len(unresolved) * 0.04), "unresolved-monitor", {"session_id": session_id, "count": len(unresolved)})
        return self.session(slot=slot)

    def focus_run(self, **kwargs):
        return self.focus_cycle(**kwargs,slot=_run_slot())

    def record_outcome(self, *, cycle_id: str, outcome: str, score: float, notes: str = "", slot: str = "primary") -> dict[str, Any] | None:
        score = max(-1.0, min(1.0, float(score)))
        now = _now()
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            if slot.startswith(RUN_PREFIX):
                raise PermissionError("working_context_scope_denied")
            row = con.execute("SELECT * FROM attention_sessions WHERE slot=? AND cycle_id=?", (slot,cycle_id)).fetchone()
            if not row:
                return None
            session_id = row["session_id"]
            payload = {"cycle_id": cycle_id, "outcome": str(outcome)[:2000], "score": score, "notes": str(notes)[:4000]}
            con.execute(
                "UPDATE attention_sessions SET outcome_json=?,status='feedback_received',updated_at=? WHERE session_id=?",
                (json.dumps(payload, sort_keys=True), now, session_id),
            )
            con.execute("UPDATE attention_items SET weight=weight*0.92,updated_at=? WHERE session_id=? AND status='active'", (now, session_id))
            con.execute("UPDATE meta_observations SET status='resolved',updated_at=? WHERE session_id=? AND code IN ('low_confidence','memory_gap')", (now, session_id))
            self._event(con, "OUTCOME", session_id, payload)
        self._pulse("evaluation", "metacognition", min(0.95, 0.55 + abs(score) * 0.30), "outcome-reflection", {"session_id": session_id, "cycle_id": cycle_id, "score": score})
        return self.session(slot=slot)

    def record_run_outcome(self, *, cycle_id, parent_run_id, outcome, score, notes=""):
        # Internal feedback bridge: the coordinator takes parent_run_id from the stored core cycle.
        current_context().validate("feedback")
        # Internal bridge is not a grant: validate the stored-reference shape
        # before querying the exact cycle/run pair, and never infer a parent.
        try:
            RuntimeContext(parent_run_id,"cycle")
        except ValueError:
            return None
        if type(cycle_id) is not str or not cycle_id.strip() or len(cycle_id)>128:
            return None
        slot=RUN_PREFIX+parent_run_id
        now=_now()
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row=con.execute("SELECT * FROM attention_sessions WHERE slot=? AND cycle_id=?",(slot,cycle_id)).fetchone()
            if row is None or not _unexpired(row,now):
                return None
            payload={"cycle_id":cycle_id,"outcome":str(outcome)[:2000],"score":max(-1.0,min(1.0,float(score))),"notes":str(notes)[:4000]}
            con.execute("UPDATE attention_sessions SET outcome_json=?,status=\'feedback_received\',updated_at=? WHERE session_id=?", (json.dumps(payload,sort_keys=True),now,row["session_id"]))
            self._event(con,"OUTCOME",row["session_id"],payload)
            return self._read_session(con,con.execute("SELECT * FROM attention_sessions WHERE session_id=?",(row["session_id"],)).fetchone())

    def session(self, *, slot: str = "primary") -> dict[str, Any] | None:
        if slot.startswith(RUN_PREFIX) and slot!=_run_slot():
            raise PermissionError("working_context_scope_denied")
        with self._lock, self._connect() as con:
            con.execute("BEGIN")
            row = con.execute("SELECT * FROM attention_sessions WHERE slot=?", (slot,)).fetchone()
            if not row or (slot.startswith(RUN_PREFIX) and not _unexpired(row,_now())):
                return None
            return self._read_session(con,row)

    def _read_session(self,con,row):
            session = self._session(row)
            items = [self._item(x) for x in con.execute("SELECT * FROM attention_items WHERE session_id=? ORDER BY CASE item_type WHEN 'goal' THEN 0 WHEN 'constraint' THEN 1 ELSE 2 END,CASE status WHEN 'active' THEN 0 ELSE 1 END,weight DESC,updated_at DESC LIMIT 100", (row["session_id"],)).fetchall()]
            meta = [self._meta(x) for x in con.execute("SELECT * FROM meta_observations WHERE session_id=? ORDER BY CASE status WHEN 'open' THEN 0 ELSE 1 END,updated_at DESC LIMIT 60", (row["session_id"],)).fetchall()]
            return {**session, "items": items, "metacognition": meta}

    def state(self) -> dict[str, Any]:
        with self._lock, self._connect() as con:
            session_count = con.execute("SELECT COUNT(*) n FROM attention_sessions").fetchone()["n"]
            open_meta = con.execute("SELECT COUNT(*) n FROM meta_observations WHERE status='open'").fetchone()["n"]
            active_items = con.execute("SELECT COUNT(*) n FROM attention_items WHERE status='active'").fetchone()["n"]
            event_rows = con.execute("SELECT e.* FROM attention_events e LEFT JOIN attention_sessions s ON s.session_id=e.session_id WHERE s.slot NOT LIKE \'run:%\' ORDER BY e.created_at DESC LIMIT 40").fetchall()
            active_run_count=sum(_unexpired(row,_now()) for row in con.execute("SELECT created_at FROM attention_sessions WHERE slot LIKE \'run:%\' AND created_at>=?",((datetime.now(timezone.utc)-timedelta(seconds=RUN_TTL_SECONDS)).isoformat(),)))
        current = self.session(slot="primary")
        return {
            "ok": True,
            "schema": SCHEMA,
            "summary": {
                "sessions": int(session_count),
                "active_items": int(active_items),
                "open_meta": int(open_meta),
                "has_active_context": current is not None or active_run_count>0,
                "active_run_contexts":active_run_count,
                "run_payloads_hidden":True,
            },
            "current": current,
            "events": [{**dict(row), "payload": json.loads(row["payload_json"] or "{}")} for row in event_rows],
            "safety": {
                "working_context_is_durable_truth": False,
                "world_model_mutation": False,
                "external_execution": False,
                "connector_mutation": False,
            },
        }
