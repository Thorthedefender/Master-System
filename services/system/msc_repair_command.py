"""CAP-012 / CMD-013: scoped, non-executing repair-log command.

Record an explicitly reported fault with provenance *claim* and native CAP-238
local-owner triage plus CAP-240/241 regression *previews*. A declared defect
is not proof of reproduction, an approved fix, or passed regression. The
migration freeze is never cleared here. No subprocess or GitHub Action runs.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import sqlite3
import uuid
from typing import Any

from services.system.msc_local_fault_router import route_local_fault
from services.system.msc_focused_regression_runner import preview_focused_regression
from services.system.msc_cross_regression_runner import preview_cross_regression

SCHEMA = "MSC-REPAIR-COMMAND-1.0"
CAPABILITY = "CAP-012"
AUDIT_UNIT = "LT-AUDIT-MIG-012"
COMMANDS = frozenset(("repair", "create a repair log", "create repair log"))
MAX_FAULT_BYTES = 8192
MAX_REF_BYTES = 1024


def _identifier(value: Any, field: str) -> str:
    if (not isinstance(value, str) or not value or len(value) > 128
            or value != value.strip()
            or any(ch.isspace() or ord(ch) < 32 for ch in value)):
        raise ValueError("CAP-012 requires bounded " + field)
    return value


def _source(value: Any, *, name: str, maximum: int) -> str:
    if (not isinstance(value, str) or not value.strip()
            or len(value.encode("utf-8")) > maximum):
        raise ValueError("CAP-012 requires nonempty bounded " + name)
    return value


def _payload(*, subsystem: str, fault_kind: str, reproduction: str,
             defect_description: str, source_ref: str) -> dict[str, str]:
    return dict(subsystem=subsystem, fault_kind=fault_kind,
                reproduction=reproduction,
                defect_description=defect_description, source_ref=source_ref)


def _hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True,
                                     ensure_ascii=False,separators=(",",":")
                                     ).encode("utf-8")).hexdigest()


def _verified_row(row: Any) -> dict[str, Any]:
    item = dict(row)
    expected = _hash(_payload(
        subsystem=item["subsystem"],fault_kind=item["fault_kind"],
        reproduction=item["reproduction"],
        defect_description=item["defect_description"],
        source_ref=item["source_ref"],
    ))
    if (item["payload_sha256"] != expected
            or item["status"] != "PENDING_OWNER_REPAIR_TRIAGE"
            or item["source_provenance_verified"] != 0
            or item["patch_applied"] != 0 or item["tests_executed"] != 0):
        raise RuntimeError("CAP-012 persisted repair case failed integrity/readback")
    for key in ("route_summary_json","fixture_summary_json","cross_summary_json"):
        item[key[:-5]] = json.loads(item.pop(key))
    return item


def _receipt(item: dict[str, Any], *, deduplicated: bool) -> dict[str, Any]:
    route = item["route_summary"]
    return {
        "ok": True, "schema": SCHEMA,
        "source_capability": CAPABILITY, "audit_unit": AUDIT_UNIT,
        "case_id": item["case_id"], "relation_id": item["relation_id"],
        "request_id": item["request_id"],
        "case_sha256": item["payload_sha256"],
        "source_ref_sha256": hashlib.sha256(item["source_ref"].encode("utf-8")).hexdigest(),
        "logged_at": item["logged_at"], "deduplicated": deduplicated,
        "status": item["status"],
        "routing_status": route["status"],
        "local_owner": route["local_owner"],
        "owner_code_path": route["owner_code_path"],
        "suggested_next_gate": route["suggested_next_gate"],
        "safety_review_required": route["safety_review_required"],
        "manual_triage_required": route["manual_triage_required"],
        "reproduction_claim": route["reproduction_claim"],
        "reproduction_verified": False,
        "source_provenance_verified": False,
        "focused_regression": item["fixture_summary"],
        "cross_regression": item["cross_summary"],
        "source_project_parity_verified": False,
        "owner_acceptance_verified": False,
        "patch_applied": False, "fault_repaired": False,
        "tests_executed": False, "github_actions_started": False,
        "formal_eod_or_live_wall_mutated": False,
        "migration_freeze_cleared": False,
        "private_fault_text_returned": False,
        "authority": {
            "logged_case_only": True,
            "fault_is_verified_by_declaring": False,
            "fixture_pin_is_test_pass": False,
            "runs_tests_or_actions": False,
            "runs_shell_or_edits_repository": False,
            "performs_automatic_calibration": False,
            "changes_evidence_provenance_or_source": False,
            "mutates_live_or_formal_state": False,
            "mutates_consent_or_gates": False,
            "approves_fix_or_clears_migration_freeze": False,
        },
    }


def execute_repair_command(
    *, command: str, relation_id: str, request_id: str,
    subsystem: str, fault_kind: str, reproduction: str,
    defect_description: str, source_ref: str, confirm_log: bool,
    store: Any,
) -> dict[str, Any]:
    if (not isinstance(command,str) or len(command)>120
            or " ".join(command.strip().casefold().split()).rstrip(".!")
               not in COMMANDS):
        raise ValueError("unsupported CAP-012 repair command")
    relation_id = _identifier(relation_id,"relation_id")
    request_id = _identifier(request_id,"request_id")
    if type(confirm_log) is not bool or not confirm_log:
        raise PermissionError("explicit repair-log confirmation required")
    defect_description = _source(defect_description,name="defect_description",
                                 maximum=MAX_FAULT_BYTES)
    source_ref = _source(source_ref,name="source_ref",maximum=MAX_REF_BYTES)

    request = dict(subsystem=subsystem,fault_kind=fault_kind,
                   reproduction=reproduction)
    routing = route_local_fault(request)
    # CAP-238 canonicalizes allowlisted labels. Raw source is never passed
    # to classifier or used as a shell, path, or executable test name.
    details = _payload(
        subsystem=routing["subsystem"],fault_kind=routing["fault_kind"],
        reproduction=routing["reproduction_claim"],
        defect_description=defect_description,source_ref=source_ref,
    )
    digest = _hash(details)
    store.get_relation(relation_id)
    with store.connect() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS cap012_repair_cases (
                case_id TEXT PRIMARY KEY,
                relation_id TEXT NOT NULL,
                request_id TEXT NOT NULL,
                subsystem TEXT NOT NULL,
                fault_kind TEXT NOT NULL,
                reproduction TEXT NOT NULL,
                defect_description TEXT NOT NULL,
                source_ref TEXT NOT NULL,
                payload_sha256 TEXT NOT NULL,
                route_summary_json TEXT NOT NULL,
                fixture_summary_json TEXT NOT NULL,
                cross_summary_json TEXT NOT NULL,
                status TEXT NOT NULL,
                source_provenance_verified INTEGER NOT NULL DEFAULT 0,
                patch_applied INTEGER NOT NULL DEFAULT 0,
                tests_executed INTEGER NOT NULL DEFAULT 0,
                logged_at TEXT NOT NULL,
                UNIQUE(relation_id,request_id)
            )
        """)
        previous = con.execute("""
            SELECT * FROM cap012_repair_cases
            WHERE relation_id=? AND request_id=?
        """,(relation_id,request_id)).fetchone()
        if previous is not None:
            item = _verified_row(previous)
            if item["payload_sha256"] != digest:
                raise ValueError("CAP-012 request_id already bound to another repair")
            return _receipt(item,deduplicated=True)

    # Pure CAP-240/CAP-241 planning; never call execute_* runner methods.
    focused = preview_focused_regression(request)
    cross = preview_cross_regression(request)
    if (focused.get("source_capability") != "CAP-240"
            or cross.get("source_capability") != "CAP-241"
            or focused.get("subsystem") != routing["subsystem"]
            or cross.get("subsystem") != routing["subsystem"]
            or focused.get("test_process_started") is not False
            or focused.get("local_suite_passed") is not False
            or cross.get("executed_suite_count") != 0
            or cross.get("cross_regression_accepted") is not False):
        raise RuntimeError("CAP-012 regression preview is not execution-safe")
    fixture = {
        "status": focused["status"],
        "fixture_id": focused.get("fixture_id"),
        "pin_state": focused.get("fixture_pin_state"),
        "runner_state": "NOT_RUN",
        "test_passed": False,
        "owner_approval_required": True,
    }
    neighboring = {
        "status": cross["status"],
        "logical_scopes": cross.get("logical_scopes",[]),
        "unresolved_logical_scopes": cross.get("unresolved_logical_scopes",[]),
        "suite_count": cross.get("suite_count",0),
        "runner_state": "NOT_RUN",
        "regression_passed": False,
        "owner_approval_required": True,
    }
    safe_route = {
        name:routing[name] for name in
        ("status","local_owner","owner_code_path","suggested_next_gate",
         "safety_review_required","manual_triage_required","reproduction_claim")
    }
    case_id = "cap012-repair-" + uuid.uuid4().hex
    logged_at = dt.datetime.now(dt.timezone.utc).isoformat()
    with store.connect() as con:
        try:
            con.execute("""
                INSERT INTO cap012_repair_cases (
                  case_id,relation_id,request_id,subsystem,fault_kind,
                  reproduction,defect_description,source_ref,payload_sha256,
                  route_summary_json,fixture_summary_json,cross_summary_json,
                  status,source_provenance_verified,patch_applied,tests_executed,logged_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,(
                case_id,relation_id,request_id,details["subsystem"],
                details["fault_kind"],details["reproduction"],
                defect_description,source_ref,digest,
                json.dumps(safe_route,sort_keys=True),
                json.dumps(fixture,sort_keys=True),
                json.dumps(neighboring,sort_keys=True),
                "PENDING_OWNER_REPAIR_TRIAGE",0,0,0,logged_at,
            ))
        except sqlite3.IntegrityError as exc:
            raise RuntimeError("CAP-012 concurrent repair request conflict; read back before retry") from exc
        row = con.execute(
            "SELECT * FROM cap012_repair_cases WHERE case_id=?", (case_id,)
        ).fetchone()
        item = _verified_row(row)
    return _receipt(item,deduplicated=False)
