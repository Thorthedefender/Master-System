"""CAP-244: house diagnostic metaphor, downstream of native authority.

CO-057/058: structure inspection is not moving back in. The labels are
presentation mappings, never evidence, partner selection or authorization.
No new wall, gate, reliability or decision computation is performed.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import uuid
from typing import Any

from services.relational.msc_relationship_wall_panel import build_relationship_wall_panel
from services.relational.msc_boundary_gate_panel import build_boundary_gate_panel

SCHEMA = "MSC-HOUSE-DIAGNOSTIC-METAPHOR-1.0"
MAX_ROWS = 100


def _identifier(value: Any, field: str) -> str:
    if (not isinstance(value, str) or not value or len(value) > 128
            or value != value.strip()
            or any(c.isspace() or ord(c) < 32 for c in value)):
        raise ValueError("CAP-244 bounded " + field + " required")
    return value


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False)


def _hash(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _slot(field: str, label: str, owner: str, source: dict[str, Any]) -> dict[str, Any]:
    return {
        "component": field, "house_label": label, "native_authority": owner,
        "source": source, "health_or_safety_verdict": None,
        "promoted_to_evidence": False, "diagnostic_is_authorization": False,
    }


def build_house_diagnostic(*, relation_id: str, reliability_evaluation_id: str | None,
                           store: Any, reliability: Any) -> dict[str, Any]:
    relation_id = _identifier(relation_id, "relation_id")
    if reliability_evaluation_id is not None:
        reliability_evaluation_id = _identifier(reliability_evaluation_id, "reliability_evaluation_id")
    store.get_relation(relation_id)
    state = store.state(relation_id=relation_id, limit=MAX_ROWS)
    wall = build_relationship_wall_panel(relation_id=relation_id, relational_state=state)
    gates = build_boundary_gate_panel(relation_id=relation_id, relational_state=state)
    # Each panel already checks scoped input and preserves unknown authority.
    for report, cap in ((wall, "CAP-221"), (gates, "CAP-222")):
        if (report.get("source_capability") != cap
                or report.get("relation_id") != relation_id
                or report.get("authority", {}).get("read_only") is not True):
            raise RuntimeError("CAP-244 incompatible native panel")
        if any(slot.get("value") is not None
               or slot.get("promoted_to_evidence") is not False
               or slot.get("completeness_verified") is not False
               for slot in report["slots"]):
            raise RuntimeError("CAP-244 unexpected authority promotion")
    # Map availability, not the opaque wall/active gate payloads.
    wall_slots = {s["field_id"]: {
        "status":s["status"], "source_present":s["source_present"],
        "record_count":s["record_count"], "inventory_complete":False,
    } for s in wall["slots"]}
    gate_slot = gates["slots"][0]
    if gate_slot["record_count"] is not None and gate_slot["record_count"] > MAX_ROWS:
        raise RuntimeError("CAP-244 unbounded gate inventory")
    rel = {"status":"UNKNOWN_NO_EXPLICIT_RELIABILITY_RECEIPT",
           "evaluation_id":None,"receipt_integrity_verified":False,
           "result_state":None,"horizon_kind":None,
           "operator_readiness_verified":False}
    if reliability_evaluation_id is not None:
        # Scope-check before invoking the native read-only verifier (which
        # takes an ID without a relation). Preserve original horizon/status.
        with store.connect() as con:
            row = con.execute(
                "SELECT evaluation_id,relation_id,horizon_kind,result_state,status,"
                "source_manifest_sha256 FROM implementation_reliability_evaluations"
                " WHERE relation_id=? AND evaluation_id=?",
                (relation_id,reliability_evaluation_id),
            ).fetchone()
        if row is None:
            raise ValueError("CAP-244 reliability receipt unavailable in relation scope")
        row = dict(row)
        check = reliability.verify_evaluation(reliability_evaluation_id)
        valid = (isinstance(check,dict) and check.get("ok") is True
                 and check.get("schema") == "MSC-IMPLEMENTATION-RELIABILITY-1.0"
                 and check.get("evaluation_id") == reliability_evaluation_id
                 and check.get("authority_law") == "AUTH-014"
                 and row["horizon_kind"] in ("CURRENT","HISTORICAL"))
        rel = {
            "status":"NATIVE_CONTEXT_RECEIPT_VERIFIED" if valid else "UNKNOWN_RECEIPT_UNVERIFIED",
            "evaluation_id":reliability_evaluation_id,
            "receipt_integrity_verified":valid,
            "result_state":row["result_state"] if valid else None,
            "native_receipt_status":row["status"] if valid else None,
            "horizon_kind":row["horizon_kind"] if valid else None,
            "source_manifest_sha256":row["source_manifest_sha256"] if valid else None,
            "operator_readiness_verified":False,
            "historical_signal_promoted_to_current":False,
        }
    # The detailed house equivalences were not recovered verbatim. These
    # labels are explicit adapter choices and not a reconstructed source formula.
    return {
        "ok":True,"schema":SCHEMA,"source_capability":"CAP-244",
        "audit_unit":"LT-AUDIT-MIG-244","relation_id":relation_id,
        "status":"BOUNDED_HOUSE_DIAGNOSTIC_SOURCE_MAPPING",
        "source_rules":["CO-057","CO-058"],
        "mapping_class":"ADAPTER_LABELS_NOT_VERBATIM_SOURCE_EQUIVALENCES",
        "structural_inspection":[
            _slot("foundation_and_structure","Foundation / structure","Relationship State",
                  {"native_panel":"CAP-221","wall_inventory":wall_slots,
                   "wall_values_verified":False,"currentness_verified":False}),
            _slot("wiring_and_routing","Wiring / routing","Runtime / Historian",
                  {"status":"UNKNOWN_NO_SCOPED_TOPOLOGY_RECEIPT","value":None}),
            _slot("gates_and_safety","Gates / safety conditions","Boundary / Consent",
                  {"native_panel":"CAP-222","status":gate_slot["status"],
                   "bounded_active_gate_count":gate_slot["record_count"],
                   "effective_gate_state_verified":False,
                   "consent_verified":False,"inventory_complete":False}),
        ],
        "operator_inspection":_slot("operator_reliability","Operator reliability",
                                     "Context/Manual/ReliabilityModel",rel),
        "structural_inspection_is_operator_readiness":False,
        "house_inspection_is_moving_back_in":False,
        "reliability_is_partner_selection":False,
        "partner_selection":None,"enactment":None,"consent":None,
        "inspection_complete":False,"source_project_parity_verified":False,
        "owner_acceptance_verified":False,
        "authority":{"output_tier":"TIER3 / MODEL-DERIVED",
                     "metaphor_is_evidence":False,
                     "mutates_source_evidence":False,"mutates_wall":False,
                     "mutates_gate_or_consent":False,"mutates_calibration":False,
                     "makes_partner_selection_or_enactment_decision":False,
                     "runs_growth_or_replay":False},
    }


def record_house_diagnostic(*, relation_id: str, request_id: str,
                            reliability_evaluation_id: str | None,
                            confirm_record: bool, store: Any, reliability: Any) -> dict[str, Any]:
    relation_id = _identifier(relation_id,"relation_id")
    request_id = _identifier(request_id,"request_id")
    if reliability_evaluation_id is not None:
        reliability_evaluation_id = _identifier(reliability_evaluation_id,"reliability_evaluation_id")
    if type(confirm_record) is not bool or not confirm_record:
        raise PermissionError("CAP-244 explicit derived receipt confirmation required")
    store.get_relation(relation_id)
    intent = _hash({"relation_id":relation_id,"request_id":request_id,
                    "reliability_evaluation_id":reliability_evaluation_id})
    def read(row: Any, duplicate: bool) -> dict[str, Any]:
        if row["intent_sha256"] != intent:
            raise ValueError("CAP-244 request already bound to another source")
        payload = json.loads(row["report_json"])
        if (_hash(payload) != row["report_sha256"] or payload.get("relation_id") != relation_id
                or payload.get("schema") != SCHEMA):
            raise RuntimeError("CAP-244 receipt integrity failure")
        return {**payload,"receipt_id":row["receipt_id"],
                "request_id":request_id,"recorded_at":row["created_at"],
                "report_sha256":row["report_sha256"],"deduplicated":duplicate,
                "receipt_is_fresh_diagnostic":False if duplicate else True,
                "receipt_is_current_state_proof":False}
    with store.connect() as con:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS cap244_house_diagnostics (
                receipt_id TEXT PRIMARY KEY,relation_id TEXT NOT NULL,
                request_id TEXT NOT NULL,intent_sha256 TEXT NOT NULL,
                report_json TEXT NOT NULL,report_sha256 TEXT NOT NULL,
                created_at TEXT NOT NULL,UNIQUE(relation_id,request_id),
                FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
            );
            CREATE TRIGGER IF NOT EXISTS cap244_house_no_update
                BEFORE UPDATE ON cap244_house_diagnostics
                BEGIN SELECT RAISE(ABORT,'CAP-244 append-only receipt'); END;
            CREATE TRIGGER IF NOT EXISTS cap244_house_no_delete
                BEFORE DELETE ON cap244_house_diagnostics
                BEGIN SELECT RAISE(ABORT,'CAP-244 append-only receipt'); END;
        """)
        old=con.execute("SELECT * FROM cap244_house_diagnostics WHERE relation_id=? AND request_id=?",
                        (relation_id,request_id)).fetchone()
        if old is not None:
            return read(old,True)
    report=build_house_diagnostic(relation_id=relation_id,
        reliability_evaluation_id=reliability_evaluation_id,store=store,reliability=reliability)
    with store.connect() as con:
        con.execute("INSERT OR IGNORE INTO cap244_house_diagnostics VALUES(?,?,?,?,?,?,?)",
                    ("cap244-"+uuid.uuid4().hex,relation_id,request_id,intent,
                     _json(report),_hash(report),dt.datetime.now(dt.timezone.utc).isoformat()))
        inserted=con.execute("SELECT changes()").fetchone()[0]==1
        saved=con.execute("SELECT * FROM cap244_house_diagnostics WHERE relation_id=? AND request_id=?",
                          (relation_id,request_id)).fetchone()
    return read(saved,not inserted)
