#!/usr/bin/env python3
"""Persistent cognitive-fabric substrate for MSC.

This module is deliberately small and deterministic.  It gives the Control
Center a real, inspectable graph for learning, memory, reasoning, planning and
other cognitive lanes without pretending that the graph itself is a mind.

The runtime stores:
- named fabric nodes with activation levels,
- weighted directed connections,
- durable memories,
- activation/learning/reasoning events,
- deterministic associative reasoning runs.

All state lives in one Master-owned SQLite database.  No downstream service
stores are opened from this module.
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from services.storage.msc_sqlite import durable_connect
from services.fabric.msc_context_relevance import scope_allowed, overlap as objective_overlap, receipt as relevance_receipt
from services.fabric.msc_semantic_selection import Selector, SCAN_LIMIT, ROW_BYTES
from typing import Any, Iterable


SCHEMA_VERSION = "MSC-COGNITIVE-FABRIC-1.0"
_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_-]{1,63}", re.I)


@dataclass(frozen=True)
class FabricSpec:
    fabric_id: str
    title: str
    category: str
    role: str


FABRICS: tuple[FabricSpec, ...] = (
    FabricSpec("sensory", "Sensory Fabric", "input", "Normalizes incoming signals before they enter active cognition."),
    FabricSpec("ingest", "Ingest Fabric", "input", "Accepts external artifacts and routes them into safe staging lanes."),
    FabricSpec("attention", "Attention Fabric", "control", "Selects which signals deserve scarce working focus."),
    FabricSpec("salience", "Salience Fabric", "control", "Tracks importance, urgency, novelty and value signals."),
    FabricSpec("working_memory", "Working Memory", "memory", "Keeps the currently active context available for other fabrics."),
    FabricSpec("episodic_memory", "Episodic Memory", "memory", "Stores event-like experiences and their temporal context."),
    FabricSpec("semantic_memory", "Semantic Memory", "memory", "Stores concepts, facts and durable associations."),
    FabricSpec("knowledge", "Knowledge Fabric", "memory", "Connects durable information into a retrievable knowledge graph."),
    FabricSpec("learning", "Learning Fabric", "learning", "Turns observations, feedback and outcomes into strengthened knowledge."),
    FabricSpec("logic", "Logic Fabric", "reasoning", "Performs deterministic association, constraint and inference passes."),
    FabricSpec("simulation", "Simulation Fabric", "reasoning", "Provides a lane for hypothetical state and consequence modeling."),
    FabricSpec("planning", "Planning Fabric", "executive", "Transforms goals and constraints into ordered candidate actions."),
    FabricSpec("goals", "Goal Fabric", "executive", "Maintains desired states, priorities and completion conditions."),
    FabricSpec("action", "Action Fabric", "output", "Represents approved operations that may be handed to real executors."),
    FabricSpec("evaluation", "Evaluation Fabric", "learning", "Compares outcomes with expectations and produces feedback."),
    FabricSpec("timeline", "Timeline Fabric", "memory", "Keeps ordered temporal relationships between events and state changes."),
    FabricSpec("identity", "Identity Fabric", "context", "Maintains who/what context so memories and actions stay attributable."),
    FabricSpec("social", "Social Fabric", "context", "Represents people, relationships, roles and interaction context."),
    FabricSpec("creativity", "Creativity Fabric", "reasoning", "Supports recombination of existing concepts into candidate ideas."),
    FabricSpec("metacognition", "Metacognition Fabric", "control", "Observes cognitive activity, confidence and unresolved work."),
    FabricSpec("safety", "Safety Fabric", "control", "Carries constraints, approval boundaries and risk signals."),
    FabricSpec("orchestration", "Orchestration Fabric", "executive", "Coordinates cross-fabric cycles and system-level handoffs."),
)


DEFAULT_EDGES: tuple[tuple[str, str, str, float], ...] = (
    ("sensory", "attention", "signal", 0.90),
    ("ingest", "attention", "signal", 0.80),
    ("attention", "working_memory", "focus", 0.95),
    ("salience", "attention", "bias", 0.80),
    ("identity", "working_memory", "context", 0.75),
    ("social", "identity", "context", 0.70),
    ("working_memory", "logic", "context", 0.90),
    ("working_memory", "learning", "observation", 0.80),
    ("working_memory", "planning", "context", 0.75),
    ("semantic_memory", "knowledge", "knowledge", 0.95),
    ("episodic_memory", "knowledge", "knowledge", 0.85),
    ("timeline", "episodic_memory", "sequence", 0.80),
    ("knowledge", "working_memory", "recall", 0.85),
    ("knowledge", "logic", "evidence", 0.90),
    ("knowledge", "simulation", "model", 0.75),
    ("learning", "semantic_memory", "consolidate", 0.85),
    ("learning", "episodic_memory", "consolidate", 0.75),
    ("learning", "knowledge", "strengthen", 0.90),
    ("logic", "simulation", "hypothesis", 0.70),
    ("logic", "planning", "constraint", 0.80),
    ("creativity", "simulation", "candidate", 0.75),
    ("goals", "planning", "objective", 0.95),
    ("simulation", "planning", "forecast", 0.75),
    ("planning", "safety", "review", 0.95),
    ("safety", "action", "gate", 0.95),
    ("planning", "action", "proposal", 0.75),
    ("action", "evaluation", "outcome", 0.95),
    ("evaluation", "learning", "feedback", 0.95),
    ("evaluation", "salience", "value", 0.70),
    ("metacognition", "attention", "control", 0.75),
    ("metacognition", "evaluation", "monitor", 0.80),
    ("orchestration", "attention", "coordinate", 0.70),
    ("orchestration", "planning", "coordinate", 0.80),
    ("orchestration", "metacognition", "observe", 0.70),
)


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _tokens(value: str) -> set[str]:
    return {m.group(0).lower() for m in _TOKEN_RE.finditer(value or "")}


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


class CognitiveFabricStore:
    """SQLite-backed graph + associative memory runtime."""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return durable_connect(self.db_path, timeout=10.0)

    def _init_db(self) -> None:
        with self._lock, self._connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS fabric_nodes (
                    fabric_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    category TEXT NOT NULL,
                    role TEXT NOT NULL,
                    activation REAL NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS fabric_edges (
                    source TEXT NOT NULL,
                    target TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    weight REAL NOT NULL,
                    uses INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (source, target, kind),
                    FOREIGN KEY(source) REFERENCES fabric_nodes(fabric_id),
                    FOREIGN KEY(target) REFERENCES fabric_nodes(fabric_id)
                );
                CREATE TABLE IF NOT EXISTS fabric_memories (
                    memory_id TEXT PRIMARY KEY,
                    subject TEXT NOT NULL,
                    content TEXT NOT NULL,
                    tags_json TEXT NOT NULL,
                    importance REAL NOT NULL,
                    created_at TEXT NOT NULL,
                    last_used_at TEXT,
                    use_count INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS fabric_events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    source TEXT,
                    target TEXT,
                    strength REAL NOT NULL DEFAULT 0,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_fabric_events_created ON fabric_events(created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_fabric_memories_created ON fabric_memories(created_at DESC);
                CREATE TABLE IF NOT EXISTS reasoning_runs (
                    run_id TEXT PRIMARY KEY,
                    goal TEXT NOT NULL,
                    premises_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            now = _utcnow()
            for spec in FABRICS:
                con.execute(
                    """INSERT INTO fabric_nodes(fabric_id,title,category,role,activation,updated_at)
                       VALUES(?,?,?,?,0,?)
                       ON CONFLICT(fabric_id) DO UPDATE SET
                         title=excluded.title, category=excluded.category, role=excluded.role""",
                    (spec.fabric_id, spec.title, spec.category, spec.role, now),
                )
            for source, target, kind, weight in DEFAULT_EDGES:
                con.execute(
                    """INSERT INTO fabric_edges(source,target,kind,weight,uses,updated_at)
                       VALUES(?,?,?,?,0,?)
                       ON CONFLICT(source,target,kind) DO NOTHING""",
                    (source, target, kind, weight, now),
                )

    @property
    def fabric_ids(self) -> set[str]:
        return {spec.fabric_id for spec in FABRICS}

    def _require_fabric(self, fabric_id: str) -> str:
        fabric_id = str(fabric_id or "").strip().lower()
        if fabric_id not in self.fabric_ids:
            raise ValueError(f"unknown fabric: {fabric_id or '<empty>'}")
        return fabric_id

    def _event(self, con: sqlite3.Connection, event_type: str, *, source: str | None = None,
               target: str | None = None, strength: float = 0.0, payload: dict[str, Any] | None = None) -> str:
        event_id = str(uuid.uuid4())
        con.execute(
            "INSERT INTO fabric_events VALUES(?,?,?,?,?,?,?)",
            (event_id, event_type, source, target, float(strength), json.dumps(payload or {}, sort_keys=True), _utcnow()),
        )
        return event_id

    def _apply_signal(self, con: sqlite3.Connection, source: str, target: str, strength: float,
                      kind: str, payload: dict[str, Any] | None = None) -> str:
        source = self._require_fabric(source)
        target = self._require_fabric(target)
        strength = _clamp(strength)
        now = _utcnow()

        # Natural decay keeps the graph visually alive without activation sticking forever.
        con.execute("UPDATE fabric_nodes SET activation=activation*0.86, updated_at=?", (now,))
        con.execute(
            "UPDATE fabric_nodes SET activation=MIN(1.0, activation + ?), updated_at=? WHERE fabric_id=?",
            (max(0.08, strength * 0.45), now, source),
        )
        con.execute(
            "UPDATE fabric_nodes SET activation=MIN(1.0, activation + ?), updated_at=? WHERE fabric_id=?",
            (max(0.12, strength * 0.70), now, target),
        )

        row = con.execute(
            "SELECT weight, uses FROM fabric_edges WHERE source=? AND target=? AND kind=?",
            (source, target, kind),
        ).fetchone()
        if row:
            # Small bounded Hebbian-style reinforcement: used pathways become slightly easier.
            weight = min(1.5, float(row["weight"]) + 0.015 * strength)
            con.execute(
                "UPDATE fabric_edges SET weight=?, uses=uses+1, updated_at=? WHERE source=? AND target=? AND kind=?",
                (weight, now, source, target, kind),
            )
        else:
            weight = 0.35 + 0.30 * strength
            con.execute(
                "INSERT INTO fabric_edges(source,target,kind,weight,uses,updated_at) VALUES(?,?,?,?,1,?)",
                (source, target, kind, weight, now),
            )

        # One-hop spread gives downstream fabrics a measurable activation trace.
        for edge in con.execute("SELECT target, weight FROM fabric_edges WHERE source=?", (target,)).fetchall():
            spread = strength * float(edge["weight"]) * 0.14
            if spread <= 0.01:
                continue
            con.execute(
                "UPDATE fabric_nodes SET activation=MIN(1.0, activation + ?), updated_at=? WHERE fabric_id=?",
                (spread, now, edge["target"]),
            )

        event_payload = {"signal_kind": kind, **(payload or {})}
        event_payload.setdefault("kind", kind)
        return self._event(
            con,
            "SIGNAL",
            source=source,
            target=target,
            strength=strength,
            payload=event_payload,
        )

    def pulse(self, source: str, target: str, *, strength: float = 0.65, kind: str = "signal",
              payload: dict[str, Any] | None = None) -> dict[str, Any]:
        kind = str(kind or "signal").strip()[:64]
        with self._lock, self._connect() as con:
            event_id = self._apply_signal(con, source, target, strength, kind, payload)
        return {"ok": True, "event_id": event_id, "source": source, "target": target, "strength": _clamp(strength)}

    def learn(self, *, subject: str, content: str, tags: Iterable[str] = (), importance: float = 0.5) -> dict[str, Any]:
        subject = str(subject or "").strip()[:240]
        content = str(content or "").strip()
        if not subject:
            raise ValueError("subject is required")
        if not content:
            raise ValueError("content is required")
        if len(content) > 20000:
            raise ValueError("content exceeds 20000 characters")
        clean_tags = sorted({_t for value in tags for _t in [str(value).strip().lower()] if _t})[:32]
        importance = _clamp(importance)
        memory_id = str(uuid.uuid4())
        now = _utcnow()
        with self._lock, self._connect() as con:
            con.execute(
                "INSERT INTO fabric_memories VALUES(?,?,?,?,?,?,NULL,0)",
                (memory_id, subject, content, json.dumps(clean_tags), importance, now),
            )
            self._apply_signal(con, "learning", "working_memory", max(0.35, importance), "encode",
                               {"memory_id": memory_id, "subject": subject})
            self._apply_signal(con, "learning", "knowledge", max(0.45, importance), "consolidate",
                               {"memory_id": memory_id, "subject": subject})
            self._apply_signal(con, "knowledge", "semantic_memory", max(0.30, importance * 0.8), "store",
                               {"memory_id": memory_id})
            self._event(con, "LEARN", source="learning", target="knowledge", strength=importance,
                        payload={"memory_id": memory_id, "subject": subject, "tags": clean_tags})
        return {
            "ok": True,
            "memory": {
                "memory_id": memory_id,
                "subject": subject,
                "content": content,
                "tags": clean_tags,
                "importance": importance,
                "created_at": now,
            },
        }

    def reason(self, *, goal: str, premises: Iterable[str] = (), limit: int = 8, context_goal: str | None = None) -> dict[str, Any]:
        """Run a deterministic associative retrieval pass over learned memories.

        This is intentionally transparent: it scores overlap between the goal,
        premises, tags and memory text, then returns the strongest associations.
        It is a substrate for future symbolic/LLM reasoners, not a claim of human
        cognition.
        """
        goal = str(goal or "").strip()
        if not goal:
            raise ValueError("goal is required")
        if len(goal) > 4000:
            raise ValueError("goal exceeds 4000 characters")
        premise_list = [str(x).strip() for x in premises if str(x).strip()][:32]
        # Strict ranking ignores premises; do not present a truncated list as full context.
        if context_goal is not None:
            premise_list=[]
        query_tokens = _tokens(" ".join([goal, *premise_list]))
        limit = max(1, min(25, int(limit)))
        run_id = str(uuid.uuid4())
        now = _utcnow()

        with self._lock, self._connect() as con:
            if context_goal is not None:
                rows=con.execute("SELECT * FROM fabric_memories WHERE length(CAST(content AS BLOB))+length(CAST(subject AS BLOB))+length(CAST(tags_json AS BLOB))<=? ORDER BY created_at DESC,memory_id LIMIT ?",(ROW_BYTES,SCAN_LIMIT+1)).fetchall()
            else:
                rows = con.execute("SELECT * FROM fabric_memories ORDER BY created_at DESC LIMIT 500").fetchall()
            scored: list[dict[str, Any]] = []
            scope_excluded = irrelevant_excluded = 0
            selector=Selector(context_goal) if context_goal is not None else None
            if selector is not None:
                selector.scan_truncated=len(rows)>SCAN_LIMIT
            for row in rows[:SCAN_LIMIT]:
                try:
                    tags = json.loads(row["tags_json"] or "[]")
                except (ValueError,TypeError):
                    if selector is None:
                        raise
                    selector.scanned+=1
                    selector.reject("malformed")
                    continue
                if selector is not None:
                    selector.offer({"memory_id":row["memory_id"],"subject":row["subject"],"content":row["content"],
                                    "tags":tags,"importance":row["importance"]})
                    continue
                mem_tokens = _tokens(f"{row['subject']} {row['content']} {' '.join(tags)}")
                overlap = len(query_tokens & mem_tokens)
                if query_tokens:
                    lexical = overlap / max(1.0, math.sqrt(len(query_tokens) * max(1, len(mem_tokens))))
                else:
                    lexical = 0.0
                score = lexical * 0.78 + float(row["importance"]) * 0.18 + min(int(row["use_count"]), 20) * 0.002
                if overlap == 0 and score < 0.12:
                    continue
                scored.append({
                    "memory_id": row["memory_id"],
                    "subject": row["subject"],
                    "content": row["content"],
                    "tags": tags,
                    "importance": float(row["importance"]),
                    "overlap": overlap,
                    "score": round(score, 4),
                })
            scored.sort(key=lambda item: (item["score"], item["importance"]), reverse=True)
            associations = scored[:limit]
            selection=None
            if selector is not None:
                chosen,selection=selector.finish(limit)
                associations=[{**record,"score":match["score"],"overlap":match["objective_matches"],
                               "semantic_selection":match} for match,record in chosen]
                scope_excluded=selection["rejected"].get("scope",0)
                irrelevant_excluded=selection["rejected"].get("irrelevant",0)
            if associations and selector is None:
                ids = [x["memory_id"] for x in associations]
                placeholders = ",".join("?" for _ in ids)
                con.execute(
                    f"UPDATE fabric_memories SET use_count=use_count+1,last_used_at=? WHERE memory_id IN ({placeholders})",
                    [now, *ids],
                )

            confidence = round(min(0.98, sum(x["score"] for x in associations[:3]) / max(1, min(3, len(associations)))), 4) if associations else 0.0
            result = {
                "run_id": run_id,
                "goal": goal,
                "premises": premise_list,
                **({"premises_used_for_ranking":False,"premises_recorded_in_core_context":True} if context_goal is not None else {}),
                "associations": associations,
                **({"context_relevance":relevance_receipt(scope_excluded,irrelevant_excluded,len(associations))} if context_goal is not None else {}),
                **({"semantic_selection":selection} if selection is not None else {}),
                "confidence": confidence,
                "steps": [
                    "Loaded active goal and premises into working memory.",
                    f"Compared query tokens against {len(rows)} stored memories.",
                    f"Selected {len(associations)} strongest associations by "+("bounded objective content scoring." if selector is not None else "transparent overlap + importance scoring."),
                    "Forwarded the result toward evaluation; no external action was executed.",
                ],
            }
            con.execute(
                "INSERT INTO reasoning_runs VALUES(?,?,?,?,?)",
                (run_id, goal, json.dumps(premise_list), json.dumps(result, sort_keys=True), now),
            )
            self._apply_signal(con, "working_memory", "logic", 0.82, "reason", {"run_id": run_id})
            self._apply_signal(con, "knowledge", "logic", 0.72 if associations else 0.35, "retrieve", {"run_id": run_id})
            self._apply_signal(con, "logic", "evaluation", 0.68, "evaluate", {"run_id": run_id, "confidence": confidence})
            self._event(con, "REASON", source="logic", target="evaluation", strength=confidence,
                        payload={"run_id": run_id, "goal": goal, "associations": len(associations)})
        return {"ok": True, "reasoning": result, "created_at": now}

    def recheck_context_associations(self, goal, records):
        if type(records) is not list or len(records)>10:
            return False
        with self._lock, self._connect() as con:
            con.execute("BEGIN")
            for old in records:
                row=con.execute("SELECT memory_id,subject,content,tags_json,importance FROM fabric_memories WHERE memory_id=?",
                    (old["memory_id"],)).fetchone()
                if row is None:
                    return False
                current={"memory_id":row["memory_id"],"subject":row["subject"],"content":row["content"],
                    "tags":json.loads(row["tags_json"] or "[]"),"importance":row["importance"]}
                if not scope_allowed(current) or not objective_overlap(goal,current) or any(current[k]!=old.get(k) for k in current):
                    return False
        return True

    def reset_activation(self) -> dict[str, Any]:
        with self._lock, self._connect() as con:
            now = _utcnow()
            con.execute("UPDATE fabric_nodes SET activation=0, updated_at=?", (now,))
            event_id = self._event(con, "ACTIVATION_RESET", source="metacognition", target="orchestration")
        return {"ok": True, "event_id": event_id, "reset_at": now}

    def snapshot(self, *, event_limit: int = 40, memory_limit: int = 30) -> dict[str, Any]:
        event_limit = max(1, min(200, int(event_limit)))
        memory_limit = max(1, min(100, int(memory_limit)))
        with self._lock, self._connect() as con:
            nodes = []
            for row in con.execute(
                """SELECT n.*,
                          (SELECT COUNT(*) FROM fabric_edges e WHERE e.source=n.fabric_id) out_degree,
                          (SELECT COUNT(*) FROM fabric_edges e WHERE e.target=n.fabric_id) in_degree
                   FROM fabric_nodes n ORDER BY n.category,n.title"""
            ).fetchall():
                nodes.append(dict(row))
            edges = [dict(row) for row in con.execute(
                "SELECT source,target,kind,weight,uses,updated_at FROM fabric_edges ORDER BY weight DESC,uses DESC"
            ).fetchall()]
            memories = []
            for row in con.execute(
                "SELECT * FROM fabric_memories ORDER BY created_at DESC LIMIT ?", (memory_limit,)
            ).fetchall():
                item = dict(row)
                item["tags"] = json.loads(item.pop("tags_json") or "[]")
                memories.append(item)
            events = []
            for row in con.execute(
                "SELECT * FROM fabric_events ORDER BY created_at DESC LIMIT ?", (event_limit,)
            ).fetchall():
                item = dict(row)
                item["payload"] = json.loads(item.pop("payload_json") or "{}")
                events.append(item)
            totals = {
                "fabrics": len(nodes),
                "connections": len(edges),
                "memories": con.execute("SELECT COUNT(*) FROM fabric_memories").fetchone()[0],
                "reasoning_runs": con.execute("SELECT COUNT(*) FROM reasoning_runs").fetchone()[0],
                "events": con.execute("SELECT COUNT(*) FROM fabric_events").fetchone()[0],
                "active_fabrics": sum(1 for node in nodes if float(node["activation"]) >= 0.10),
            }
        return {
            "ok": True,
            "schema": SCHEMA_VERSION,
            "generated_at": _utcnow(),
            "totals": totals,
            "nodes": nodes,
            "edges": edges,
            "memories": memories,
            "events": events,
            "safety": {
                "external_actions_executed": False,
                "downstream_databases_opened": False,
                "reasoning_is_deterministic_associative_v1": True,
            },
        }
