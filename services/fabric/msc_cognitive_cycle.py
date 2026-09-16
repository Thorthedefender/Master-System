#!/usr/bin/env python3
"""Bounded cognitive-cycle orchestration for MSC.

The cycle coordinates the cognitive fabrics into an inspectable loop. It
produces candidate reasoning/planning state only. It does not call external
executors, mutate the connector, or bypass approval boundaries.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from services.fabric.msc_cognitive_fabric import CognitiveFabricStore
from services.fabric.msc_logic_rules import LogicRuleStore


SCHEMA = "MSC-COGNITIVE-CYCLE-1.2"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_scalar(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, list):
        return [_safe_scalar(x) for x in value[:64]]
    if isinstance(value, dict):
        return {str(k)[:100]: _safe_scalar(v) for k, v in list(value.items())[:100]}
    return str(value)[:2000]


class CognitiveCycleEngine:
    def __init__(self, db_path: str | Path, fabric: CognitiveFabricStore, logic: LogicRuleStore, memory: Any | None = None):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.fabric = fabric
        self.logic = logic
        self.memory = memory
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
                CREATE TABLE IF NOT EXISTS cognitive_cycles (
                    cycle_id TEXT PRIMARY KEY,
                    goal TEXT NOT NULL,
                    observations_json TEXT NOT NULL,
                    constraints_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS cognitive_feedback (
                    feedback_id TEXT PRIMARY KEY,
                    cycle_id TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    score REAL NOT NULL,
                    notes TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_cycles_created ON cognitive_cycles(created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_feedback_cycle ON cognitive_feedback(cycle_id, created_at DESC);
                """
            )

    @staticmethod
    def _observation_facts(observations: dict[str, Any]) -> dict[str, Any]:
        return {str(k).strip()[:120]: _safe_scalar(v) for k, v in list(observations.items())[:200] if str(k).strip()}

    def _phase(self, trace: list[dict[str, Any]], name: str, source: str, target: str,
               strength: float, detail: str) -> None:
        signal = self.fabric.pulse(source, target, strength=strength, kind=f"cycle:{name}", payload={"detail": detail})
        trace.append({"phase": name, "source": source, "target": target, "strength": strength,
                      "detail": detail, "event_id": signal["event_id"]})

    def run(self, *, goal: str, observations: dict[str, Any] | None = None,
            constraints: list[str] | None = None) -> dict[str, Any]:
        goal = str(goal or "").strip()
        if not goal:
            raise ValueError("goal is required")
        if len(goal) > 4000:
            raise ValueError("goal exceeds 4000 characters")
        observations = observations or {}
        if not isinstance(observations, dict):
            raise ValueError("observations must be an object")
        constraints = constraints or []
        if not isinstance(constraints, list):
            raise ValueError("constraints must be a list")
        constraints = [str(x).strip()[:1000] for x in constraints if str(x).strip()][:32]
        observations = self._observation_facts(observations)

        cycle_id = str(uuid.uuid4())
        trace: list[dict[str, Any]] = []
        self._phase(trace, "perception", "sensory", "sensor_fusion", 0.74, "Normalized heterogeneous observations into shared evidence.")
        self._phase(trace, "attention", "sensor_fusion", "attention", 0.80, "Moved fused evidence into the attention lane.")
        self._phase(trace, "working_memory", "attention", "working_memory", 0.84, "Loaded goal, observations and constraints into working context.")
        self._phase(trace, "retrieval", "working_memory", "retrieval", 0.82, "Requested relevant semantic, episodic, procedural, relational and provenance memory.")

        premises = [*constraints]
        premises.extend(f"{key}={value}" for key, value in observations.items())
        recall_query = "\n".join([goal, *premises])
        memory_recall = {"ok": True, "items": [], "count": 0, "retrieval_confidence": 0.0}
        if self.memory is not None:
            memory_recall = self.memory.recall(
                query=recall_query,
                kinds=["semantic", "episodic", "procedural", "relational", "provenance"],
                limit=10,
                touch=True,
            )
        self._phase(
            trace,
            "recall",
            "retrieval",
            "working_memory",
            0.76,
            f"Returned {memory_recall.get('count', 0)} differentiated Memory Fabric records into active context.",
        )

        associative = self.fabric.reason(goal=goal, premises=premises, limit=10)
        reasoning = associative["reasoning"]
        associative_matches = len(reasoning.get("associations") or [])
        differentiated_matches = int(memory_recall.get("count") or 0)
        memory_matches = associative_matches + differentiated_matches
        associative_confidence = float(reasoning.get("confidence") or 0.0)
        recall_confidence = float(memory_recall.get("retrieval_confidence") or 0.0)
        if differentiated_matches:
            confidence = associative_confidence * 0.55 + recall_confidence * 0.45
        else:
            confidence = associative_confidence

        facts = {
            "goal": goal,
            "memory_matches": memory_matches,
            "differentiated_memory_matches": differentiated_matches,
            "associative_memory_matches": associative_matches,
            "confidence": confidence,
            "requires_human_approval": True,
            "may_execute": False,
            **observations,
        }
        logical = self.logic.evaluate(facts)
        derived = logical["facts"]
        self._phase(trace, "logic", "working_memory", "logic", 0.86, f"Evaluated {logical['fired_rules']} matching data rules over active facts.")
        self._phase(trace, "causal", "logic", "causal_reasoning", 0.68, "Separated candidate cause/effect structure from simple association.")
        self._phase(trace, "world_model", "causal_reasoning", "world_model", 0.67, "Updated the candidate state model used for consequence reasoning.")
        self._phase(trace, "prediction", "world_model", "prediction", 0.72, "Produced an explicit expectation lane for likely next states.")
        self._phase(trace, "simulation", "prediction", "simulation", 0.74, "Forwarded predictions into non-executing scenario simulation.")
        self._phase(trace, "uncertainty", "logic", "uncertainty", 0.66, "Carried confidence and missing-evidence signals into arbitration.")

        risks = []
        risk = str(derived.get("risk_level") or "unknown").lower()
        if risk in {"high", "critical"}:
            risks.append(f"Observed risk level is {risk}.")
        if derived.get("needs_more_evidence"):
            risks.append("Logic Fabric requested more evidence because confidence is low.")
        if not memory_matches:
            risks.append("No related durable memory was retrieved for this goal.")

        plan = [
            "Maintain the goal, provenance and relevant observations in working memory.",
            "Use retrieved memory and rule-derived facts as evidence, not as unquestioned truth.",
            "Compare predicted and counterfactual consequences before selecting a candidate plan.",
        ]
        if differentiated_matches:
            plan.append(f"Preserve provenance for {differentiated_matches} differentiated memory record(s) used during recall.")
        if derived.get("needs_more_evidence"):
            plan.append("Collect additional evidence before elevating the candidate action.")
        if derived.get("requires_human_approval", True):
            plan.append("Hold any external action behind the owner/approval gate.")
        plan.append("Record outcome feedback so Evaluation, Reward and Learning can adapt future retrieval and associations.")

        self._phase(trace, "planning", "simulation", "planning", 0.70, f"Built {len(plan)} candidate planning steps.")
        self._phase(trace, "decision", "planning", "decision", 0.70, "Arbitrated candidate plan state using goal, evidence, uncertainty and constraints.")
        self._phase(trace, "safety", "decision", "safety", 0.94, "Applied the explicit non-execution and owner-approval boundary.")
        self._phase(trace, "evaluation", "safety", "evaluation", 0.64, "Prepared confidence, risks and candidate plan for outcome comparison.")
        self._phase(trace, "reward", "evaluation", "reward", 0.50, "Opened the value/reward lane; real reinforcement waits for observed outcome feedback.")
        self._phase(trace, "learning", "reward", "learning", 0.52, "Prepared the learning lane without claiming success before feedback.")
        self._phase(trace, "consolidation", "learning", "consolidation", 0.48, "Prepared memory consolidation; durable cycle learning waits for an outcome signal.")

        result = {
            "schema": SCHEMA,
            "cycle_id": cycle_id,
            "goal": goal,
            "observations": observations,
            "constraints": constraints,
            "memory_recall": memory_recall,
            "associative_reasoning": reasoning,
            "logic": logical,
            "candidate_plan": plan,
            "risks": risks,
            "confidence": confidence,
            "trace": trace,
            "action": {
                "status": "candidate_only",
                "requires_human_approval": bool(derived.get("requires_human_approval", True)),
                "may_execute": False,
                "external_execution_performed": False,
            },
            "feedback_expected": True,
        }
        now = _now()
        with self._lock, self._connect() as con:
            con.execute(
                "INSERT INTO cognitive_cycles VALUES(?,?,?,?,?,?)",
                (cycle_id, goal, json.dumps(observations, sort_keys=True), json.dumps(constraints), json.dumps(result, sort_keys=True), now),
            )
        return {"ok": True, "cycle": result, "created_at": now}

    def feedback(self, *, cycle_id: str, outcome: str, score: float, notes: str = "") -> dict[str, Any]:
        cycle_id = str(cycle_id or "").strip()
        outcome = str(outcome or "").strip()[:240]
        if not cycle_id:
            raise ValueError("cycle_id is required")
        if not outcome:
            raise ValueError("outcome is required")
        score = max(-1.0, min(1.0, float(score)))
        notes = str(notes or "").strip()[:5000]
        with self._lock, self._connect() as con:
            row = con.execute("SELECT goal,result_json FROM cognitive_cycles WHERE cycle_id=?", (cycle_id,)).fetchone()
            if not row:
                raise ValueError("cycle not found")
            feedback_id = str(uuid.uuid4())
            now = _now()
            con.execute("INSERT INTO cognitive_feedback VALUES(?,?,?,?,?,?)", (feedback_id, cycle_id, outcome, score, notes, now))

        importance = min(0.95, 0.45 + abs(score) * 0.45)
        learned = self.fabric.learn(
            subject=f"Cycle outcome: {row['goal'][:180]}",
            content=f"Outcome: {outcome}. Feedback score: {score:+.2f}. {notes}".strip(),
            tags=["cycle-feedback", "evaluation", "reward", "outcome", "positive" if score >= 0 else "negative"],
            importance=importance,
        )
        memory_v2_id = None
        if self.memory is not None:
            encoded = self.memory.encode(
                kind="episodic",
                subject=f"Cycle outcome: {row['goal'][:180]}",
                content=f"Outcome: {outcome}. Feedback score: {score:+.2f}. {notes}".strip(),
                tags=["cycle-feedback", "evaluation", "reward", "outcome", "positive" if score >= 0 else "negative"],
                importance=importance,
                confidence=min(0.98, 0.70 + abs(score) * 0.25),
                source_kind="cognitive-cycle-feedback",
                source_ref=cycle_id,
            )["memory"]
            memory_v2_id = encoded["memory_id"]
        signal_strength = min(0.95, 0.55 + abs(score) * 0.35)
        self.fabric.pulse("evaluation", "reward", strength=signal_strength, kind="outcome-value",
                          payload={"cycle_id": cycle_id, "feedback_id": feedback_id, "score": score})
        self.fabric.pulse("reward", "learning", strength=signal_strength, kind="reinforcement",
                          payload={"cycle_id": cycle_id, "feedback_id": feedback_id, "score": score})
        self.fabric.pulse("learning", "consolidation", strength=importance, kind="consolidate-feedback",
                          payload={"cycle_id": cycle_id, "memory_id": memory_v2_id or learned["memory"]["memory_id"]})
        self.fabric.pulse("consolidation", "semantic_memory", strength=importance, kind="store-feedback",
                          payload={"cycle_id": cycle_id, "memory_id": memory_v2_id or learned["memory"]["memory_id"]})
        return {
            "ok": True,
            "feedback_id": feedback_id,
            "cycle_id": cycle_id,
            "score": score,
            "learned_memory_id": learned["memory"]["memory_id"],
            "memory_v2_id": memory_v2_id,
            "created_at": now,
        }

    def recent(self, limit: int = 20) -> list[dict[str, Any]]:
        limit = max(1, min(100, int(limit)))
        with self._lock, self._connect() as con:
            rows = con.execute("SELECT * FROM cognitive_cycles ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
            output = []
            for row in rows:
                result = json.loads(row["result_json"])
                output.append({
                    "cycle_id": row["cycle_id"], "goal": row["goal"], "created_at": row["created_at"],
                    "confidence": result.get("confidence", 0), "risks": result.get("risks", []),
                    "memory_recall": result.get("memory_recall", {}),
                    "action": result.get("action", {}), "trace": result.get("trace", []),
                })
            return output

    def state(self) -> dict[str, Any]:
        with self._lock, self._connect() as con:
            cycles = con.execute("SELECT COUNT(*) FROM cognitive_cycles").fetchone()[0]
            feedback = con.execute("SELECT COUNT(*) FROM cognitive_feedback").fetchone()[0]
        memory_summary = None
        if self.memory is not None:
            memory_summary = self.memory.state(limit=8).get("summary")
        return {
            "ok": True,
            "schema": SCHEMA,
            "summary": {"cycles": cycles, "feedback": feedback, "memory_v2": memory_summary},
            "recent": self.recent(20),
            "safety": {"external_execution": False, "connector_mutation": False, "approval_bypass": False},
        }
