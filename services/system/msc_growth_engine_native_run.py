"""Shared CAP-001/CAP-002 native Growth Engine execution boundary.

Only predeclared command capabilities may call the existing V2.2 runtime here.
This module never owns boot, analytics, evidence or durable writeback.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

CANONICAL_COMMAND = "Run Growth Engine V2."
EXPLICIT_MODE = "growth_engine_v2_explicit_command"
MORNING_MODE = "growth_engine_v2_morning_start_alias"
LOCAL_ZONE = ZoneInfo("America/Chicago")
MORNING_FULL_RUN_PHRASES = frozenset({
    "good morning start the daily growth engine",
    "good morning, start the daily growth engine",
    "good morning! start the daily growth engine",
    "start daily engine",
    "start daily growth engine",
    "start the daily growth engine",
})
# C01/C02 distinguishes opening the observation window (CMD-003)
# from the explicit full daily engine run (CMD-002).
MORNING_CONTEXT_REQUIRED_PHRASES = frozenset({
    "morning", "good morning", "start the day",
})


def normalize_morning_command(command: str) -> str:
    if not isinstance(command, str) or not command or len(command) > 160:
        raise ValueError("bounded morning command required")
    phrase = " ".join(command.casefold().strip().split())
    return phrase.rstrip(".!").strip()


def execute_native_growth_run(
    *, source_capability: str, invocation_phrase: str, relation_id: str,
    runtime: Any, operator_acknowledged: bool, now: datetime | None = None,
) -> dict[str, Any]:
    """Run only allowlisted invocation types, preserving native truth gates."""
    if source_capability == "CAP-001" and invocation_phrase == CANONICAL_COMMAND:
        schema = "MSC-GROWTH-ENGINE-V2-COMMAND-1.0"
        mode = EXPLICIT_MODE
        audit_unit = "LT-AUDIT-MIG-001"
    elif source_capability == "CAP-002" and invocation_phrase in MORNING_FULL_RUN_PHRASES:
        schema = "MSC-MORNING-START-ALIAS-1.0"
        mode = MORNING_MODE
        audit_unit = "LT-AUDIT-MIG-002"
    else:
        raise ValueError("unrecognized Growth Engine invocation")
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
        mode=mode,
        metadata={
            "command": CANONICAL_COMMAND,
            "invocation_phrase": invocation_phrase,
            "source_capability": source_capability,
            "audit_unit": audit_unit,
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
        "schema": schema,
        "command": invocation_phrase,
        "canonical_command": CANONICAL_COMMAND,
        "source_capability": source_capability,
        "audit_unit": audit_unit,
        "ok": passed,
        "status": "PASS" if passed else "NATIVE_RESULT_UNVERIFIED",
        "native_run_status": run.get("status"),
        "relation_id": relation_id,
        "local_date": local_date,
        "run_id": run.get("run_id"),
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
