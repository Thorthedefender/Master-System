#!/usr/bin/env python3
"""Persistent Conflict Resolution Fabric for MSC.

This fabric detects incompatible structured claims inside a cognitive cycle and
keeps the disagreement explicit. It never chooses a winner automatically,
mutates World Model state, rewrites Memory Fabric, or executes an action.
Resolution records are owner/reviewer adjudications only.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from services.storage.msc_sqlite import durable_connect
from services.fabric.msc_source_authority import source_descriptor, candidate_identity, review_order, authority_report
from services.fabric import msc_conflict_review as review_policy
from typing import Any


SCHEMA = "MSC-CONFLICT-RESOLUTION-1.0"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _canon(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _fingerprint(key: str, values: list[Any]) -> str:
    material = key + "|" + "|".join(sorted({_canon(v) for v in values}))
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


class ConflictResolutionStore:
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
                CREATE TABLE IF NOT EXISTS cognitive_conflicts (
                    conflict_id TEXT PRIMARY KEY,
                    fingerprint TEXT NOT NULL UNIQUE,
                    cycle_id TEXT NOT NULL,
                    claim_key TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    status TEXT NOT NULL,
                    candidates_json TEXT NOT NULL,
                    resolution_json TEXT,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_conflicts_status ON cognitive_conflicts(status,severity,last_seen_at DESC);
                CREATE TABLE IF NOT EXISTS conflict_events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    conflict_id TEXT,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_conflict_events ON conflict_events(created_at DESC);
                """
            )

    def _pulse(self, strength: float, payload: dict[str, Any]) -> None:
        if self.fabric is None:
            return
        strength = max(0.0, min(1.0, float(strength)))
        try:
            self.fabric.pulse("logic", "conflict_resolution", strength=strength, kind="claim-conflict", payload=payload)
            self.fabric.pulse("conflict_resolution", "decision", strength=max(0.35, strength * 0.8), kind="arbitration-needed", payload=payload)
        except (TypeError, ValueError):
            pass

    @staticmethod
    def _severity(key: str) -> str:
        lowered = key.lower()
        if any(token in lowered for token in ("execute", "approval", "risk", "safety", "permission", "authorization")):
            return "high"
        return "warning"

    @staticmethod
    def _claim(claims: dict[str, list[dict[str, Any]]], key: str, value: Any,
               source: str, confidence: float | None = None, *, lane="legacy_unknown", identity=None) -> None:
        key = str(key or "").strip()[:240]
        if not key:
            return
        claims.setdefault(key, []).append({
            "value": value,
            "source": str(source)[:300],
            "authority": source_descriptor(lane, identity if identity is not None else source),
            "confidence": None if confidence is None else max(0.0, min(1.0, float(confidence))),
        })

    def _extract_claims(self, cycle: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
        claims: dict[str, list[dict[str, Any]]] = {}
        for key, value in (cycle.get("observations") or {}).items():
            self._claim(claims, key, value, "observation", None, lane="reported_observation", identity="cycle_input")

        for declaration in (cycle.get("evidence") or {}).get("declarations", []):
            self._claim(claims, declaration["key"], declaration["value"], "runtime", None,
                        lane="runtime_declaration", identity="native_cycle")

        for row in (cycle.get("logic") or {}).get("trace") or []:
            rule = str(row.get("name") or row.get("rule_id") or "logic-rule")
            for key, value in (row.get("proposed", row.get("derived")) or {}).items():
                self._claim(claims, key, value, f"logic:{rule}", None,
                            lane="rule_hypothesis", identity=row.get("rule_id") or rule)

        world = cycle.get("world_context") or {}
        entities = world.get("relevant_entities") or []
        # Unqualified aliases are safe only when one world entity is in focus;
        # otherwise entity-local fields such as `status` are not comparable.
        single = len(entities) == 1
        for entity in entities:
            name = str(entity.get("name") or entity.get("entity_id") or "entity")
            confidence = float(entity.get("confidence") or 0.0)
            for key, value in (entity.get("state") or {}).items():
                self._claim(claims, f"{name}.{key}", value, f"world:{name}", confidence,
                            lane="world_receipt" if (entity.get("freshness") or {}).get("current_evidence_eligible") is True else "legacy_unknown",
                            identity=entity.get("entity_id") or name)
                if single:
                    self._claim(claims, key, value, f"world:{name}", confidence,
                                lane="world_receipt" if (entity.get("freshness") or {}).get("current_evidence_eligible") is True else "legacy_unknown",
                                identity=entity.get("entity_id") or name)
        return claims

    def analyze(self, cycle: dict[str, Any]) -> dict[str, Any]:
        cycle_id = str(cycle.get("cycle_id") or "").strip()
        if not cycle_id:
            raise ValueError("cycle_id is required")
        graph=cycle.get("contradiction_graph")
        if graph is not None:
            if graph.get("schema")!="MSC-COGNITIVE-CONTRADICTION-GRAPH-1.0" or graph.get("scan_complete_for_projection") is not True:
                raise ValueError("invalid_native_contradiction_graph")
            claims={row["claim_key"]:row["candidates"] for row in graph["disagreements"]}
            if len(claims)!=graph["count"]:
                raise ValueError("contradiction_address_collision")
        else:
            claims = self._extract_claims(cycle)
        detected: list[dict[str, Any]] = []
        now = _now()
        with self._lock, self._connect() as con:
            for key, candidates in claims.items():
                distinct = {_canon(item["value"]) for item in candidates}
                if len(distinct) < 2:
                    continue
                unique = review_order(candidates)
                # Native runs never inherit another cycle\'s candidates/resolution.
                from services.system.msc_master_runtime_context import current_context
                try:
                    run=current_context()
                except ValueError:
                    run=None
                fp = _fingerprint(json.dumps([run.run_id,key]) if run is not None else key, [item["value"] for item in unique])
                row = con.execute("SELECT * FROM cognitive_conflicts WHERE fingerprint=?", (fp,)).fetchone()
                severity = self._severity(key)
                if row:
                    conflict_id = row["conflict_id"]
                    previous = json.loads(row["candidates_json"] or "[]")
                    changed = {candidate_identity(x) for x in unique} - {candidate_identity(x) for x in previous}
                    unique = review_order([*unique, *previous])
                    reopen = row["status"] == "resolved" and (bool(changed) or row["cycle_id"]!=cycle_id or
                        review_policy.snapshot(conflict_id,cycle_id,key,unique)!=
                        (json.loads(row["resolution_json"] or "{}")).get("snapshot_sha256"))
                    con.execute(
                        "UPDATE cognitive_conflicts SET cycle_id=?,severity=?,candidates_json=?,last_seen_at=?,status=?,resolution_json=? WHERE conflict_id=?",
                        (cycle_id, severity, json.dumps(unique, sort_keys=True, default=str), now,
                         "open" if reopen else row["status"], None if reopen else row["resolution_json"], conflict_id),
                    )
                else:
                    conflict_id = str(uuid.uuid4())
                    con.execute(
                        "INSERT INTO cognitive_conflicts VALUES(?,?,?,?,?,'open',?,NULL,?,?)",
                        (conflict_id, fp, cycle_id, key, severity, json.dumps(unique, sort_keys=True, default=str), now, now),
                    )
                con.execute(
                    "INSERT INTO conflict_events VALUES(?,?,?,?,?)",
                    (str(uuid.uuid4()), "DETECTED", conflict_id, json.dumps({"cycle_id": cycle_id, "claim_key": key, "candidate_count": len(unique)}, sort_keys=True), now),
                )
                detected.append(self.get(conflict_id, con=con))

        if detected:
            high = sum(1 for x in detected if x["severity"] == "high")
            self._pulse(min(0.95, 0.6 + 0.08 * len(detected) + 0.1 * high), {"cycle_id": cycle_id, "conflicts": len(detected), "high": high})
        return {"ok": True, "cycle_id": cycle_id, "count": len(detected), "conflicts": detected}

    def resolve(self, conflict_id, *, selected_value=None, notes="", review=None, headers=None):
        # No legacy value-only mutation; authenticate inside the native store.
        grant=review_policy.authorize(headers or {})
        if type(review) is not dict or conflict_id!=review.get("conflict_id"):
            raise ValueError("invalid_conflict_review")
        now=_now()
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row=con.execute("SELECT * FROM cognitive_conflicts WHERE conflict_id=?",(conflict_id,)).fetchone()
            if row is None:
                raise PermissionError("conflict_review_scope_denied")
            candidates=json.loads(row["candidates_json"])
            resolution=review_policy.review(row,candidates,review,grant)
            resolution["resolved_at"]=now
            resolution["correction_receipt_sha256"]=review_policy.sha(resolution)
            updated=con.execute("UPDATE cognitive_conflicts SET status='resolved',resolution_json=?,last_seen_at=? WHERE conflict_id=? AND status='open'",
                                (json.dumps(resolution,sort_keys=True),now,conflict_id))
            if updated.rowcount!=1:
                raise ValueError("conflict_review_not_open")
            con.execute("INSERT INTO conflict_events VALUES(?,?,?,?,?)",(str(uuid.uuid4()),"RESOLVED",conflict_id,json.dumps(resolution,sort_keys=True),now))
            return {"ok":True,"conflict":self.get(conflict_id,con=con)}

    def get(self, conflict_id: str, *, con: sqlite3.Connection | None = None) -> dict[str, Any] | None:
        own = con is None
        connection = con or self._connect()
        try:
            row = connection.execute("SELECT * FROM cognitive_conflicts WHERE conflict_id=?", (conflict_id,)).fetchone()
            if not row:
                return None
            item = dict(row)
            item["candidates"] = review_order(json.loads(item.pop("candidates_json") or "[]"))
            item["authority_review"] = authority_report(item["candidates"])
            item["review_snapshot_sha256"]=review_policy.snapshot(item["conflict_id"],item["cycle_id"],item["claim_key"],item["candidates"])
            item["review_candidates"]=[{"candidate_sha256":review_policy.sha(c),"candidate":c} for c in item["candidates"]]
            item["review_grant_required"]=True
            raw_resolution = item.pop("resolution_json")
            item["resolution"] = json.loads(raw_resolution) if raw_resolution else None
            receipt=item["resolution"]
            valid_review=(type(receipt) is dict and receipt.get("schema")==review_policy.SCHEMA
                          and receipt.get("snapshot_sha256")==item["review_snapshot_sha256"]
                          and receipt.get("correction_receipt_sha256")==review_policy.sha({k:v for k,v in receipt.items() if k!="correction_receipt_sha256"}))
            item["review_status"]="attested_receipt_integrity_matches" if item["status"]=="resolved" and valid_review else ("legacy_or_invalid_resolution_unverified" if item["status"]=="resolved" else "unresolved")
            item["source_truth_verified"]=False
            return item
        finally:
            if own:
                connection.close()

    def state(self, limit: int = 50) -> dict[str, Any]:
        limit = max(1, min(200, int(limit)))
        with self._lock, self._connect() as con:
            rows = con.execute("SELECT conflict_id FROM cognitive_conflicts ORDER BY CASE status WHEN 'open' THEN 0 ELSE 1 END,CASE severity WHEN 'high' THEN 0 ELSE 1 END,last_seen_at DESC LIMIT ?", (limit,)).fetchall()
            open_count = con.execute("SELECT COUNT(*) n FROM cognitive_conflicts WHERE status='open'").fetchone()["n"]
            high_count = con.execute("SELECT COUNT(*) n FROM cognitive_conflicts WHERE status='open' AND severity='high'").fetchone()["n"]
            resolved_count = con.execute("SELECT COUNT(*) n FROM cognitive_conflicts WHERE status='resolved'").fetchone()["n"]
            events = con.execute("SELECT * FROM conflict_events ORDER BY created_at DESC LIMIT 30").fetchall()
            items = [self.get(row["conflict_id"], con=con) for row in rows]
        return {
            "ok": True,
            "schema": SCHEMA,
            "summary": {"open": int(open_count), "high": int(high_count), "resolved": int(resolved_count)},
            "conflicts": items,
            "events": [{**dict(row), "payload": json.loads(row["payload_json"] or "{}")} for row in events],
            "safety": {
                "automatic_winner_selection": False,
                "world_model_mutation": False,
                "memory_rewrite": False,
                "external_execution": False,
                "connector_mutation": False
            }
        }
