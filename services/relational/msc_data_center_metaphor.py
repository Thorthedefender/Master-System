"""CAP-246: Data-Center Model (DCM), not Durable Dyadic Choice (DC).

Source: 2026-09-17 Architecture Refinement Addendum sections 9, 14, 15.
Read bounded native runtime topology and recorded execution status, without
converting system activity into evidence or relational authorization.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

SCHEMA = "MSC-DATA-CENTER-METAPHOR-1.0"
MAX_ROWS = 200
MAPPING = {
    "BackboneHealth": "communication/system health",
    "ServiceAvailability": "available service, distinct from activation",
    "ServiceTraffic": "observed interaction traffic",
    "AuthorizationSelection": "explicit authorization / Selection (distinct authorities)",
    "DeploymentEnactment": "actual deployment / Enactment",
    "TelemetryLogging": "diagnostic information, distinct from relational state",
    "FaultAlarms": "observed faults and constraints",
    "OperatorReliability": "demonstrated follow-through, not stated intent",
    "LoadCapacity": "load / capacity constraints",
}
FIELDS = tuple(MAPPING)


def _id(value: Any, field: str) -> str:
    if (not isinstance(value, str) or not value or len(value) > 300
            or any(c.isspace() or ord(c) < 32 for c in value)):
        raise ValueError("CAP-246 invalid " + field)
    return value


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False)


def _hash(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _slot(field: str, source: Any = None) -> dict[str, Any]:
    return {"semantic": MAPPING[field], "value": None, "source": source,
            "status": "PARTIAL_NATIVE_REFERENCE" if source is not None else "UNKNOWN_NO_SCOPED_SOURCE",
            "promoted_to_evidence": False, "authorization": False}


def _inventory(con: Any, query: str, run_id: str) -> dict[str, Any]:
    rows = con.execute(query, (run_id, MAX_ROWS + 1)).fetchall()
    return {"records": [dict(row) for row in rows[:MAX_ROWS]],
            "truncated": len(rows) > MAX_ROWS, "complete_topology_verified": False}


def build_data_center_metaphor(*, relation_id: str, run_id: str | None,
                               store: Any) -> dict[str, Any]:
    relation_id = _id(relation_id, "relation_id")
    store.get_relation(relation_id)
    slots = {field: _slot(field) for field in FIELDS}
    topology = None
    if run_id is not None:
        run_id = _id(run_id, "run_id")
        # Read metadata only, from a single SQLite read transaction. Never
        # return feature output, stage details, raw evidence or receipt bodies.
        with store.connect() as con:
            con.execute("BEGIN")
            row = con.execute(
                "SELECT run_id,relation_id,local_date,mode,status,source_horizon_sequence,"
                "started_at,completed_at FROM relational_runtime_runs"
                " WHERE relation_id=? AND run_id=?", (relation_id, run_id)).fetchone()
            if row is None:
                raise ValueError("CAP-246 native run outside requested relation scope")
            run = dict(row)
            stages = _inventory(con,
                "SELECT phase,ordinal,stage,status FROM relational_stage_results"
                " WHERE run_id=? ORDER BY phase,ordinal,stage LIMIT ?", run_id)
            features = _inventory(con,
                "SELECT feature_key,owner,status FROM relational_feature_results"
                " WHERE run_id=? ORDER BY feature_key LIMIT ?", run_id)
            receipts = _inventory(con,
                "SELECT receipt_id,receipt_kind,status FROM relational_runtime_receipts"
                " WHERE run_id=? ORDER BY created_at,receipt_id LIMIT ?", run_id)
            # Receipts are independently relation-keyed: refuse contaminated
            # runs even if the offending row is outside the bounded window.
            wrong = con.execute(
                "SELECT 1 FROM relational_runtime_receipts WHERE run_id=?"
                " AND (relation_id IS NULL OR relation_id<>?) LIMIT 1",
                (run_id, relation_id)).fetchone()
            if wrong is not None:
                raise ValueError("CAP-246 cross-relation receipt")
        topology = {"run": run, "stages": stages, "features": features,
                    "receipts": receipts, "scope": "EXPLICIT_NATIVE_RUN",
                    "currentness_verified": False, "complete_topology_verified": False,
                    "native_run_status_reverified": False,
                    "historical_run_promoted_to_current": False}
        slots["BackboneHealth"] = _slot("BackboneHealth", {
            "run_id": run_id, "recorded_runtime_status": run["status"],
            "health_verified": False})
        slots["ServiceAvailability"] = _slot("ServiceAvailability", {
            "run_id": run_id, "feature_inventory": features,
            "availability_verified": False, "activation_verified": False})
        slots["TelemetryLogging"] = _slot("TelemetryLogging", {
            "run_id": run_id, "stage_inventory": stages, "receipt_inventory": receipts,
            "relational_telemetry_verified": False})
        # Explicit recorded failures remain visible as technical status only.
        # A missing failure row, a PASS, or a truncated list is not all-clear.
        faults = [{"kind": "run", "key": run_id, "status": run["status"]}]
        for item in stages["records"]:
            if str(item["status"]).upper() in {"FAIL", "FAILED", "ERROR", "BLOCKED"}:
                faults.append({"kind": "stage", "key": item["stage"], "status": item["status"]})
        for item in features["records"]:
            if str(item["status"]).upper() in {"FAIL", "FAILED", "ERROR", "BLOCKED"}:
                faults.append({"kind": "feature", "key": item["feature_key"], "status": item["status"]})
        slots["FaultAlarms"] = _slot("FaultAlarms", {
            "recorded_technical_statuses": faults, "fault_inventory_complete": False,
            "absence_of_alarm_means_clearance": False})
    return {
        "ok": True, "schema": SCHEMA, "source_capability": "CAP-246",
        "audit_unit": "LT-AUDIT-MIG-246", "relation_id": relation_id,
        "status": "BOUNDED_NATIVE_DCM_MAPPING" if topology else "UNKNOWN_NO_EXPLICIT_RUN",
        "source_contract": "2026-09-17 Architecture Refinement Addendum §§9,14,15",
        "model_name": "Data-Center Model", "model_abbreviation": "DCM",
        "durable_dyadic_choice_abbreviation": "DC", "mapping": dict(MAPPING),
        "native_topology": topology, "slots": slots,
        "packet_delivery": None, "endpoint_responsiveness": None,
        "mutual_session": None, "selection": None, "enactment": None, "consent": None,
        "high_throughput_implies_high_relational_state": False,
        "deep_telemetry_implies_deployment": False,
        "packet_delivery_implies_authorization": False,
        "availability_implies_activation": False,
        "authorization_implies_enactment": False,
        "technical_health_implies_operator_readiness": False,
        "source_project_parity_verified": False, "owner_acceptance_verified": False,
        "authority": {"output_tier": "TIER3 / MODEL-DERIVED",
                      "metaphor_is_evidence": False, "mutates_evidence": False,
                      "mutates_runtime_or_health": False, "mutates_relationship_state": False,
                      "mutates_selection_enactment_or_consent": False,
                      "executes_or_probes_services": False},
    }


def record_data_center_metaphor(*, relation_id: str, request_id: str,
                                run_id: str | None, confirm_record: bool,
                                store: Any) -> dict[str, Any]:
    relation_id = _id(relation_id, "relation_id")
    request_id = _id(request_id, "request_id")
    if run_id is not None:
        _id(run_id, "run_id")
    if confirm_record is not True:
        raise PermissionError("CAP-246 explicit derived receipt confirmation required")
    store.get_relation(relation_id)
    intent = _hash([relation_id, request_id, run_id])

    def read(row: Any, duplicate: bool) -> dict[str, Any]:
        if row is None or row["intent_sha256"] != intent:
            raise ValueError("CAP-246 request ID already bound to different inputs")
        report = json.loads(row["report_json"])
        if (_hash(report) != row["report_sha256"] or report.get("schema") != SCHEMA
                or report.get("relation_id") != relation_id):
            raise RuntimeError("CAP-246 receipt integrity failure")
        return {**report, "receipt_id": row["receipt_id"], "request_id": request_id,
                "recorded_at": row["created_at"], "report_sha256": row["report_sha256"],
                "deduplicated": duplicate, "receipt_is_current_state_proof": False}

    with store.connect() as con:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS cap246_data_center_metaphors (
              receipt_id TEXT PRIMARY KEY, relation_id TEXT NOT NULL,
              request_id TEXT NOT NULL, intent_sha256 TEXT NOT NULL,
              report_json TEXT NOT NULL, report_sha256 TEXT NOT NULL,
              created_at TEXT NOT NULL, UNIQUE(relation_id,request_id),
              FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
            );
            CREATE TRIGGER IF NOT EXISTS cap246_dcm_no_update
              BEFORE UPDATE ON cap246_data_center_metaphors
              BEGIN SELECT RAISE(ABORT,'CAP-246 append-only receipt'); END;
            CREATE TRIGGER IF NOT EXISTS cap246_dcm_no_delete
              BEFORE DELETE ON cap246_data_center_metaphors
              BEGIN SELECT RAISE(ABORT,'CAP-246 append-only receipt'); END;
        """)
        old = con.execute("SELECT * FROM cap246_data_center_metaphors WHERE relation_id=? AND request_id=?",
                          (relation_id, request_id)).fetchone()
        if old is not None:
            return read(old, True)
    report = build_data_center_metaphor(relation_id=relation_id, run_id=run_id, store=store)
    with store.connect() as con:
        con.execute("INSERT OR IGNORE INTO cap246_data_center_metaphors VALUES(?,?,?,?,?,?,?)",
                    ("cap246-" + uuid.uuid4().hex, relation_id, request_id, intent,
                     _json(report), _hash(report), datetime.now(timezone.utc).isoformat()))
        inserted = con.execute("SELECT changes()").fetchone()[0] == 1
        saved = con.execute("SELECT * FROM cap246_data_center_metaphors WHERE relation_id=? AND request_id=?",
                            (relation_id, request_id)).fetchone()
    return read(saved, not inserted)
