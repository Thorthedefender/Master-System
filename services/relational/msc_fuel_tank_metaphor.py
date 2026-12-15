"""CAP-245: bounded presentation of native floor/live/vapor records.

Source: 2026-09-17 Architecture Refinement Addendum, sections 2, 3, 14, 15.
A tank label does not establish selection, authorization, or state promotion.
"""
from __future__ import annotations

import hashlib
import json
import math
import uuid
from datetime import datetime, timezone
from typing import Any

SCHEMA = "MSC-FUEL-TANK-METAPHOR-1.0"
VAPOR_SCHEMA = "MSC-VAPOR-FIELD-1.0"
VAPOR_KEYS = ("presence", "density", "persistence", "coherence",
              "reach_depth", "valence", "source_diversity")
MAPPING = {
    "settled_sediment_liquid": "Structural FloorLevel",
    "live_liquid": "LiveValue",
    "vapor_fumes": "VaporField / detectable telemetry",
    "tank_geometry": "Historically demonstrated topology",
    "valves": "Selection / gates (distinct authorities)",
    "leaks_resistance": "Modifiers / impedance",
    "tank_lid": "Verified construction frontier",
    "new_tank_level": "Genuine topology expansion",
}


def _id(value: Any, field: str) -> str:
    if (not isinstance(value, str) or not value or len(value) > 300
            or any(c.isspace() or ord(c) < 32 for c in value)):
        raise ValueError("CAP-245 invalid " + field)
    return value


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False)


