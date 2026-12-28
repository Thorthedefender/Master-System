#!/usr/bin/env python3
"""Homeostasis + Resource Management Fabric for MSC.

Regulates from measured cognitive signals plus explicitly supplied resource or
service observations. Missing CPU/storage/network/service telemetry remains
UNKNOWN; this store never fabricates capacity data. Regulatory needs are
planning evidence only and cannot execute actions, rewrite goals, or probe the
parked connector.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from services.storage.msc_sqlite import durable_connect
from typing import Any

SCHEMA = "MSC-HOMEOSTASIS-RESOURCE-1.0"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


class HomeostasisResourceStore:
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
                CREATE TABLE IF NOT EXISTS resource_observations(
                    observation_id TEXT PRIMARY KEY, resource_id TEXT NOT NULL,
                    resource_kind TEXT NOT NULL, state_json TEXT NOT NULL,
                    source TEXT NOT NULL, confidence REAL NOT NULL,
                    observed_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_resource_latest
                    ON resource_observations(resource_id,observed_at DESC);
                CREATE TABLE IF NOT EXISTS historical_resource_observations(
                    observation_id TEXT PRIMARY KEY,
                    source_ref TEXT NOT NULL UNIQUE,
                    resource_id TEXT NOT NULL,
                    resource_kind TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    source TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    observed_at TEXT NOT NULL,
                    imported_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_historical_resource_observed
                    ON historical_resource_observations(observed_at DESC);
                CREATE TABLE IF NOT EXISTS regulatory_needs(
                    need_id TEXT PRIMARY KEY, code TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL, severity TEXT NOT NULL,
                    priority REAL NOT NULL, status TEXT NOT NULL,
                    evidence_json TEXT NOT NULL, first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_regulatory_needs
                    ON regulatory_needs(status,priority DESC,last_seen_at DESC);
                CREATE TABLE IF NOT EXISTS homeostasis_snapshots(
                    snapshot_id TEXT PRIMARY KEY, cycle_id TEXT,
                    status TEXT NOT NULL, signals_json TEXT NOT NULL,
                    resources_json TEXT NOT NULL, needs_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_homeostasis_snapshots
                    ON homeostasis_snapshots(created_at DESC);
                """
            )

    def _pulse(self, source: str, target: str, strength: float, kind: str,
               payload: dict[str, Any]) -> None:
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
        clean = {str(k)[:120]: v for k, v in list(state.items())[:100]}
        observation_id, observed_at = str(uuid.uuid4()), _now()
        confidence = _clamp(confidence)
        with self._lock, self._connect() as con:
            con.execute(
                "INSERT INTO resource_observations VALUES(?,?,?,?,?,?,?)",
                (observation_id, resource_id, resource_kind,
                 json.dumps(clean, sort_keys=True, default=str), source,
                 confidence, observed_at),
            )
        self._pulse("resource_management", "planning", max(0.35, confidence),
                    "resource-observation",
                    {"resource_id": resource_id, "resource_kind": resource_kind})
        return {"ok": True, "observation": {
            "observation_id": observation_id, "resource_id": resource_id,
            "resource_kind": resource_kind, "state": clean, "source": source,
            "confidence": confidence, "observed_at": observed_at}}

    def record_historical_resource(
        self,
        *,
        source_ref: str,
        resource_id: str,
        resource_kind: str,
        state: dict[str, Any],
        source: str,
        observed_at: str,
        confidence: float = 1.0,
    ) -> dict[str, Any]:
        """Store migration telemetry without exposing it as current resources."""
        source_ref = str(source_ref or "").strip()[:500]
        resource_id = str(resource_id or "").strip()[:200]
        resource_kind = str(resource_kind or "").strip()[:100]
        source = str(source or "").strip()[:300]
        observed_at = str(observed_at or "").strip()[:100]
        if not all((source_ref, resource_id, resource_kind, source, observed_at)):
            raise ValueError(
                "source_ref, resource_id, resource_kind, source, and observed_at are required"
            )
        if not isinstance(state, dict):
            raise ValueError("state must be an object")
        clean = {str(k)[:120]: v for k, v in list(state.items())[:100]}
        confidence = _clamp(confidence)
        imported_at = _now()
        with self._lock, self._connect() as con:
            row = con.execute(
                "SELECT * FROM historical_resource_observations WHERE source_ref=?",
                (source_ref,),
            ).fetchone()
            if row is None:
                observation_id = str(uuid.uuid4())
                con.execute(
                    """INSERT INTO historical_resource_observations
                       VALUES(?,?,?,?,?,?,?,?,?)""",
                    (
                        observation_id,
                        source_ref,
                        resource_id,
                        resource_kind,
                        json.dumps(clean, sort_keys=True, default=str),
                        source,
                        confidence,
                        observed_at,
                        imported_at,
                    ),
                )
                deduplicated = False
                row = con.execute(
                    "SELECT * FROM historical_resource_observations WHERE source_ref=?",
                    (source_ref,),
                ).fetchone()
            else:
                deduplicated = True
        item = dict(row)
        item["state"] = json.loads(item.pop("state_json") or "{}")
        return {
            "ok": True,
            "historical_observation": item,
            "deduplicated": deduplicated,
            "current_resource_state_mutated": False,
        }

    def historical_resources(self, limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(500, int(limit)))
        with self._lock, self._connect() as con:
            rows = con.execute(
                """SELECT * FROM historical_resource_observations
                   ORDER BY observed_at DESC, imported_at DESC LIMIT ?""",
                (limit,),
            ).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["state"] = json.loads(item.pop("state_json") or "{}")
            out.append(item)
        return out

    @staticmethod
    def _is_constrained(state: dict[str, Any]) -> bool:
        status = str(state.get("status") or "").lower()
        if status in {"unavailable", "offline", "blocked", "degraded",
                      "limited", "exhausted"}:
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
                """SELECT r.* FROM resource_observations r JOIN (
                     SELECT resource_id,MAX(observed_at) observed_at
                     FROM resource_observations GROUP BY resource_id
                   ) x ON r.resource_id=x.resource_id AND r.observed_at=x.observed_at
                   ORDER BY r.resource_kind,r.resource_id"""
            ).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["state"] = json.loads(item.pop("state_json") or "{}")
            item["constrained"] = self._is_constrained(item["state"])
            out.append(item)
        return out

    def _need(self, con: sqlite3.Connection, code: str, title: str,
              severity: str, priority: float, evidence: dict[str, Any]) -> dict[str, Any]:
        now, priority = _now(), _clamp(priority)
        row = con.execute("SELECT need_id,first_seen_at FROM regulatory_needs WHERE code=?", (code,)).fetchone()
        if row:
            need_id, first_seen = row["need_id"], row["first_seen_at"]
            con.execute(
                """UPDATE regulatory_needs SET title=?,severity=?,priority=?,status='open',
                   evidence_json=?,last_seen_at=? WHERE need_id=?""",
                (title[:500], severity[:40], priority,
                 json.dumps(evidence, sort_keys=True, default=str), now, need_id),
            )
        else:
            need_id, first_seen = str(uuid.uuid4()), now
            con.execute(
                "INSERT INTO regulatory_needs VALUES(?,?,?,?,?,'open',?,?,?)",
                (need_id, code[:120], title[:500], severity[:40], priority,
                 json.dumps(evidence, sort_keys=True, default=str), now, now),
            )
        return {"need_id": need_id, "code": code, "title": title,
                "severity": severity, "priority": priority, "status": "open",
                "evidence": evidence, "first_seen_at": first_seen,
                "last_seen_at": now}

    def assess(self, cycle: dict[str, Any], *, attention: dict[str, Any] | None = None,
               curiosity: dict[str, Any] | None = None,
               conflicts: dict[str, Any] | None = None) -> dict[str, Any]:
        attention = attention or {}
        curiosity = curiosity or {"items": []}
        conflicts = conflicts or {"conflicts": []}
        world_summary = (cycle.get("world_context") or {}).get("summary") or {}
        confidence = _clamp(cycle.get("confidence") or 0.0)
        load = _clamp(attention.get("load_score") or 0.0)
        unresolved = len(attention.get("unresolved") or [])
        questions = len([x for x in curiosity.get("items") or [] if x.get("status") == "open"])
        open_conflicts = [x for x in conflicts.get("conflicts") or [] if x.get("status") == "open"]
        high_conflicts = [x for x in open_conflicts if x.get("severity") == "high"]
        world_error = _clamp(world_summary.get("average_prediction_error") or 0.0)
        open_predictions = int(world_summary.get("open_predictions") or 0)
        resources = self.latest_resources()
        constrained = [x for x in resources if x["constrained"]]

        specs: list[tuple[str, str, str, float, dict[str, Any]]] = []
        if load >= 0.80:
            specs.append(("reduce_cognitive_load", "Reduce active cognitive load", "warning", load, {"load_score": load}))
        if confidence < 0.40:
            specs.append(("increase_evidence_confidence", "Acquire decision-relevant evidence", "warning", 1-confidence, {"confidence": confidence, "unresolved": unresolved, "questions": questions}))
        if high_conflicts:
            specs.append(("resolve_high_conflicts", "Resolve high-severity contradictory evidence", "high", min(1.0, .75+.08*len(high_conflicts)), {"claim_keys": [x.get("claim_key") for x in high_conflicts[:12]]}))
        elif open_conflicts:
            specs.append(("resolve_conflicts", "Resolve contradictory evidence", "warning", min(.9, .55+.06*len(open_conflicts)), {"count": len(open_conflicts)}))
        if world_error >= 0.45:
            specs.append(("calibrate_world_model", "Improve World Model calibration", "warning", world_error, {"average_prediction_error": world_error}))
        if open_predictions >= 4:
            specs.append(("close_prediction_loops", "Resolve outstanding prediction outcomes", "info", min(.8, .35+.05*open_predictions), {"open_predictions": open_predictions}))
        if constrained:
            specs.append(("respect_resource_constraints", "Adapt planning to observed resource constraints", "high", min(1.0, .65+.08*len(constrained)), {"resources": [x["resource_id"] for x in constrained]}))

        signals = {
            "confidence": confidence, "cognitive_load": load,
            "unresolved_attention": unresolved,
            "open_curiosity_questions": questions,
            "open_conflicts": len(open_conflicts),
            "high_conflicts": len(high_conflicts),
            "world_prediction_error": world_error,
            "open_predictions": open_predictions,
            "resource_observations": len(resources),
            "constrained_resources": len(constrained),
            "resource_telemetry_unknown": len(resources) == 0,
        }
        now, snapshot_id = _now(), str(uuid.uuid4())
        needs: list[dict[str, Any]] = []
        with self._lock, self._connect() as con:
            active = {x[0] for x in specs}
            for row in con.execute("SELECT need_id,code FROM regulatory_needs WHERE status='open'").fetchall():
                if row["code"] not in active:
                    con.execute("UPDATE regulatory_needs SET status='stale',last_seen_at=? WHERE need_id=?", (now, row["need_id"]))
            for spec in specs:
                needs.append(self._need(con, *spec))
            status = "blocked" if high_conflicts or constrained else (
                "needs_attention" if any(x["severity"] == "warning" for x in needs)
                else "stable")
            con.execute(
                "INSERT INTO homeostasis_snapshots VALUES(?,?,?,?,?,?,?)",
                (snapshot_id, cycle.get("cycle_id"), status,
                 json.dumps(signals, sort_keys=True),
                 json.dumps(resources, sort_keys=True, default=str),
                 json.dumps(needs, sort_keys=True, default=str), now),
            )

        if needs:
            strength = max(x["priority"] for x in needs)
            self._pulse("homeostasis", "salience", strength, "internal-need",
                        {"snapshot_id": snapshot_id, "needs": [x["code"] for x in needs]})
            self._pulse("homeostasis", "goals", strength*.8, "maintenance-goal-candidate",
                        {"snapshot_id": snapshot_id})
        if constrained:
            self._pulse("resource_management", "decision", .85, "resource-constraint",
                        {"snapshot_id": snapshot_id, "resources": [x["resource_id"] for x in constrained]})
        return {"ok": True, "schema": SCHEMA, "snapshot_id": snapshot_id,
                "cycle_id": cycle.get("cycle_id"), "status": status,
                "signals": signals, "resources": resources, "needs": needs,
                "created_at": now, "safety": {
                    "fabricated_resource_telemetry": False,
                    "automatic_execution": False,
                    "automatic_goal_mutation": False,
                    "connector_probe": False}}

    def state(self, limit: int = 30) -> dict[str, Any]:
        limit = max(1, min(100, int(limit)))
        resources = self.latest_resources()
        historical_resources = self.historical_resources(limit=limit)
        with self._lock, self._connect() as con:
            rows = con.execute(
                """SELECT * FROM regulatory_needs ORDER BY
                   CASE status WHEN 'open' THEN 0 ELSE 1 END,
                   priority DESC,last_seen_at DESC LIMIT ?""", (limit,)).fetchall()
            snapshot = con.execute("SELECT * FROM homeostasis_snapshots ORDER BY created_at DESC LIMIT 1").fetchone()
        needs = []
        for row in rows:
            item = dict(row)
            item["evidence"] = json.loads(item.pop("evidence_json") or "{}")
            needs.append(item)
        current = None
        if snapshot:
            current = dict(snapshot)
            current["signals"] = json.loads(current.pop("signals_json") or "{}")
            current["resources"] = json.loads(current.pop("resources_json") or "[]")
            current["needs"] = json.loads(current.pop("needs_json") or "[]")
        return {"ok": True, "schema": SCHEMA, "summary": {
                    "open_needs": sum(1 for x in needs if x["status"] == "open"),
                    "resources_observed": len(resources),
                    "resources_constrained": sum(1 for x in resources if x["constrained"]),
                    "resource_telemetry_unknown": len(resources) == 0,
                    "historical_resources": len(historical_resources)},
                "current": current, "needs": needs, "resources": resources,
                "historical_resources": historical_resources,
                "safety": {"fabricated_resource_telemetry": False,
                           "historical_resources_affect_current_regulation": False,
                           "automatic_execution": False,
                           "connector_probe": False}}
