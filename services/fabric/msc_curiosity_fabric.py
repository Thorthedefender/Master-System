#!/usr/bin/env python3
"""Persistent Curiosity / information-gap Fabric for MSC.

Curiosity converts unresolved working-context gaps into ranked questions and
evidence requests. It never performs the search, calls tools, executes actions,
or promotes a question into truth. The queue is an inspectable planning aid for
Brain/owner review.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCHEMA = "MSC-CURIOSITY-FABRIC-1.0"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _fingerprint(question: str) -> str:
    normalized = " ".join(str(question or "").lower().split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


class CuriosityFabricStore:
    def __init__(self, db_path: str | Path, fabric: Any | None = None):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.fabric = fabric
        self._lock = threading.RLock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.db_path, timeout=10.0)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA synchronous=FULL")
        return con

    def _init_db(self) -> None:
        with self._lock, self._connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS curiosity_items (
                    item_id TEXT PRIMARY KEY,
                    fingerprint TEXT NOT NULL UNIQUE,
                    source_session_id TEXT,
                    source_code TEXT NOT NULL,
                    question TEXT NOT NULL,
                    rationale TEXT NOT NULL,
                    evidence_kind TEXT NOT NULL,
                    priority REAL NOT NULL,
                    status TEXT NOT NULL,
                    resolution_notes TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_curiosity_status ON curiosity_items(status,priority DESC,updated_at DESC);
                CREATE TABLE IF NOT EXISTS curiosity_events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    item_id TEXT,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_curiosity_events ON curiosity_events(created_at DESC);
                """
            )

    def _pulse(self, strength: float, payload: dict[str, Any]) -> None:
        if self.fabric is None:
            return
        try:
            self.fabric.pulse("uncertainty", "curiosity", strength=max(0.0, min(1.0, strength)), kind="information-gap", payload=payload)
            self.fabric.pulse("curiosity", "goals", strength=max(0.0, min(1.0, strength * 0.8)), kind="question-candidate", payload=payload)
        except (TypeError, ValueError):
            pass

    def _upsert(self, con: sqlite3.Connection, *, session_id: str | None, source_code: str,
                question: str, rationale: str, evidence_kind: str, priority: float) -> dict[str, Any]:
        question = str(question or "").strip()[:2000]
        if not question:
            raise ValueError("question is required")
        fp = _fingerprint(question)
        priority = max(0.0, min(1.0, float(priority)))
        now = _now()
        row = con.execute("SELECT * FROM curiosity_items WHERE fingerprint=?", (fp,)).fetchone()
        if row:
            con.execute(
                """UPDATE curiosity_items SET source_session_id=?,source_code=?,rationale=?,evidence_kind=?,
                   priority=MAX(priority,?),status=CASE WHEN status='resolved' THEN status ELSE 'open' END,updated_at=?
                   WHERE fingerprint=?""",
                (session_id, source_code[:100], rationale[:3000], evidence_kind[:100], priority, now, fp),
            )
            item_id = row["item_id"]
        else:
            item_id = str(uuid.uuid4())
            con.execute(
                "INSERT INTO curiosity_items VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (item_id, fp, session_id, source_code[:100], question, rationale[:3000], evidence_kind[:100], priority, "open", None, now, now),
            )
        con.execute(
            "INSERT INTO curiosity_events VALUES(?,?,?,?,?)",
            (str(uuid.uuid4()), "QUESTION_REFRESH", item_id, json.dumps({"source_code": source_code, "priority": priority}, sort_keys=True), now),
        )
        return self.get(item_id, con=con)

    def refresh(self, attention_state: dict[str, Any] | None) -> dict[str, Any]:
        current = (attention_state or {}).get("current") if "current" in (attention_state or {}) else attention_state
        if not current:
            return {"ok": True, "created_or_refreshed": 0, "items": []}
        session_id = current.get("session_id")
        goal = str(current.get("goal") or "the active goal")
        candidates: list[tuple[str, str, str, str, float]] = []
        for index, gap in enumerate((current.get("unresolved") or [])[:12]):
            candidates.append((
                f"unresolved_{index}",
                f"What evidence would best resolve this uncertainty: {gap}",
                f"The active goal '{goal[:300]}' contains an unresolved item that should be answered before confidence rises.",
                "evidence",
                max(0.55, 0.86 - index * 0.035),
            ))
        for meta in current.get("metacognition") or []:
            if meta.get("status") != "open":
                continue
            code = str(meta.get("code") or "metacognition")
            if code == "low_confidence":
                question = f"Which missing observation would most increase confidence for: {goal[:500]}?"
                kind, priority = "observation", 0.95
            elif code == "memory_gap":
                question = f"What prior examples, procedures, or outcomes are relevant to: {goal[:500]}?"
                kind, priority = "memory", 0.82
            elif code == "world_model_calibration":
                question = "Which recent World Model predictions produced the largest error, and what evidence explains the mismatch?"
                kind, priority = "prediction_outcome", 0.92
            elif code == "high_context_load":
                question = f"Which evidence can be safely deprioritized while preserving the decision-critical context for: {goal[:500]}?"
                kind, priority = "attention", 0.78
            else:
                question = f"What evidence would resolve metacognitive alert '{code}' for the current goal?"
                kind, priority = "evidence", 0.7
            candidates.append((code, question, str(meta.get("message") or code), kind, priority))
        created: list[dict[str, Any]] = []
        with self._lock, self._connect() as con:
            for source_code, question, rationale, evidence_kind, priority in candidates[:24]:
                created.append(self._upsert(
                    con,
                    session_id=session_id,
                    source_code=source_code,
                    question=question,
                    rationale=rationale,
                    evidence_kind=evidence_kind,
                    priority=priority,
                ))
        if created:
            self._pulse(max(x["priority"] for x in created), {"session_id": session_id, "questions": len(created)})
        return {"ok": True, "created_or_refreshed": len(created), "items": created}

    def resolve(self, item_id: str, notes: str = "") -> dict[str, Any]:
        item_id = str(item_id or "").strip()
        if not item_id:
            raise ValueError("item_id is required")
        now = _now()
        with self._lock, self._connect() as con:
            row = con.execute("SELECT item_id FROM curiosity_items WHERE item_id=?", (item_id,)).fetchone()
            if not row:
                raise ValueError("curiosity item not found")
            con.execute("UPDATE curiosity_items SET status='resolved',resolution_notes=?,updated_at=? WHERE item_id=?", (str(notes or "")[:3000], now, item_id))
            con.execute("INSERT INTO curiosity_events VALUES(?,?,?,?,?)", (str(uuid.uuid4()), "RESOLVED", item_id, json.dumps({"notes": str(notes or "")[:3000]}), now))
            return {"ok": True, "item": self.get(item_id, con=con)}

    def get(self, item_id: str, *, con: sqlite3.Connection | None = None) -> dict[str, Any] | None:
        own = con is None
        connection = con or self._connect()
        try:
            row = connection.execute("SELECT * FROM curiosity_items WHERE item_id=?", (item_id,)).fetchone()
            return dict(row) if row else None
        finally:
            if own:
                connection.close()

    def state(self, limit: int = 50) -> dict[str, Any]:
        limit = max(1, min(200, int(limit)))
        with self._lock, self._connect() as con:
            open_count = con.execute("SELECT COUNT(*) n FROM curiosity_items WHERE status='open'").fetchone()["n"]
            resolved_count = con.execute("SELECT COUNT(*) n FROM curiosity_items WHERE status='resolved'").fetchone()["n"]
            rows = con.execute("SELECT * FROM curiosity_items ORDER BY CASE status WHEN 'open' THEN 0 ELSE 1 END,priority DESC,updated_at DESC LIMIT ?", (limit,)).fetchall()
            events = con.execute("SELECT * FROM curiosity_events ORDER BY created_at DESC LIMIT 30").fetchall()
        return {
            "ok": True,
            "schema": SCHEMA,
            "summary": {"open": int(open_count), "resolved": int(resolved_count)},
            "items": [dict(row) for row in rows],
            "events": [{**dict(row), "payload": json.loads(row["payload_json"] or "{}")} for row in events],
            "safety": {
                "performs_search": False,
                "calls_tools": False,
                "executes_actions": False,
                "questions_are_truth": False,
                "connector_mutation": False
            }
        }