def _hash(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _numeric(value: Any) -> Any:
    if type(value) in (int, float) and math.isfinite(value):
        return value
    return None


def _slot(value: Any, source: Any, status: str) -> dict[str, Any]:
    return {"value": value, "source": source, "status": status,
            "promoted_to_evidence": False, "authorization": False}


def build_fuel_tank_metaphor(*, relation_id: str, node_key: str,
                             coordinate_key: str, snapshot_id: str | None,
                             vapor_evaluation_id: str | None, store: Any,
                             vapor: Any) -> dict[str, Any]:
    relation_id = _id(relation_id, "relation_id")
    node_key = _id(node_key, "node_key")
    coordinate_key = _id(coordinate_key, "coordinate_key")
    store.get_relation(relation_id)
    floor = _slot(None, None, "UNKNOWN_NO_EXPLICIT_SNAPSHOT")
    live = _slot(None, None, "UNKNOWN_NO_EXPLICIT_SNAPSHOT")
    confidence = _slot(None, None, "UNKNOWN_NO_EXPLICIT_SNAPSHOT")
    if snapshot_id is not None:
        snapshot_id = _id(snapshot_id, "snapshot_id")
        snap = store.get_snapshot(snapshot_id)
        if snap.get("relation_id") != relation_id or snap.get("snapshot_id") != snapshot_id:
            raise ValueError("CAP-245 snapshot outside requested scope")
        coords = [c for c in snap.get("coordinates", [])
                  if c.get("node_key") == node_key and c.get("coordinate_key") == coordinate_key]
        if len(coords) > 1:
            raise ValueError("CAP-245 conflicting snapshot coordinates")
        coordinate = coords[0] if coords else {}
        # Never treat an archived or migrated snapshot as proof of current state.
        # A snapshot is an as-of reference, even when its original kind was live.
        with store.connect() as con:
            migration = con.execute(
                "SELECT state_role,usable_as_current_seed FROM relational_migration_wall_snapshots"
                " WHERE relation_id=? AND snapshot_id=?",
                (relation_id, snapshot_id),
            ).fetchone()
        source = {
            "snapshot_id": snapshot_id, "as_of_time": snap.get("as_of_time"),
            "snapshot_kind": snap.get("snapshot_kind"),
            "model_epoch": snap.get("model_epoch"),
            "measurement_architecture": snap.get("measurement_architecture"),
            "source_type": coordinate.get("source_type"),
            "observability": coordinate.get("observability"),
            "migration_role": migration["state_role"] if migration is not None else None,
            "currentness_verified": False,
        }
        def recorded(field: str) -> dict[str, Any]:
            value = _numeric(coordinate.get(field))
            return _slot(value, {**source, "field": field},
                         "PERSISTED_AS_OF_VALUE" if value is not None else "UNKNOWN_NO_EXPLICIT_VALUE")
        floor = recorded("floor_value")
        live = recorded("live_value")
        confidence = recorded("floor_confidence")
    vapor_slot = _slot(None, None, "UNKNOWN_NO_EXPLICIT_VAPOR_RECEIPT")
    if vapor_evaluation_id is not None:
        vapor_evaluation_id = _id(vapor_evaluation_id, "vapor_evaluation_id")
        query = ("SELECT evaluation_id,relation_id,domain_key,horizon_kind,"
                 "vapor_field_json,status,source_manifest_sha256,evaluation_fingerprint"
                 " FROM vapor_field_evaluations WHERE relation_id=? AND evaluation_id=?")
        with store.connect() as con:
            row = con.execute(query, (relation_id, vapor_evaluation_id)).fetchone()
        if row is None or row["domain_key"] != node_key:
            raise ValueError("CAP-245 vapor receipt outside relation/domain scope")
        row = dict(row)
        verified = vapor.verify_evaluation(vapor_evaluation_id)
        with store.connect() as con:
            check = con.execute(query, (relation_id, vapor_evaluation_id)).fetchone()
        if (check is None or dict(check) != row or not isinstance(verified, dict)
                or verified.get("ok") is not True or verified.get("schema") != VAPOR_SCHEMA
                or verified.get("evaluation_id") != vapor_evaluation_id
                or verified.get("source_manifest_sha256") != row["source_manifest_sha256"]
                or verified.get("evaluation_fingerprint") != row["evaluation_fingerprint"]
                or row["horizon_kind"] not in ("current", "historical")):
            raise ValueError("CAP-245 native vapor receipt verification failed")
        field = json.loads(row["vapor_field_json"])
        if field is not None and (not isinstance(field, dict) or set(field) != set(VAPOR_KEYS)):
            raise ValueError("CAP-245 incompatible native vapor field")
        source = {"evaluation_id": vapor_evaluation_id, "domain_key": row["domain_key"],
                  "horizon_kind": row["horizon_kind"], "native_status": row["status"],
                  "source_manifest_sha256": row["source_manifest_sha256"],
                  "receipt_integrity_verified": True, "currentness_verified": False}
        vapor_slot = _slot(field, source, "VERIFIED_NATIVE_VAPOR_FIELD" if field is not None
                           else "UNKNOWN_NO_EXPLICIT_VAPOR_FIELD")
    return {
        "ok": True, "schema": SCHEMA, "source_capability": "CAP-245",
        "audit_unit": "LT-AUDIT-MIG-245", "relation_id": relation_id,
        "node_key": node_key, "coordinate_key": coordinate_key,
        "status": "BOUNDED_AS_OF_TANK_MAPPING",
        "mapping": dict(MAPPING),
        "source_contract": "2026-09-17 Architecture Refinement Addendum §§2,3,14,15",
        "settled_sediment_liquid": floor, "live_liquid": live, "vapor_fumes": vapor_slot,
        "floor_confidence": confidence,
        "settlement_density": _slot(None, None, "UNKNOWN_NO_SCOPED_DENSITY_RECEIPT"),
        "other_components": {key: _slot(None, None, "UNKNOWN_NO_SCOPED_NATIVE_RECEIPT")
                             for key in ("tank_geometry", "valves", "leaks_resistance",
                                         "tank_lid", "new_tank_level")},
        "common_horizon_verified": False,
        "floor_live_trace_ordering_asserted": False,
        "missing_measurement_means_no_traffic": False,
        "vapor_density_implies_selection": False,
        "single_spike_promotes_floor": False,
        "selection": None, "enactment": None, "consent": None,
        "source_project_parity_verified": False, "owner_acceptance_verified": False,
        "authority": {"output_tier": "TIER3 / MODEL-DERIVED", "metaphor_is_evidence": False,
                      "mutates_evidence": False, "mutates_floor_or_wall": False,
                      "mutates_selection_enactment_or_consent": False,
                      "mutates_calibration_or_frontier": False},
    }


def record_fuel_tank_metaphor(*, relation_id: str, request_id: str, node_key: str,
                              coordinate_key: str, snapshot_id: str | None,
                              vapor_evaluation_id: str | None, confirm_record: bool,
                              store: Any, vapor: Any) -> dict[str, Any]:
    relation_id = _id(relation_id, "relation_id")
    request_id = _id(request_id, "request_id")
    node_key = _id(node_key, "node_key")
    coordinate_key = _id(coordinate_key, "coordinate_key")
    if snapshot_id is not None:
        _id(snapshot_id, "snapshot_id")
    if vapor_evaluation_id is not None:
        _id(vapor_evaluation_id, "vapor_evaluation_id")
    if confirm_record is not True:
        raise PermissionError("CAP-245 explicit receipt confirmation required")
    store.get_relation(relation_id)
    intent = _hash([relation_id, request_id, node_key, coordinate_key,
                    snapshot_id, vapor_evaluation_id])

    def read(row: Any, duplicate: bool) -> dict[str, Any]:
        if row is None or row["intent_sha256"] != intent:
            raise ValueError("CAP-245 request ID already bound to different inputs")
        report = json.loads(row["report_json"])
        if (_hash(report) != row["report_sha256"] or report.get("schema") != SCHEMA
                or report.get("relation_id") != relation_id):
            raise RuntimeError("CAP-245 receipt integrity failure")
        return {**report, "receipt_id": row["receipt_id"], "request_id": request_id,
                "recorded_at": row["created_at"], "report_sha256": row["report_sha256"],
                "deduplicated": duplicate, "receipt_is_current_state_proof": False}

    with store.connect() as con:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS cap245_tank_metaphors (
              receipt_id TEXT PRIMARY KEY, relation_id TEXT NOT NULL,
              request_id TEXT NOT NULL, intent_sha256 TEXT NOT NULL,
              report_json TEXT NOT NULL, report_sha256 TEXT NOT NULL,
              created_at TEXT NOT NULL, UNIQUE(relation_id,request_id),
              FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
            );
            CREATE TRIGGER IF NOT EXISTS cap245_tank_no_update
              BEFORE UPDATE ON cap245_tank_metaphors
              BEGIN SELECT RAISE(ABORT,'CAP-245 append-only receipt'); END;
            CREATE TRIGGER IF NOT EXISTS cap245_tank_no_delete
              BEFORE DELETE ON cap245_tank_metaphors
              BEGIN SELECT RAISE(ABORT,'CAP-245 append-only receipt'); END;
        """)
        old = con.execute("SELECT * FROM cap245_tank_metaphors WHERE relation_id=? AND request_id=?",
                          (relation_id, request_id)).fetchone()
        if old is not None:
            return read(old, True)
    report = build_fuel_tank_metaphor(
        relation_id=relation_id, node_key=node_key, coordinate_key=coordinate_key,
        snapshot_id=snapshot_id, vapor_evaluation_id=vapor_evaluation_id,
        store=store, vapor=vapor)
    with store.connect() as con:
        con.execute("INSERT OR IGNORE INTO cap245_tank_metaphors VALUES(?,?,?,?,?,?,?)",
                    ("cap245-" + uuid.uuid4().hex, relation_id, request_id, intent,
                     _json(report), _hash(report), datetime.now(timezone.utc).isoformat()))
        inserted = con.execute("SELECT changes()").fetchone()[0] == 1
        saved = con.execute("SELECT * FROM cap245_tank_metaphors WHERE relation_id=? AND request_id=?",
                            (relation_id, request_id)).fetchone()
    return read(saved, not inserted)
