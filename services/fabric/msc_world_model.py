#!/usr/bin/env python3
"""Inspectable World Model + Prediction Fabric substrate for MSC.

The world model stores entities, explicit state, typed relationships and
predictions.  Predictions can later be resolved against observed outcomes to
produce a bounded prediction-error signal for Uncertainty, Evaluation, Reward,
Curiosity and Learning fabrics.

Simulation is counterfactual and data-only.  It never mutates the authoritative
world state unless an explicit observation is recorded separately.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from services.storage.msc_sqlite import durable_connect
from services.fabric.msc_observation_freshness import ObservationFreshness
from services.fabric import msc_temporal_context as temporal_context
from services.fabric import msc_world_subscription as subscription
from services.fabric import msc_world_reconciliation as reconciliation
from typing import Any, Iterable


SCHEMA = "MSC-WORLD-MODEL-1.0"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def _safe(value: Any, depth: int = 0) -> Any:
    if depth > 5:
        return str(value)[:500]
    if value is None or isinstance(value, (bool, int, float, str)):
        return value if not isinstance(value, str) else value[:5000]
    if isinstance(value, list):
        return [_safe(x, depth + 1) for x in value[:100]]
    if isinstance(value, dict):
        return {str(k)[:120]: _safe(v, depth + 1) for k, v in list(value.items())[:200]}
    return str(value)[:1000]


def _merge_state(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    result = dict(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _merge_state(result[key], value)
        else:
            result[key] = _safe(value)
    return result


def _prediction_error(expected: dict[str, Any], observed: dict[str, Any]) -> tuple[float, list[dict[str, Any]]]:
    details = []
    if not expected:
        return 0.0, details
    for key, exp in expected.items():
        obs = observed.get(key, None)
        if isinstance(exp, (int, float)) and not isinstance(exp, bool) and isinstance(obs, (int, float)) and not isinstance(obs, bool):
            denom = max(1.0, abs(float(exp)))
            error = min(1.0, abs(float(obs) - float(exp)) / denom)
        else:
            error = 0.0 if obs == exp else 1.0
        details.append({"field": key, "expected": exp, "observed": obs, "error": round(error, 6)})
    return round(sum(x["error"] for x in details) / len(details), 6), details


class StateRevisionConflict(RuntimeError):
    def __init__(self, expected, actual):
        super().__init__("stale_world_revision")
        self.expected, self.actual = expected, actual

    def receipt(self):
        return {"ok": False, "error": "stale_world_revision",
                "expected_revision": self.expected, "actual_revision": self.actual,
                "mutation_held": True, "grants_authority": False}


class WorldModelStore:
    def __init__(self, db_path: str | Path, fabric: Any | None = None, memory: Any | None = None):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.fabric = fabric
        self.memory = memory
        self._lock = threading.RLock()
        self._freshness = ObservationFreshness()
        self._init_db()
        with self._lock, self._connect() as con:
            self._restored_revision = self._snapshot_revision(con)

    def _connect(self) -> sqlite3.Connection:
        return durable_connect(self.db_path, timeout=10.0)

    def _init_db(self) -> None:
        with self._lock, self._connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS world_entities (
                    entity_id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    name TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    salience REAL NOT NULL,
                    source_kind TEXT,
                    source_ref TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(kind,name)
                );
                CREATE INDEX IF NOT EXISTS idx_world_entities_kind ON world_entities(kind,updated_at DESC);

                CREATE TABLE IF NOT EXISTS world_relations (
                    source_id TEXT NOT NULL,
                    predicate TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    evidence TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(source_id,predicate,target_id),
                    FOREIGN KEY(source_id) REFERENCES world_entities(entity_id),
                    FOREIGN KEY(target_id) REFERENCES world_entities(entity_id)
                );

                CREATE TABLE IF NOT EXISTS world_predictions (
                    prediction_id TEXT PRIMARY KEY,
                    subject TEXT NOT NULL,
                    expected_json TEXT NOT NULL,
                    basis_json TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    resolved_at TEXT,
                    observed_json TEXT,
                    error_score REAL,
                    error_detail_json TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_world_predictions_status ON world_predictions(status,created_at DESC);

                CREATE TABLE IF NOT EXISTS world_events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    subject_ref TEXT,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_world_events_created ON world_events(created_at DESC);
                """
            )

            # Native rows remain the authoritative snapshot repository. Revision
            # updates execute in the same SQLite transaction as their source rows.
            con.execute("""CREATE TABLE IF NOT EXISTS world_snapshot_revision (
                singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                revision INTEGER NOT NULL CHECK(revision>=0))""")
            con.execute("INSERT OR IGNORE INTO world_snapshot_revision VALUES(1,0)")
            for table in ("world_entities", "world_relations", "world_predictions", "world_events"):
                for action in ("INSERT", "UPDATE", "DELETE"):
                    con.execute(f"""CREATE TRIGGER IF NOT EXISTS revision_{table}_{action.lower()}
                        AFTER {action} ON {table} BEGIN
                        UPDATE world_snapshot_revision SET revision=revision+1 WHERE singleton=1;
                        END""")

            con.executescript(temporal_context.DDL)
            subscription.install(con)

    def reconciliation_preview(self, **kwargs):
        return reconciliation.read_preview(self.db_path, **kwargs)

    def repair_subscription_receipts(self, *, expected_cursor, candidates):
        # Native maintenance only: no public correction route or automatic repair.
        with self._lock, closing(self._connect()) as con, con:
            con.execute('BEGIN IMMEDIATE')
            return reconciliation.repair_missing_receipts(con, expected_cursor=expected_cursor, candidates=candidates)

    def subscription_status(self):
        return subscription.read_status(self.db_path)

    def advance_subscription(self, *, expected_cursor, limit=50):
        with self._lock, closing(self._connect()) as con, con:
            con.execute('BEGIN IMMEDIATE')
            return subscription.advance(con, expected_cursor=expected_cursor, limit=limit)

    @staticmethod
    def _snapshot_revision(con):
        row = con.execute("SELECT revision FROM world_snapshot_revision WHERE singleton=1").fetchone()
        if row is None or type(row[0]) is not int or row[0] < 0:
            raise RuntimeError("world_snapshot_revision_invalid")
        return row[0]

    def _begin_revision_write(self, con, expected):
        # Acquire the SQLite writer reservation BEFORE reading the token or
        # target rows. This also serializes independent store instances.
        if expected is not None and (type(expected) is not int or expected < 0):
            raise ValueError("invalid_expected_revision")
        con.execute("BEGIN IMMEDIATE")
        actual = self._snapshot_revision(con)
        if expected is not None and actual != expected:
            raise StateRevisionConflict(expected, actual)
        return actual

    @staticmethod
    def _revision_receipt(before, after, expected):
        return {"scope": "native_world_store", "before": before, "after": after,
                "expected_revision_checked": expected is not None,
                "legacy_unconditional": expected is None, "grants_authority": False}

    def revision_matches(self, expected):
        """Compare persisted revision; not an atomic grant for later writes."""
        if type(expected) is not int or expected < 0:
            return False
        with self._lock, self._connect() as con:
            return self._snapshot_revision(con) == expected

    def _pulse(self, source: str, target: str, strength: float, kind: str, payload: dict[str, Any]) -> None:
        if self.fabric is None:
            return
        try:
            self.fabric.pulse(source, target, strength=_clamp(strength), kind=kind, payload=payload)
        except (TypeError, ValueError):
            return

    def _event(self, event_type: str, subject_ref: str | None, payload: dict[str, Any]) -> str:
        event_id = str(uuid.uuid4())
        with self._lock, self._connect() as con:
            con.execute("INSERT INTO world_events VALUES(?,?,?,?,?)", (event_id, event_type, subject_ref, json.dumps(_safe(payload), sort_keys=True), _now()))
        return event_id

    @staticmethod
    def _entity(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "entity_id": row["entity_id"],
            "kind": row["kind"],
            "name": row["name"],
            "state": json.loads(row["state_json"] or "{}"),
            "confidence": float(row["confidence"]),
            "salience": float(row["salience"]),
            "source_kind": row["source_kind"],
            "source_ref": row["source_ref"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    @staticmethod
    def _prediction(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "prediction_id": row["prediction_id"],
            "subject": row["subject"],
            "expected": json.loads(row["expected_json"] or "{}"),
            "basis": json.loads(row["basis_json"] or "[]"),
            "confidence": float(row["confidence"]),
            "status": row["status"],
            "created_at": row["created_at"],
            "resolved_at": row["resolved_at"],
            "observed": json.loads(row["observed_json"] or "{}") if row["observed_json"] else None,
            "error_score": float(row["error_score"]) if row["error_score"] is not None else None,
            "error_detail": json.loads(row["error_detail_json"] or "[]") if row["error_detail_json"] else [],
        }

    def observe(
        self,
        *,
        kind: str,
        name: str,
        state: dict[str, Any],
        confidence: float = 0.8,
        salience: float = 0.5,
        source_kind: str | None = None,
        source_ref: str | None = None,
        entity_id: str | None = None,
        expected_revision: int | None = None,
        temporal: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        kind = str(kind or "entity").strip().lower()[:80]
        name = str(name or "").strip()[:240]
        if not name:
            raise ValueError("name is required")
        if not isinstance(state, dict):
            raise ValueError("state must be an object")
        confidence = _clamp(confidence)
        salience = _clamp(salience)
        now = _now()
        times = temporal_context.validate_times(temporal,now) if temporal is not None else None
        if times is not None and (type(entity_id) is not str or not 1<=len(entity_id)<=256):
            raise temporal_context.TemporalHold("explicit_entity_reference_required")
        if times is not None and (type(expected_revision) is not int or expected_revision<0):
            raise temporal_context.TemporalHold("expected_revision_required")
        with self._lock, self._connect() as con:
            before = self._begin_revision_write(con, expected_revision)
            existing = None
            if entity_id:
                existing = con.execute("SELECT * FROM world_entities WHERE entity_id=?", (str(entity_id),)).fetchone()
            if existing is None:
                existing = con.execute("SELECT * FROM world_entities WHERE kind=? AND name=?", (kind, name)).fetchone()
                if times is not None and existing is not None and entity_id is not None and existing["entity_id"]!=entity_id:
                    raise temporal_context.TemporalHold("entity_identity_mismatch")
            eid = existing["entity_id"] if existing else str(entity_id or uuid.uuid4())
            temporal_context.check_write(con,eid,times,self._entity(existing) if existing else None)
            if existing:
                if times is not None and (existing["kind"]!=kind or existing["name"]!=name):
                    raise temporal_context.TemporalHold("entity_identity_mismatch")
                merged = _safe(state) if times is not None else _merge_state(json.loads(existing["state_json"] or "{}"), _safe(state))
                con.execute(
                    """UPDATE world_entities SET state_json=?,confidence=?,salience=?,source_kind=?,source_ref=?,updated_at=?
                       WHERE entity_id=?""",
                    (json.dumps(merged, sort_keys=True), confidence, salience, source_kind, source_ref, now, eid),
                )
            else:
                con.execute(
                    "INSERT INTO world_entities VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (eid, kind, name, json.dumps(_safe(state), sort_keys=True), confidence, salience, source_kind, source_ref, now, now),
                )
            con.execute(
                "INSERT INTO world_events VALUES(?,?,?,?,?)",
                (str(uuid.uuid4()), "OBSERVE", eid, json.dumps({"kind": kind, "name": name, "state": _safe(state), "confidence": confidence}, sort_keys=True), now),
            )
            row = con.execute("SELECT * FROM world_entities WHERE entity_id=?", (eid,)).fetchone()
            if times is not None:
                temporal_context.append(con,self._entity(row),self._snapshot_revision(con),times)
            revision = self._revision_receipt(before, self._snapshot_revision(con), expected_revision)
        entity = self._entity(row)
        # A merge must not refresh fields omitted from the latest observation.
        self._freshness.record(("entity", eid), entity, complete=entity["state"] == _safe(state))
        self._pulse("sensor_fusion", "world_model", max(0.35, confidence), "world-observation", {"entity_id": eid, "kind": kind})
        if source_kind or source_ref:
            self._pulse("provenance", "world_model", max(0.3, confidence * 0.7), "world-provenance", {"entity_id": eid, "source_kind": source_kind, "source_ref": source_ref})
        return {"ok": True, "entity": self._entity(row), "revision": revision}

    def relate(self, *, source_id: str, predicate: str, target_id: str, confidence: float = 0.8, evidence: str = "", expected_revision: int | None = None) -> dict[str, Any]:
        source_id = str(source_id or "").strip()
        target_id = str(target_id or "").strip()
        predicate = str(predicate or "related_to").strip().lower().replace(" ", "_")[:100]
        if not source_id or not target_id or source_id == target_id:
            raise ValueError("source_id and target_id must be different existing entities")
        confidence = _clamp(confidence)
        now = _now()
        with self._lock, self._connect() as con:
            before = self._begin_revision_write(con, expected_revision)
            if not con.execute("SELECT 1 FROM world_entities WHERE entity_id=?", (source_id,)).fetchone():
                raise ValueError("source entity not found")
            if not con.execute("SELECT 1 FROM world_entities WHERE entity_id=?", (target_id,)).fetchone():
                raise ValueError("target entity not found")
            con.execute(
                """INSERT INTO world_relations VALUES(?,?,?,?,?,?,?)
                   ON CONFLICT(source_id,predicate,target_id) DO UPDATE SET confidence=excluded.confidence,evidence=excluded.evidence,updated_at=excluded.updated_at""",
                (source_id, predicate, target_id, confidence, str(evidence or "")[:3000], now, now),
            )
            con.execute(
                "INSERT INTO world_events VALUES(?,?,?,?,?)",
                (str(uuid.uuid4()), "RELATE", source_id, json.dumps({"predicate": predicate, "target_id": target_id, "confidence": confidence}, sort_keys=True), now),
            )
            relation = dict(con.execute("SELECT * FROM world_relations WHERE source_id=? AND predicate=? AND target_id=?",
                                        (source_id, predicate, target_id)).fetchone())
            revision = self._revision_receipt(before, self._snapshot_revision(con), expected_revision)
        self._freshness.record(("relation", source_id, predicate, target_id), relation)
        self._pulse("relational_memory", "world_model", max(0.3, confidence), "world-relation", {"source_id": source_id, "predicate": predicate, "target_id": target_id})
        return {"ok": True, "source_id": source_id, "predicate": predicate, "target_id": target_id, "confidence": confidence, "revision": revision}

    def simulate(self, *, changes: Iterable[dict[str, Any]], assumptions: Iterable[str] = ()) -> dict[str, Any]:
        changes = list(changes or [])[:50]
        assumptions = [str(x).strip()[:1000] for x in assumptions if str(x).strip()][:32]
        with self._lock, self._connect() as con:
            rows = con.execute("SELECT * FROM world_entities ORDER BY salience DESC,updated_at DESC LIMIT 300").fetchall()
            rels = [dict(r) for r in con.execute("SELECT * FROM world_relations ORDER BY confidence DESC LIMIT 600").fetchall()]
        entities = {row["entity_id"]: self._entity(row) for row in rows}
        changed = []
        for item in changes:
            if not isinstance(item, dict):
                continue
            eid = str(item.get("entity_id") or "")
            patch = item.get("state") or {}
            if eid not in entities or not isinstance(patch, dict):
                continue
            before = dict(entities[eid]["state"])
            entities[eid]["state"] = _merge_state(before, patch)
            changed.append({"entity_id": eid, "before": before, "after": entities[eid]["state"]})

        impacts = []
        changed_ids = {x["entity_id"] for x in changed}
        for rel in rels:
            if rel["target_id"] not in changed_ids:
                continue
            target = entities.get(rel["target_id"])
            source = entities.get(rel["source_id"])
            if not target or not source:
                continue
            if rel["predicate"] in {"depends_on", "requires", "uses"}:
                unhealthy = target["state"].get("healthy") is False or target["state"].get("available") is False or target["state"].get("online") is False
                if unhealthy:
                    source["state"] = _merge_state(source["state"], {"dependency_degraded": True})
                    impacts.append({"entity_id": source["entity_id"], "because": rel["target_id"], "predicate": rel["predicate"], "derived": {"dependency_degraded": True}})

        simulation_id = str(uuid.uuid4())
        self._event("SIMULATE", simulation_id, {"changes": changed, "assumptions": assumptions, "impacts": impacts})
        self._pulse("world_model", "counterfactual", 0.72, "world-simulate", {"simulation_id": simulation_id, "changes": len(changed)})
        self._pulse("counterfactual", "simulation", 0.70, "world-scenario", {"simulation_id": simulation_id, "impacts": len(impacts)})
        return {
            "ok": True,
            "simulation_id": simulation_id,
            "authoritative_mutation": False,
            "changes": changed,
            "derived_impacts": impacts,
            "assumptions": assumptions,
            "entities": list(entities.values()),
        }

    def predict(self, *, subject: str, expected: dict[str, Any], basis: Iterable[str] = (), confidence: float = 0.6, expected_revision: int | None = None) -> dict[str, Any]:
        subject = str(subject or "").strip()[:500]
        if not subject:
            raise ValueError("subject is required")
        if not isinstance(expected, dict) or not expected:
            raise ValueError("expected must be a non-empty object")
        basis = [str(x).strip()[:300] for x in basis if str(x).strip()][:64]
        confidence = _clamp(confidence)
        prediction_id = str(uuid.uuid4())
        now = _now()
        with self._lock, self._connect() as con:
            before = self._begin_revision_write(con, expected_revision)
            con.execute(
                "INSERT INTO world_predictions VALUES(?,?,?,?,?,'open',?,NULL,NULL,NULL,NULL)",
                (prediction_id, subject, json.dumps(_safe(expected), sort_keys=True), json.dumps(basis), confidence, now),
            )
            con.execute(
                "INSERT INTO world_events VALUES(?,?,?,?,?)",
                (str(uuid.uuid4()), "PREDICT", prediction_id, json.dumps({"subject": subject, "expected": _safe(expected), "confidence": confidence}, sort_keys=True), now),
            )
            row = con.execute("SELECT * FROM world_predictions WHERE prediction_id=?", (prediction_id,)).fetchone()
            revision = self._revision_receipt(before, self._snapshot_revision(con), expected_revision)
        self._pulse("world_model", "prediction", max(0.35, confidence), "world-predict", {"prediction_id": prediction_id, "subject": subject})
        return {"ok": True, "prediction": self._prediction(row), "revision": revision}

    def resolve_prediction(self, *, prediction_id: str, observed: dict[str, Any], notes: str = "", expected_revision: int | None = None) -> dict[str, Any]:
        prediction_id = str(prediction_id or "").strip()
        if not isinstance(observed, dict):
            raise ValueError("observed must be an object")
        with self._lock, self._connect() as con:
            before = self._begin_revision_write(con, expected_revision)
            row = con.execute("SELECT * FROM world_predictions WHERE prediction_id=?", (prediction_id,)).fetchone()
            if not row:
                raise ValueError("prediction not found")
            if row["status"] == "resolved":
                return {"ok": True, "prediction": self._prediction(row), "already_resolved": True, "revision": self._revision_receipt(before, before, expected_revision)}
            expected = json.loads(row["expected_json"] or "{}")
            error, detail = _prediction_error(expected, _safe(observed))
            now = _now()
            con.execute(
                """UPDATE world_predictions SET status='resolved',resolved_at=?,observed_json=?,error_score=?,error_detail_json=?
                   WHERE prediction_id=?""",
                (now, json.dumps(_safe(observed), sort_keys=True), error, json.dumps(detail, sort_keys=True), prediction_id),
            )
            con.execute(
                "INSERT INTO world_events VALUES(?,?,?,?,?)",
                (str(uuid.uuid4()), "PREDICTION_RESOLVED", prediction_id, json.dumps({"error": error, "detail": detail, "notes": str(notes)[:3000]}, sort_keys=True), now),
            )
            updated = con.execute("SELECT * FROM world_predictions WHERE prediction_id=?", (prediction_id,)).fetchone()

            revision = self._revision_receipt(before, self._snapshot_revision(con), expected_revision)
        accuracy = 1.0 - error
        self._pulse("prediction", "uncertainty", max(0.12, error), "prediction-error", {"prediction_id": prediction_id, "error": error})
        self._pulse("evaluation", "reward", max(0.15, accuracy), "prediction-accuracy", {"prediction_id": prediction_id, "accuracy": accuracy})
        self._pulse("reward", "learning", max(0.25, error, accuracy * 0.5), "prediction-learning", {"prediction_id": prediction_id, "error": error})
        if error >= 0.45:
            self._pulse("uncertainty", "curiosity", error, "prediction-surprise", {"prediction_id": prediction_id, "error": error})
        memory_id = None
        if self.memory is not None:
            mem = self.memory.encode(
                kind="episodic",
                subject=f"Prediction outcome: {updated['subject'][:180]}",
                content=f"Expected: {json.dumps(expected, sort_keys=True)}. Observed: {json.dumps(_safe(observed), sort_keys=True)}. Prediction error: {error:.3f}. {str(notes or '').strip()}",
                tags=["prediction", "prediction-error", "world-model", "surprise" if error >= 0.45 else "calibrated"],
                importance=min(0.95, 0.55 + error * 0.35),
                confidence=0.95,
                source_kind="prediction-resolution",
                source_ref=prediction_id,
            )["memory"]
            memory_id = mem["memory_id"]
        return {"ok": True, "prediction": self._prediction(updated), "accuracy": round(accuracy, 6), "learned_memory_id": memory_id, "revision": revision}

    def temporal_as_of(self, *, entity_id, effective_as_of, known_revision):
        """Internal read-only historical projection, not an execution input."""
        if type(entity_id) is not str or not 1<=len(entity_id)<=256:
            raise temporal_context.TemporalHold("invalid_entity_reference")
        with self._lock, closing(sqlite3.connect(self.db_path.resolve().as_uri()+'?mode=ro',uri=True,timeout=1.0)) as con, con:
            con.row_factory=sqlite3.Row
            con.execute("BEGIN")
            if type(known_revision) is not int or not 0<=known_revision<=self._snapshot_revision(con):
                raise temporal_context.TemporalHold("invalid_known_revision")
            return temporal_context.resolve_as_of(con,entity_id,effective_as_of,known_revision)

    def targeted_entities(self, entity_ids):
        """Bounded exact-ID read snapshot for an already authorized caller.
        No global salience selection, writes, or freshness promotion.
        """
        if (type(entity_ids) is not list or not 1<=len(entity_ids)<=10
            or any(type(k) is not str or not k or len(k)>256 for k in entity_ids)
            or len(set(entity_ids))!=len(entity_ids)):
            raise ValueError("world_target_inventory_invalid")
        with self._lock, closing(sqlite3.connect(self.db_path.resolve().as_uri()+'?mode=ro',uri=True,timeout=1.0)) as con, con:
            con.row_factory=sqlite3.Row
            con.execute("BEGIN")
            revision=self._snapshot_revision(con)
            entities=[]
            for key in sorted(entity_ids):
                size=con.execute("SELECT length(CAST(state_json AS BLOB)) FROM world_entities WHERE entity_id=?",(key,)).fetchone()
                if size is None:
                    continue
                if size[0] is None or size[0]>262144:
                    raise ValueError("world_target_state_budget")
                row=con.execute("SELECT * FROM world_entities WHERE entity_id=?",(key,)).fetchone()
                entity=self._entity(row)
                entity["temporal"]=temporal_context.current_receipt(con,entity,_now())
                entity["freshness"]=self._freshness.classify(("entity",key),entity,entity["kind"])
                if not entity["temporal"]["current_context_eligible"]:
                    entity["freshness"]["current_evidence_eligible"]=False
                    entity["freshness"]["refresh_required"]=True
                entities.append(entity)
        return {"snapshot":{"revision":revision,"atomic_within_world_store":True,"cross_store_atomic":False},"entities":entities}

    def state(self, *, limit: int = 50) -> dict[str, Any]:
        limit = max(1, min(200, int(limit)))
        # No journal-mode change, database creation or schema initialization on reads.
        with self._lock, closing(sqlite3.connect(self.db_path.resolve().as_uri() + '?mode=ro', uri=True, timeout=1.0)) as con, con:
            con.row_factory = sqlite3.Row
            # Explicit read transaction pins the revision and all projections.
            con.execute("BEGIN")
            revision = self._snapshot_revision(con)
            entities = [self._entity(r) for r in con.execute("SELECT * FROM world_entities ORDER BY salience DESC,updated_at DESC,entity_id LIMIT ?", (limit,)).fetchall()]
            temporal_receipts = {e["entity_id"]:temporal_context.current_receipt(con,e,_now()) for e in entities}
            relations = [dict(r) for r in con.execute("SELECT * FROM world_relations ORDER BY confidence DESC,updated_at DESC,source_id,predicate,target_id LIMIT ?", (limit,)).fetchall()]
            predictions = [self._prediction(r) for r in con.execute("SELECT * FROM world_predictions ORDER BY created_at DESC,prediction_id LIMIT ?", (limit,)).fetchall()]
            events = [{**dict(r), "payload": json.loads(r["payload_json"] or "{}")} for r in con.execute("SELECT * FROM world_events ORDER BY created_at DESC,event_id LIMIT ?", (limit,)).fetchall()]
            total_entities = con.execute("SELECT COUNT(*) n FROM world_entities").fetchone()["n"]
            total_relations = con.execute("SELECT COUNT(*) n FROM world_relations").fetchone()["n"]
            open_predictions = con.execute("SELECT COUNT(*) n FROM world_predictions WHERE status='open'").fetchone()["n"]
            resolved_predictions = con.execute("SELECT COUNT(*) n FROM world_predictions WHERE status='resolved'").fetchone()["n"]
            avg_error = con.execute("SELECT AVG(error_score) v FROM world_predictions WHERE status='resolved'").fetchone()["v"]
        for entity in entities:
            entity["freshness"] = self._freshness.classify(("entity", entity["entity_id"]), entity, entity["kind"])
            entity["temporal"] = temporal_receipts[entity["entity_id"]]
            if not entity["temporal"]["current_context_eligible"]:
                entity["freshness"]["current_evidence_eligible"] = False
                entity["freshness"]["refresh_required"] = True
        for relation in relations:
            relation["freshness"] = self._freshness.classify(
                ("relation", relation["source_id"], relation["predicate"], relation["target_id"]),
                relation, "relationship")
        return {
            "ok": True,
            "schema": SCHEMA,
            "snapshot": {"schema": "MSC-WORLD-SNAPSHOT-1.0", "revision": revision,
                         "restored_revision": self._restored_revision,
                         "restored_evidence_is_current": False, "freshness_verified": False,
                         "bounded_row_limit": limit, "atomic_within_world_store": True,
                         "cross_store_atomic": False},
            "summary": {
                "entities": int(total_entities),
                "relations": int(total_relations),
                "open_predictions": int(open_predictions),
                "resolved_predictions": int(resolved_predictions),
                "average_prediction_error": round(float(avg_error or 0.0), 6),
            },
            "entities": entities,
            "relations": relations,
            "predictions": predictions,
            "events": events,
            "safety": {
                "simulation_mutates_authoritative_state": False,
                "prediction_executes_actions": False,
                "external_execution": False,
                "connector_mutation": False,
            },
        }
