"""CAP-001: exact Growth Engine V2 command bound to native MSC runtime.

The relational runtime, never this adapter, owns boot, analytics, persistence,
writeback, receipts, and verification. Private source parity is not asserted.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

SCHEMA = "MSC-GROWTH-ENGINE-V2-COMMAND-1.0"
COMMAND = "Run Growth Engine V2."
MODE = "growth_engine_v2_explicit_command"
LOCAL_ZONE = ZoneInfo("America/Chicago")


def execute_growth_engine_v2_command(
    *, command: str, relation_id: str, runtime: Any,
    operator_acknowledged: bool = False, now: datetime | None = None,
) -> dict[str, Any]:
    """Explicit execution; aliases, client dates and overrides are forbidden."""
    if not isinstance(command, str) or command.strip() != COMMAND:
        raise ValueError("unsupported Growth Engine V2 command")
    if type(operator_acknowledged) is not bool or not operator_acknowledged:
        raise PermissionError("explicit operator execution acknowledgement required")
    if (not isinstance(relation_id, str) or not relation_id
            or len(relation_id) > 128 or relation_id != relation_id.strip()
            or any(ch.isspace() or ord(ch) < 32 for ch in relation_id)):
        raise ValueError("valid explicit relation_id required")
    clock = now if now is not None else datetime.now(LOCAL_ZONE)
    if not isinstance(clock, datetime) or clock.tzinfo is None or clock.utcoffset() is None:
        raise ValueError("timezone-aware clock required")
    local_date = clock.astimezone(LOCAL_ZONE).date().isoformat()
    result = runtime.cold_start(
        relation_id,
        local_date=local_date,
        mode=MODE,
        metadata={
            "command": COMMAND,
            "source_capability": "CAP-001",
            "audit_unit": "LT-AUDIT-MIG-001",
            "operator_acknowledged": True,
            "owner_authentication_independently_verified": False,
            "date_source": "America/Chicago",
        },
    )
    if not isinstance(result, dict) or not isinstance(result.get("run"), dict):
        raise RuntimeError("native runtime did not return a run receipt")
    run = result["run"]
    verification = result.get("verification")
    consistency = isinstance(verification, dict) and verification.get("ok") is True
    passed = (
        result.get("ok") is True and run.get("status") == "PASS"
        and bool(run.get("boot_receipt_id"))
        and bool(run.get("writeback_receipt_id"))
        and consistency and bool(run.get("run_id"))
        and run.get("local_date") == local_date
        and run.get("relation_id") == relation_id
    )
    return {
        "schema": SCHEMA, "command": COMMAND,
        "source_capability": "CAP-001", "audit_unit": "LT-AUDIT-MIG-001",
        "ok": passed, "status": "PASS" if passed else "NATIVE_RESULT_UNVERIFIED",
        "native_run_status": run.get("status"), "relation_id": relation_id,
        "local_date": local_date, "run_id": run.get("run_id"),
        "boot_receipt_id": run.get("boot_receipt_id"),
        "writeback_receipt_id": run.get("writeback_receipt_id"),
        "native_consistency_verified": consistency,
        "source_project_semantic_parity_verified": False,
        "owner_acceptance_verified": False,
        "independently_authenticated_operator": False,
        "run_readback_path": (
            "/api/relational/runtime/runs/" + str(run["run_id"])
            if run.get("run_id") else None
        ),
    }
