#!/usr/bin/env python3
"""Procedural Memory + Skill Selection Fabric for MSC.

Skills are structured reusable procedures linked to procedural Memory Fabric
records. Matching is deterministic and inspectable: lexical relevance,
precondition satisfaction, confidence, and observed outcome history. Selection
never invokes a capability, executes code, or bypasses owner approval.
"""
from __future__ import annotations

from services.system.msc_master_capabilities import REGISTRY

import json
import re
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from services.storage.msc_sqlite import durable_connect
from typing import Any

SCHEMA = "MSC-SKILL-SELECTION-1.0"
_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_-]{1,63}", re.I)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _tokens(value: str) -> set[str]:
    return {m.group(0).lower() for m in _TOKEN_RE.finditer(value or "")}


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


class SkillSelectionStore:
    def __init__(self, db_path: str | Path, memory: Any, fabric: Any | None = None):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.memory = memory
        self.fabric = fabric
        self._lock = threading.RLock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return durable_connect(self.db_path, timeout=10.0)

    def _init_db(self) -> None:
        with self._lock, self._connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS skills(
                    skill_id TEXT PRIMARY KEY, memory_id TEXT NOT NULL,
                    name TEXT NOT NULL, description TEXT NOT NULL,
                    steps_json TEXT NOT NULL, tags_json TEXT NOT NULL,
                    preconditions_json TEXT NOT NULL, effects_json TEXT NOT NULL,
                    risk TEXT NOT NULL, capability_ref TEXT,
                    confidence REAL NOT NULL, status TEXT NOT NULL,
                    use_count INTEGER NOT NULL DEFAULT 0,
                    success_score REAL NOT NULL DEFAULT 0.5,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_skills_status ON skills(status,updated_at DESC);
                CREATE TABLE IF NOT EXISTS historical_skills(
                    historical_skill_id TEXT PRIMARY KEY,
                    source_ref TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    steps_json TEXT NOT NULL,
                    tags_json TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    observed_at TEXT NOT NULL,
                    imported_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_historical_skills_observed
                    ON historical_skills(observed_at DESC);
                CREATE TABLE IF NOT EXISTS skill_events(
                    event_id TEXT PRIMARY KEY, skill_id TEXT NOT NULL,
                    event_type TEXT NOT NULL, score REAL,
                    payload_json TEXT NOT NULL, created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_skill_events ON skill_events(skill_id,created_at DESC);
                """
            )

    def _pulse(self, source: str, target: str, strength: float, kind: str, payload: dict[str, Any]) -> None:
        if self.fabric is None:
            return
        try:
            self.fabric.pulse(source, target, strength=_clamp(strength), kind=kind, payload=payload)
        except (TypeError, ValueError):
            pass

    @staticmethod
    def _record(row: sqlite3.Row) -> dict[str, Any]:
        return {"skill_id": row["skill_id"], "memory_id": row["memory_id"],
                "name": row["name"], "description": row["description"],
                "steps": json.loads(row["steps_json"] or "[]"),
                "tags": json.loads(row["tags_json"] or "[]"),
                "preconditions": json.loads(row["preconditions_json"] or "{}"),
                "effects": json.loads(row["effects_json"] or "{}"),
                "risk": row["risk"], "capability_ref": row["capability_ref"],
                "confidence": float(row["confidence"]), "status": row["status"],
                "use_count": int(row["use_count"]), "success_score": float(row["success_score"]),
                "created_at": row["created_at"], "updated_at": row["updated_at"]}

    def register(self, *, name: str, description: str, steps: list[str],
                 tags: list[str] | None = None, preconditions: dict[str, Any] | None = None,
                 effects: dict[str, Any] | None = None, risk: str = "unknown",
                 capability_ref: str | None = None, confidence: float = 0.7) -> dict[str, Any]:
        name, description = str(name or "").strip()[:240], str(description or "").strip()[:5000]
        if not name or not description:
            raise ValueError("name and description are required")
        if not isinstance(steps, list) or not [x for x in steps if str(x).strip()]:
            raise ValueError("at least one procedure step is required")
        clean_steps = [str(x).strip()[:1600] for x in steps if str(x).strip()][:32]
        clean_tags = sorted({str(x).strip().lower()[:80] for x in (tags or []) if str(x).strip()})[:32]
        preconditions = preconditions or {}
        effects = effects or {}
        if not isinstance(preconditions, dict) or not isinstance(effects, dict):
            raise ValueError("preconditions and effects must be objects")
        confidence = _clamp(confidence)
        memory = self.memory.encode(
            kind="procedural", subject=name,
            content=description + "\n\nProcedure:\n" + "\n".join(f"{i+1}. {x}" for i, x in enumerate(clean_steps)),
            tags=["skill", *clean_tags], importance=max(0.55, confidence),
            confidence=confidence, source_kind="skill-registry",
        )["memory"]
        skill_id, now = str(uuid.uuid4()), _now()
        with self._lock, self._connect() as con:
            con.execute(
                "INSERT INTO skills VALUES(?,?,?,?,?,?,?,?,?,?,?,?,0,0.5,?,?)",
                (skill_id, memory["memory_id"], name, description,
                 json.dumps(clean_steps), json.dumps(clean_tags),
                 json.dumps(preconditions, sort_keys=True, default=str),
                 json.dumps(effects, sort_keys=True, default=str),
                 str(risk or "unknown")[:80], str(capability_ref)[:300] if capability_ref else None,
                 confidence, "active", now, now),
            )
            con.execute("INSERT INTO skill_events VALUES(?,?,?,?,?,?)",
                        (str(uuid.uuid4()), skill_id, "REGISTER", None,
                         json.dumps({"memory_id": memory["memory_id"]}), now))
        self._pulse("procedural_memory", "skill_selection", confidence, "skill-register", {"skill_id": skill_id})
        return {"ok": True, "skill": self.get(skill_id)}

    def record_historical_skill(
        self,
        *,
        source_ref: str,
        name: str,
        description: str,
        steps: list[str],
        tags: list[str] | None = None,
        confidence: float = 1.0,
        observed_at: str,
    ) -> dict[str, Any]:
        """Preserve a source-described skill without activating it."""
        source_ref = str(source_ref or "").strip()[:500]
        name = str(name or "").strip()[:240]
        description = str(description or "").strip()[:5000]
        observed_at = str(observed_at or "").strip()[:100]
        clean_steps = [
            str(x).strip()[:1600] for x in (steps or []) if str(x).strip()
        ][:32]
        clean_tags = sorted({
            str(x).strip().lower()[:80]
            for x in (tags or [])
            if str(x).strip()
        })[:32]
        if not source_ref or not name or not description or not clean_steps or not observed_at:
            raise ValueError(
                "source_ref, name, description, steps, and observed_at are required"
            )
        confidence = _clamp(confidence)
        imported_at = _now()
        with self._lock, self._connect() as con:
            row = con.execute(
                "SELECT * FROM historical_skills WHERE source_ref=?",
                (source_ref,),
            ).fetchone()
            if row is None:
                historical_skill_id = str(uuid.uuid4())
                con.execute(
                    """INSERT INTO historical_skills
                       VALUES(?,?,?,?,?,?,?,?,?)""",
                    (
                        historical_skill_id,
                        source_ref,
                        name,
                        description,
                        json.dumps(clean_steps),
                        json.dumps(clean_tags),
                        confidence,
                        observed_at,
                        imported_at,
                    ),
                )
                deduplicated = False
                row = con.execute(
                    "SELECT * FROM historical_skills WHERE source_ref=?",
                    (source_ref,),
                ).fetchone()
            else:
                deduplicated = True
        item = dict(row)
        item["steps"] = json.loads(item.pop("steps_json") or "[]")
        item["tags"] = json.loads(item.pop("tags_json") or "[]")
        return {
            "ok": True,
            "historical_skill": item,
            "deduplicated": deduplicated,
            "active_skill_created": False,
            "procedural_memory_created": False,
        }

    def historical_skills(self, limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(500, int(limit)))
        with self._lock, self._connect() as con:
            rows = con.execute(
                """SELECT * FROM historical_skills
                   ORDER BY observed_at DESC, imported_at DESC LIMIT ?""",
                (limit,),
            ).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["steps"] = json.loads(item.pop("steps_json") or "[]")
            item["tags"] = json.loads(item.pop("tags_json") or "[]")
            out.append(item)
        return out

    def get(self, skill_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as con:
            row = con.execute("SELECT * FROM skills WHERE skill_id=?", (str(skill_id),)).fetchone()
        return self._record(row) if row else None

    @staticmethod
    def _preconditions(preconditions: dict[str, Any], facts: dict[str, Any]) -> tuple[bool, list[str], float]:
        if not preconditions:
            return True, [], 1.0
        missing, matched = [], 0
        for key, expected in preconditions.items():
            if key not in facts:
                missing.append(f"missing {key}={expected!r}")
            elif facts[key] == expected:
                matched += 1
            else:
                missing.append(f"{key} expected {expected!r}, observed {facts[key]!r}")
        return not missing, missing, matched / max(1, len(preconditions))

    def match(self, *, query: str, facts: dict[str, Any] | None = None, limit: int = 8) -> dict[str, Any]:
        query = str(query or "").strip()[:10000]
        facts = facts or {}
        if not isinstance(facts, dict):
            raise ValueError("facts must be an object")
        qtokens = _tokens(query)
        limit = max(1, min(50, int(limit)))
        with self._lock, self._connect() as con:
            rows = con.execute("SELECT * FROM skills WHERE status='active' ORDER BY updated_at DESC").fetchall()
        results = []
        for row in rows:
            skill = self._record(row)
            stokens = _tokens(" ".join([skill["name"], skill["description"], *skill["tags"], *skill["steps"]]))
            overlap = len(qtokens & stokens) / max(1, len(qtokens)) if qtokens else 0.0
            ready, blockers, pre_score = self._preconditions(skill["preconditions"], facts)
            score = _clamp(overlap*.50 + skill["confidence"]*.20 + skill["success_score"]*.20 + pre_score*.10)
            results.append({**skill, "match_score": score, "preconditions_satisfied": ready,
                            "precondition_score": pre_score, "blockers": blockers,
                            "invocation_allowed": False,
                            "capability_evidence": REGISTRY.reference_evidence(skill["capability_ref"])})
        results.sort(key=lambda x: (x["preconditions_satisfied"], x["match_score"]), reverse=True)
        selected = results[:limit]
        if selected:
            self._pulse("procedural_memory", "skill_selection", selected[0]["match_score"], "skill-match", {"matches": len(selected)})
            self._pulse("skill_selection", "decision", selected[0]["match_score"]*.75, "capability-candidate", {"matches": len(selected)})
        return {"ok": True, "schema": SCHEMA, "query": query, "count": len(selected),
                "matches": selected, "safety": {"skill_invocation": False,
                "external_execution": False, "self_approval": False}}

    def record_outcome(self, *, skill_id: str, score: float, notes: str = "") -> dict[str, Any]:
        score = max(-1.0, min(1.0, float(score)))
        now = _now()
        with self._lock, self._connect() as con:
            row = con.execute("SELECT * FROM skills WHERE skill_id=?", (str(skill_id),)).fetchone()
            if not row:
                raise ValueError("skill not found")
            skill = self._record(row)
            normalized = (score + 1.0) / 2.0
            updated = skill["success_score"]*.8 + normalized*.2
            con.execute("UPDATE skills SET use_count=use_count+1,success_score=?,updated_at=? WHERE skill_id=?",
                        (updated, now, skill_id))
            con.execute("INSERT INTO skill_events VALUES(?,?,?,?,?,?)",
                        (str(uuid.uuid4()), skill_id, "OUTCOME", score,
                         json.dumps({"notes": str(notes or "")[:4000]}), now))
        self.memory.encode(kind="episodic", subject=f"Skill outcome: {skill['name']}",
                           content=f"Outcome score {score:+.2f}. {str(notes or '').strip()}",
                           tags=["skill-outcome", skill_id], importance=max(.45, abs(score)),
                           confidence=.9, source_kind="skill-outcome", source_ref=skill_id)
        self._pulse("evaluation", "procedural_memory", max(.4, abs(score)), "skill-outcome", {"skill_id": skill_id, "score": score})
        return {"ok": True, "skill": self.get(skill_id), "score": score}

    def state(self, limit: int = 100) -> dict[str, Any]:
        limit = max(1, min(500, int(limit)))
        with self._lock, self._connect() as con:
            rows = con.execute("SELECT * FROM skills ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
            outcomes = con.execute("SELECT COUNT(*) n FROM skill_events WHERE event_type='OUTCOME'").fetchone()["n"]
        skills = [self._record(x) for x in rows]
        historical = self.historical_skills(limit=limit)
        return {"ok": True, "schema": SCHEMA,
                "summary": {"skills": len(skills), "active": sum(1 for x in skills if x["status"] == "active"), "outcomes": int(outcomes), "historical_skills": len(historical)},
                "skills": skills,
                "historical_skills": historical,
                "safety": {"skill_invocation": False,
                           "historical_skills_are_matchable": False, "external_execution": False,
                           "arbitrary_code": False, "self_approval": False}}
