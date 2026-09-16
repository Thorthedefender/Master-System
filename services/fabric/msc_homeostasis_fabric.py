#!/usr/bin/env python3
"""Homeostasis + Resource Management Fabric for MSC.

This store regulates from measured cognitive signals and explicitly supplied
resource/service observations. It never fabricates capacity telemetry when no
provider exists. Unknown CPU, storage, network, service, or time capacity stays
unknown until a trusted provider or owner records it.

Regulatory needs influence salience/planning as evidence only. This fabric does
not execute actions, probe the parked connector, or silently change goals.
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


SCHEMA = "MSC-HOMEOSTASIS-RESOURCE-1.0"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _fp(code: str) -> str:
    return hashlib.sha256(str(code).encode("utf-8")).hexdigest()


class HomeostasisResourceStore:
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
                CREATE TABLE IF NOT EXISTS resource_observations (
                    observation_id TEXT PRIMARY KEY,
                    resource_id TEXT NOT NULL,
                    resource_kind TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    source TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    observed_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_resource_latest ON resource_observations(resource_id,observed_at DESC);
                CREATE TABLE IF NOT EXISTS regulatory_needs (
                    need_id TEXT PRIMARY KEY,
                    fingerprint TEXT NOT NULL UNIQUE,
                    code TEXT NOT NULL,
                    title TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    priority REAL NOT NULL,
                    status TEXT NOT NULL,
                    evidence_json TEXT NOT NULL,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_regulatory_needs ON regulatory_needs(status,priority DESC,last_seen_at DESC);
                CREATE TABLE IF NOT EXISTS homeostasis_snapshots (
                    snapshot_id TEXT PRIMARY KEY,
                    cycle_id TEXT,
                    status TEXT NOT NULL,
                    signals_json TEXT NOT NULL,
                    resources_json TEXT NOT NULL,
                    needs_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_homeostasis_snapshots ON homeostasis_snapshots(created_at DESC);
                CREATE TABLE IF NOT EXISTS homeostasis_events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_homeostasis_events ON homeostasis_events(created_at DESC);
                """
            )

    def _pulse(self, source: str, target: str, strength: float, kind: str, payload: dict[str, Any]) -> None:
        if self.fabric is None:
            return
        try:
            self.fabric.pulse(source, target, strength=_clamp(strength), kind=kind, payload=payload)
        except (TypeError, ValueError):
            pass

    def observe_resource(self, *, resource_id: str, resource_kind: str,
                         state: dict[str, Any], source: str,
                         confidence: float = 0.8) -> dict[str, Any]:
        resource_id = str(resource_id or "").strip()[:200]
        resource_kind = str(resource_kind or "").strip()[:100]
        source = str(source or "").strip()[:300]
        if not resource_id or not resource_kind or not source:
            raise ValueError("resource_id, resource_kind, and source are required")
        if not isinstance(state, dict):
            raise ValueError("state must be an object")
        observation_id = str(uuid.uuid4())
        observed_at = _now()
        confidence = _clamp(confidence)
        clean_state = {str(k)[:120]: v for k, v in list(state.items())[:100]}
        with self._lock, self._connect() as con:
            con.execute(
                "INSERT INTO resource_observations VALUES(?,?,?,?,?,?,?)",
                (observation_id, resource_id, resource_kind, json.dumps(clean_state, sort_keys=True, default=str), source, confidence, observed_at),
            )
            con.execute(
                "INSERT INTO homeostasis_events VALUES(?,?,?,?)",
                (str(uuid.uuid4()), "RESOURCE_OBSERVED", json.dumps({"resource_id": resource_id, "resource_kind": resource_kind, "source": source}, sort_keys=True), observed_at),
            )
        self._pulse("resource_management", "planning", max(0.35, confidence), "resource-observation", {"resource_id": resource_id, "resource_kind": resource_kind})
        return {"ok": True, "observation": {"observation_id": observation_id, "resource_id": resource_id, "resource_kind": resource_kind, "state": clean_state, "source": source, "confidence": confidence, "observed_at": observed_at}}

    @staticmethod
    def _resource_constraint(row: dict[str, Any]) -> bool:
        state = row.get("state") or {}
        status = str(state.get("status") or "").lower()
        if status in {"unavailable", "offline", "blocked", "degraded", "limited", "exhausted"}:
            return True
        for key in ("available_fraction", "capacity_fraction", "remaining_fraction"):
            if key in state:
                try:
                    return float(state[key]) < 0.20
                except (TypeError, ValueError):
                    return False
        return False

    def latest_resources(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as con:
            rows = con.execute(
                """SELECT r.* FROM resource_observations r
                   JOIN (SELECT resource_id,MAX(observed_at) observed_at FROM resource_observations GROUP BY resource_id) latest
                   ON r.resource_id=latest.resource_id AND r.observed_at=latest.observed_at
                   ORDER BY r.resource_kind,r.resource_id"""
            ).fetchall()
        output = []
        for row in rows:
            item = dict(row)
            item["state"] = json.loads(item.pop("state_json") or "{}")
            item["constrained"] = self._resource_constraint(item)
            output.append(item)
        return output

    def _upsert_need(self, con: sqlite3.Connection, *, code: str, title: str,
                     severity: str, priority: float, evidence: dict[str, Any]) -> dict[str, Any]:
        fingerprint = _fp(code)
        now = _now()
        priority = _clamp(priority)
        row = con.execute("SELECT need_id FROM regulatory_needs WHERE fingerprint=?", (fingerprint,)).fetchone()
        if row:
            need_id = row["need_id"]
            con.execute(
                "UPDATE regulatory_needs SET title=?,severity=?,priority=?,status='open',evidence_json=?,last_seen_at=? WHERE need_id=?",
                (title[:500], severity[:40], priority, json.dumps(evidence, sort_keys=True, default=str), now, need_id),
            )
        else:
            need_id = str(uuid.uuid4())
            con.execute(
                "INSERT INTO regulatory_needs VALUES(?,?,?,?,?,'open',?,?,?)",
                (need_id, fingerprint, code[:120], title[:500], severity[:40], priority, json.dumps(evidence, sort_keys=True, default=str), now, now),
            )
        return {"need_id": need_id, "code": code, "title": title, "severity": severity, "priority": priority, "status": "open", "evidence": evidence, "last_seen_at": now}

    def assess(self, cycle: dict[str, Any], *, attention: dict[str, Any] | None = None,
               curiosity: dict[str, Any] | None = None,
               conflicts: dict[str, Any] | None = None) -> dict[str, Any]:
        attention = attention or {}
        curiosity = curiosity or {"items": []}
        conflicts = conflicts or {"conflicts": []}
        world = cycle.get("world_context") or {}
        world_summary = world.get("summary") or {}
        confidence = _clamp(cycle.get("confidence") or 0.0)
        load = _clamp(attention.get("load_score") or 0.0)
        unresolved = len(attention.get("unresolved") or [])
        questions = len([x for x in (curiosity.get("items") or []) if x.get("status") == "open"])
        open_conflicts = [x for x in (conflicts.get("conflicts") or []) if x.get("status") == "open"]
        high_conflicts = [x for x in open_conflicts if x.get("severity") == "high"]
        world_error = _clamp(world_summary.get("average_prediction_error") or 0.0)
        open_predictions = int(world_summary.get("open_predictions") or 0)
        resources = self.latest_resources()
        constrained_resources = [x for x in resources if x.get("constrained")]
        needs_spec: list[tuple[str, str, str, float, dict[str, Any]]] = []
        if load >= 0.80:
            needs_spec.append(("reduce_cognitive_load", "Reduce active cognitive load before adding more context", "warning", load, {"load_score": load}))
        if confidence < 0.40:
            needs_spec.append(("increase_evidence_confidence", "Acquire decision-relevant evidence before escalation", "warning", 1.0 - confidence, {"confidence": confidence, "unresolved": unresolved, "questions": questions}))
        if high_conflicts:
            needs_spec.append(("resolve_high_conflicts", "Resolve high-severity contradictory evidence", "high", min(1.0, 0.75 + 0.08 * len(high_conflicts)), {"count": len(high_conflicts), "claim_keys": [x.get("claim_key") for x in high_conflicts[:12]]}))
        elif open_conflicts:
            needs_spec.append(("resolve_conflicts", "Resolve contradictory evidence before increasing certainty", "warning", min(0.9, 0.55 + 0.06 * len(open_conflicts)), {"count": len(open_conflicts)}))
        if world_error >= 0.45:
            needs_spec.append(("calibrate_world_model", "Improve World Model calibration from observed prediction error", "warning", world_error, {"average_prediction_error": world_error}))
        if open_predictions >= 4:
            needs_spec.append(("close_prediction_loops", "Resolve outstanding prediction outcomes", "info", min(0.8, 0.35 + 0.05 * open_predictions), {"open_predictions": open_predictions}))
        if constrained_resources:
            needs_spec.append(("respect_resource_constraints", "Adapt planning to explicitly observed resource constraints", "high", min(1.0, 0.65 + 0.08 * len(constrained_resources)), {"resources": [x["resource_id"] for x in constrained_resources]}))

        signals = {
            "confidence": confidence,
            "cognitive_load": load,
            "unresolved_attention": unresolved,
            "open_curiosity_questions": questions,
            "open_conflicts": len(open_conflicts),
            "high_conflicts": len(high_conflicts),
            "world_prediction_error": world_error,
            "open_predictions": open_predictions,
            "resource_observations": len(resources),
            "constrained_resources": len(constrained_resources),
            "resource_telemetry_unknown": len(resources) == 0,
        }
        snapshot_id = str(uuid.uuid4())
        now = _now()
        needs: list[dict[str, Any]] = []
        with self._lock, self._connect() as con:
            # Needs not re-observed in this assessment become stale, never deleted.
            active_codes = {spec[0] for spec in needs_spec}
            rows = con.execute("SELECT need_id,code FROM regulatory_needs WHERE status='open'").fetchall()
            for row in rows:
                if row["code"] not in active_codes:
                    con.execute("UPDATE regulatory_needs SET status='stale',last_seen_at=? WHERE need_id=?", (now, row["need_id"]))
            for code, title, severity, priority, evidence in needs_spec:
                needs.append(self._upsert_need(con, code=code, title=title, severity=severity, priority=priority, evidence=evidence))
            status = "blocked" if high_conflicts or constrained_resources else ("needs_attention" if any(x["severity"] == "warning" for x in needs) else "stable")
            con.execute(
                "INSERT INTO homeostasis_snapshots VALUES(?,?,?,?,?,?,?)",
                (snapshot_id, cycle.get("cycle_id"), status, json.dumps(signals, sort_keys=True), json.dumps(resources, sort_keys=True, default=str), json.dumps(needs, sort_keys=True, default=str), now),
            )
            con.execute(
                "INSERT INTO homeostasis_events VALUES(?,?,?,?)",
                (str(uuid.uuid4()), "ASSESS", json.dumps({"snapshot_id": snapshot_id, "cycle_id": cycle.get("cycle_id"), "status": status, "needs": len(needs)}, sort_keys=True), now),
            )

        if needs:
            max_priority = max(x["priority"] for x in needs)
            self._pulse("homeostasis", "salience", max_priority, "internal-need", {"snapshot_id": snapshot_id, "needs": len(needs)})
            self._pulse("homeostasis", "goals", max_priority * 0.8, "maintenance-goal-candidate", {"snapshot_id": snapshot_id, "needs": [x["code"] for x in needs]})
        if constrained_resources:
            self._pulse("resource_management", "decision", 0.85, "resource-constraint", {"snapshot_id": snapshot_id, "resources": [x["resource_id"] for x in constrained_resources]})
        return {"ok": True, "schema": SCHEMA, "snapshot_id": snapshot_id, "cycle_id": cycle.get("cycle_id"), "status": status, "signals": signals, "resources": resources, "needs": needs, "created_at": now, "safety": {"fabricated_resource_telemetry": False, "automatic_execution": False, "automatic_goal_mutation": False, "connector_probe": False}}

    def state(self, limit: int = 30) -> dict[str, Any]:
        limit = max(1, min(100, int(limit)))
        resources = self.latest_resources()
        with self._lock, self._connect() as con:
            needs_rows = con.execute("SELECT * FROM regulatory_needs ORDER BY CASE status WHEN 'open' THEN 0 ELSE 1 END,priority DESC,last_seen_at DESC LIMIT ?", (limit,)).fetchall()
            snapshot = con.execute("SELECT * FROM homeostasis_snapshots ORDER BY created_at DESC LIMIT 1").fetchone()
            events = con.execute("SELECT * FROM homeostasis_events ORDER BY created_at DESC LIMIT 30").fetchall()
        needs = []
        for row in needs_rows:
            item = dict(row)
            item["evidence"] = json.loads(item.pop("evidence_json") or "{}")
            needs.append(item)
        current = None
        if snapshot:
            current = dict(snapshot)
            current["signals"] = json.loads(current.pop("signals_json") or "{}")
            current["resources"] = json.loads(current.pop("resources_json") or "[]")
            current["needs"] = json.loads(current.pop("needs_json") or "[]")
        return {"ok": True, "schema": SCHEMA, "summary": {"open_needs": sum(1 for x in needs if x["status"] == "open"), "resources_observed": len(resources), "resources_constrained": sum(1 for x in resources if x.get("constrained")), "resource_telemetry_unknown": len(resources) == 0}, "current": current, "needs": needs, "resources": resources, "events": [{**dict(row), "payload": json.loads(row["payload_json"] or "{}")} for row in events], "safety": {"fabricated_resource_telemetry": False, "automatic_execution": False, "connector_probe": False}}
