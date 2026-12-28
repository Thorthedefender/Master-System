"""CAP-004: guarded 'Run Naughty Test' command through existing simulator.

The command is not a standalone Monte Carlo implementation. CAP-200 resolves
current dependencies, CAP-202 owns the 1,000,000-draw release run, and CAP-208
owns the simulator-visible zero-mutation verification. No evidence, relationship
wall, gate, consent or source calibration is promoted from simulated output.
"""
from __future__ import annotations

from typing import Any

SCHEMA = "MSC-NAUGHTY-TEST-COMMAND-1.0"
COMMAND = "Run Naughty Test"
CAPABILITY = "CAP-004"
AUDIT_UNIT = "LT-AUDIT-MIG-004"
COUNT = 1_000_000


def _clean_id(value: Any, field: str) -> str:
    if (not isinstance(value, str) or not value or len(value) > 128
            or value != value.strip()
            or any(ch.isspace() or ord(ch) < 32 for ch in value)):
        raise ValueError(field + " must be a bounded explicit identifier")
    return value


def execute_naughty_test_command(
    *, command: str, relation_id: str, request_id: str,
    confirmed: bool, dependency_resolver: Any, million_runner: Any,
    zero_mutation_engine: Any, actor: str = "operator-unverified",
) -> dict[str, Any]:
    """Execute only an explicitly confirmed full simulator run.

    No client-defined profile/seed/draw count/test mode, and no implicit replay
    (CAP-005 rerun context is separately governed).
    """
    if not isinstance(command, str) or command.strip() != COMMAND:
        raise ValueError("unsupported Naughty Test command")
    if type(confirmed) is not bool or not confirmed:
        raise PermissionError("explicit simulator execution confirmation required")
    relation_id = _clean_id(relation_id, "relation_id")
    request_id = _clean_id(request_id, "request_id")
    if not isinstance(actor, str) or not actor.strip() or len(actor) > 128:
        raise ValueError("bounded operator label required")

    dep = dependency_resolver.resolve(
        relation_id=relation_id,
        request_id="cap004-deps-" + request_id,
        profile_id=None,  # Only current promoted head; no candidate fallback.
        note="CAP-004 explicit command native dependency resolution",
        actor=actor,
    )
    dep_id = dep.get("receipt_id") if isinstance(dep, dict) else None
    dep_ok = (
        isinstance(dep, dict)
        and dep.get("relation_id") == relation_id
        and isinstance(dep_id, str) and bool(dep_id)
        and isinstance(dep.get("verification"), dict)
        and dep["verification"].get("ok") is True
    )
    if not dep_ok:
        raise RuntimeError("CAP-004 native dependency resolution is unverified")
    if (dep.get("ready_for_simulation") is not True
            or dep.get("dependency_status") != "RESOLVED_CURRENT_COMPATIBLE_HEADS"):
        return {
            "ok": False, "schema": SCHEMA, "command": COMMAND,
            "source_capability": CAPABILITY, "audit_unit": AUDIT_UNIT,
            "status": "BLOCKED_DEPENDENCIES",
            "relation_id": relation_id, "request_id": request_id,
            "dependency_receipt_id": dep_id,
            "dependency_status": dep.get("dependency_status"),
            "simulation_started": False, "zero_mutation_verified": False,
            "source_project_semantic_parity_verified": False,
            "owner_acceptance_verified": False,
            "output_is_evidence": False,
        }

    run = million_runner.run(
        relation_id=relation_id,
        request_id="cap004-million-" + request_id,
        dependency_receipt_id=dep_id,
        actor=actor,
        note="CAP-004 exact command canonical production simulation",
    )
    if (not isinstance(run, dict)
            or run.get("relation_id") != relation_id
            or run.get("dependency_receipt_id") != dep_id
            or not isinstance(run.get("cap201_run_id"), str)
            or not run["cap201_run_id"]
            or not isinstance(run.get("receipt_id"), str)
            or not run["receipt_id"]
            or type(run.get("simulation_count")) is not int
            or run["simulation_count"] != COUNT
            or run.get("test_mode") is not False
            or run.get("production_mode") is not True
            or not isinstance(run.get("verification"), dict)
            or run["verification"].get("ok") is not True):
        raise RuntimeError("CAP-004 million-run release receipt failed native verification")

    zero = zero_mutation_engine.run(
        relation_id=relation_id,
        request_id="cap004-zero-" + request_id,
        cap201_run_id=run["cap201_run_id"],
        actor=actor,
        note="CAP-004 verify no simulator-visible authority mutation",
    )
    if (not isinstance(zero, dict)
            or zero.get("relation_id") != relation_id
            or zero.get("cap201_run_id") != run["cap201_run_id"]
            or not isinstance(zero.get("receipt_id"), str)
            or not zero["receipt_id"]
            or zero.get("zero_mutation_status") != "VERIFIED_ZERO_MUTATION"
            or zero.get("zero_mutation_verified") is not True
            or not isinstance(zero.get("verification"), dict)
            or zero["verification"].get("ok") is not True):
        raise RuntimeError("CAP-004 simulator-visible zero-mutation receipt unverified")

    return {
        "ok": True, "schema": SCHEMA, "command": COMMAND,
        "source_capability": CAPABILITY, "audit_unit": AUDIT_UNIT,
        "status": "NATIVE_SIMULATION_VERIFIED",
        "relation_id": relation_id, "request_id": request_id,
        "dependency_receipt_id": dep_id,
        "dependency_status": dep["dependency_status"],
        "million_run_receipt_id": run["receipt_id"],
        "cap201_run_id": run["cap201_run_id"],
        "zero_mutation_receipt_id": zero["receipt_id"],
        "simulation_count": COUNT, "test_mode": False,
        "simulation_started": True, "zero_mutation_verified": True,
        "zero_mutation_proof_scope": "SIMULATOR_VISIBLE_FROZEN_AUTHORITY_STATE",
        "output_source_tier": "TIER3 / MODEL-DERIVED",
        "output_is_evidence": False,
        "forecast_is_person_outcome_probability": False,
        "simulation_promotes_formal_wall_or_consent": False,
        "source_project_semantic_parity_verified": False,
        "owner_acceptance_verified": False,
        "independently_authenticated_operator": False,
    }
