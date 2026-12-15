"""CAP-005: verified contextual rerun on current canonical simulator heads.

C08/CMD-006 is cumulative and derived-only, not a replay of stale source,
profile, seed or consent authority. This module binds one verified prior
native simulator context to each explicit rerun request.
"""
from __future__ import annotations
from typing import Any
from services.system.msc_naughty_test_command import (
    COMMAND as NATIVE_COMMAND, COUNT, execute_naughty_test_command,
)

SCHEMA = "MSC-CONTEXTUAL-SIMULATOR-RERUN-1.0"
COMMAND = "run that back again"


def _id(value: Any) -> str:
    if (not isinstance(value, str) or not value or len(value) > 120
            or value != value.strip()
            or any(c.isspace() or ord(c) < 32 for c in value)):
        raise ValueError("bounded explicit identifier required")
    return value


class ContextualRerunBindings:
    """Append-only native SQLite context pin: retries cannot shift the source."""

    def __init__(self, store: Any):
        self.store = store
        with self.store.connect() as con:
            con.execute("""
                CREATE TABLE IF NOT EXISTS cap005_rerun_context (
                    relation_id TEXT NOT NULL, request_id TEXT NOT NULL,
                    source_receipt_id TEXT NOT NULL, source_run_id TEXT NOT NULL,
                    source_zero_id TEXT NOT NULL,
                    PRIMARY KEY(relation_id, request_id))
            """)

    def get(self, relation_id: str, request_id: str) -> dict[str, str] | None:
        with self.store.connect() as con:
            row = con.execute("""
                SELECT source_receipt_id,source_run_id,source_zero_id
                FROM cap005_rerun_context WHERE relation_id=? AND request_id=?
            """, (relation_id, request_id)).fetchone()
        return dict(zip(("source_receipt_id", "source_run_id", "source_zero_id"), tuple(row))) if row else None

    def pin(self, relation_id: str, request_id: str, prior: dict[str, str]) -> dict[str, str]:
        with self.store.connect() as con:
            con.execute("""
                INSERT OR IGNORE INTO cap005_rerun_context
                (relation_id,request_id,source_receipt_id,source_run_id,source_zero_id)
                VALUES (?,?,?,?,?)
            """, (relation_id, request_id, prior["source_receipt_id"],
                  prior["source_run_id"], prior["source_zero_id"]))
        saved = self.get(relation_id, request_id)
        if saved is None:
            raise RuntimeError("context binding readback failed")
        return saved


def _hold(relation_id: str, request_id: str, status: str) -> dict[str, Any]:
    return {
        "ok": False, "schema": SCHEMA, "source_capability": "CAP-005",
        "audit_unit": "LT-AUDIT-MIG-005", "command": COMMAND,
        "relation_id": relation_id, "request_id": request_id, "status": status,
        "simulation_started": False, "output_is_evidence": False,
        "owner_acceptance_verified": False,
    }


def execute_contextual_rerun(
    *, command: str, relation_id: str, request_id: str, confirmed: bool,
    binding_store: ContextualRerunBindings, dependency_resolver: Any,
    million_runner: Any, zero_mutation_engine: Any,
    actor: str = "operator-unverified",
) -> dict[str, Any]:
    if not isinstance(command, str) or command.strip().casefold() != COMMAND:
        raise ValueError("unsupported contextual command")
    if type(confirmed) is not bool or not confirmed:
        raise PermissionError("explicit rerun execution confirmation required")
    relation_id, request_id = _id(relation_id), _id(request_id)

    bound = binding_store.get(relation_id, request_id)
    if bound is None:
        prior = million_runner.latest_receipt(relation_id)
        if prior is None:
            return _hold(relation_id, request_id, "CONTEXT_REQUIRED")
        if (not isinstance(prior, dict) or prior.get("relation_id") != relation_id
                or not isinstance(prior.get("receipt_id"), str)
                or not prior["receipt_id"] or not isinstance(prior.get("cap201_run_id"), str)
                or not prior["cap201_run_id"]
                or type(prior.get("simulation_count")) is not int
                or prior["simulation_count"] != COUNT
                or prior.get("production_mode") is not True
                or prior.get("test_mode") is not False):
            return _hold(relation_id, request_id, "CONTEXT_UNVERIFIED")
        zero = zero_mutation_engine.latest_receipt(
            relation_id, cap201_run_id=prior["cap201_run_id"])
        if (not isinstance(zero, dict) or zero.get("relation_id") != relation_id
                or zero.get("cap201_run_id") != prior["cap201_run_id"]
                or not isinstance(zero.get("receipt_id"), str) or not zero["receipt_id"]
                or zero.get("zero_mutation_verified") is not True
                or zero.get("zero_mutation_status") != "VERIFIED_ZERO_MUTATION"):
            return _hold(relation_id, request_id, "CONTEXT_UNVERIFIED")
        bound = binding_store.pin(relation_id, request_id, {
            "source_receipt_id": prior["receipt_id"],
            "source_run_id": prior["cap201_run_id"],
            "source_zero_id": zero["receipt_id"],
        })

    # Scope-check again *after* immutable readback; bounded listing treats
    # expired/inaccessible context as UNKNOWN, not an excuse to infer a run.
    prior = next((r for r in million_runner.list_receipts(relation_id, limit=500)
                  if r.get("receipt_id") == bound["source_receipt_id"]), None)
    zero = next((r for r in zero_mutation_engine.list_receipts(
        relation_id, cap201_run_id=bound["source_run_id"], limit=500)
                 if r.get("receipt_id") == bound["source_zero_id"]), None)
    if (prior is None or prior.get("relation_id") != relation_id
            or prior.get("cap201_run_id") != bound["source_run_id"]
            or type(prior.get("simulation_count")) is not int
            or prior["simulation_count"] != COUNT
            or prior.get("production_mode") is not True
            or prior.get("test_mode") is not False
            or zero is None or zero.get("relation_id") != relation_id
            or zero.get("cap201_run_id") != bound["source_run_id"]
            or zero.get("zero_mutation_verified") is not True
            or zero.get("zero_mutation_status") != "VERIFIED_ZERO_MUTATION"):
        return _hold(relation_id, request_id, "CONTEXT_UNVERIFIED")
    if (million_runner.verify_receipt(bound["source_receipt_id"]).get("ok") is not True
            or zero_mutation_engine.verify_receipt(bound["source_zero_id"]).get("ok") is not True):
        return _hold(relation_id, request_id, "CONTEXT_UNVERIFIED")

    # CAP-004 owns current-head resolution, exact million draws, CAP-208 proof,
    # native idempotency/receipt persistence. Never pass old profile or seed.
    native = execute_naughty_test_command(
        command=NATIVE_COMMAND, relation_id=relation_id,
        request_id="cap005-" + request_id, confirmed=True,
        dependency_resolver=dependency_resolver, million_runner=million_runner,
        zero_mutation_engine=zero_mutation_engine, actor=actor)
    return {
        **native, "schema": SCHEMA, "command": COMMAND,
        "source_capability": "CAP-005", "audit_unit": "LT-AUDIT-MIG-005",
        "request_id": request_id,
        "previous_million_run_receipt_id": bound["source_receipt_id"],
        "previous_cap201_run_id": bound["source_run_id"],
        "previous_zero_mutation_receipt_id": bound["source_zero_id"],
        "rerun_mode": "CUMULATIVE_CURRENT_CANONICAL",
        "replayed_old_profile_or_seed": False, "output_is_evidence": False,
        "owner_acceptance_verified": False,
        "source_project_semantic_parity_verified": False,
    }
