#!/usr/bin/env python3
"""Bounded cognitive-cycle orchestration for MSC.

The cycle coordinates the cognitive fabrics into an inspectable loop. It
produces candidate reasoning/planning state only. It does not call external
executors, mutate the connector, bypass approval boundaries, or silently
rewrite authoritative World Model state during a thought pass.
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from services.storage.msc_sqlite import durable_connect
from services.fabric.msc_context_relevance import scope_allowed, overlap as objective_overlap, receipt as relevance_receipt
from typing import Any
from services.system.msc_master_runtime_context import contextual, current_context
from services.system.msc_cross_store_snapshot import partial_read, store_available
from services.fabric.msc_evidence_envelope import evidence_envelope, SAFETY_KEYS
from services.system.msc_master_write_arbitration import arbitrate_cognitive_write
from services.fabric.msc_completed_candidate_reuse import reuse_completed
from services.fabric.msc_reasoning_request import validate_inputs
from services.fabric.msc_cognitive_lifecycle import (
    DDL as STAGE_DDL, StageJournal, verify_candidate, read_receipts, recent_receipts, require_stage_binding,
)
from services.fabric.msc_context_manifest import build_manifest, require_sources
from services.fabric.msc_identity_grounding import split_identity_claims, identity_key
from services.fabric.msc_relationship_grounding import split_relationship_claims, relationship_key, hold_legacy_edges
from services.fabric.msc_context_budget import ContextBudget, allocate_memory, allocate_world, allocate_associations
from services.fabric.msc_context_compression import compress_context, verify_context
from services.fabric.msc_contradiction_graph import build_graph
from services.fabric.msc_reasoning_uncertainty import initial_support, propagate
from services.fabric.msc_claim_verification import verify_claims, candidate_facts
from services.fabric.msc_missing_information import missing_information, information_steps
from services.fabric.msc_abstention import native_disposition
from services.fabric.msc_assumption_ledger import build_ledger, verify_cycle_ledger
from services.fabric.msc_counterexample_search import disposition as counterexample_disposition
from services.fabric.msc_alternative_hypotheses import compare as compare_alternatives, verify_cycle_alternatives
from services.fabric.msc_causal_guard import strip_claims, causal_key, assess as assess_causality, verify_cycle_causality
from services.fabric.msc_step_consistency import assess as assess_steps, verify_cycle_steps, filter_facts
from services.fabric.msc_rule_revision_replay import verify as verify_replay, verify_cycle_replay
from services.fabric.msc_constraint_verification import check as check_constraints, projection as constraint_projection, verify_cycle_constraints
from services.fabric.msc_numerical_verification import check as check_numerics, verify_cycle_numerics
from services.fabric.msc_temporal_verification import check as check_temporal, verify_cycle_temporal
from services.fabric.msc_structured_inference import build as build_inference, verify_cycle_inference
from services.fabric.msc_confidence_calibration import native_receipt as calibration_receipt, verify_cycle_calibration
from services.fabric.msc_context_authority_boundary import assess as assess_boundary, strip_controls, control_key, verify_cycle_boundary
from services.fabric.msc_model_response_validation import assess_cycle as assess_model_response, verify_cycle_model_response
from services.fabric.msc_reasoning_model_registry import verify_cycle_selection
from services.fabric.msc_inference_fallback import configured_fallback, verify_cycle_fallback
from services.fabric.msc_reasoning_deadline import deadline_scope, enter_stage, checkpoint, policy_receipt
from services.fabric.msc_reasoning_termination import verify_cycle_termination
from services.fabric.msc_replay_cache import cache_scope, receipt as replay_cache_receipt, verify_cycle_cache
from services.fabric.msc_conclusion_revision import snapshot as conclusion_snapshot, verify_cycle_revision, compare as compare_conclusions
from services.fabric.msc_evidence_rationale import build as build_rationale, verify_cycle_rationale, history_preview
from services.fabric.msc_domain_reasoning import inspect as inspect_domain, verify_cycle_domain
from services.fabric import msc_native_domain_metadata as native_domain
from services.fabric.msc_context_manifest import current_domain_scope
from services.fabric.msc_long_context_preservation import check as check_long_context, verify_cycle_long_context
from services.fabric.msc_reasoning_intent import inspect as inspect_intent, verify_cycle_intent
from services.fabric.msc_multi_goal_context import inspect as inspect_goals, infer as infer_goals, filter_goal_metadata, verify_cycle_goals, GOAL_METADATA
from services.fabric.msc_independent_self_check import assess as assess_self_check, verify_cycle_self_check
from services.fabric.msc_goal_normalization import normalize as normalize_goal, assess as assess_goal, verify_cycle_goal
from services.fabric.msc_goal_decomposition import normalize_tree, assess as assess_decomposition, verify_cycle_decomposition
from services.fabric.msc_plan_graph import validate as validate_plan_graph, verify_cycle_plan_graph
from services.fabric.msc_plan_alternatives import generate as generate_plan_alternatives, verify_cycle_plan_alternatives
from services.fabric.msc_plan_feasibility import assess as assess_feasibility, verify_cycle_feasibility
from services.fabric.msc_plan_revision import snapshot as plan_revision_snapshot, verify_cycle_plan_revision, supersede as supersede_plans
from services.fabric.msc_plan_impact import preview as preview_impact, verify_cycle_impact
from services.fabric.msc_plan_timing import preview as preview_timing, deadlines as validate_deadlines, verify_cycle_timing
from services.fabric.msc_plan_resources import assess as assess_resources, parse as validate_resources, verify_cycle_resources
from services.fabric.msc_evidence_sufficiency import assess as assess_sufficiency, verify_cycle_sufficiency
from services.fabric.msc_decision_outcomes import cycle_outcome, verify_cycle_outcome
from services.fabric.msc_goal_arbitration import assess as assess_arbitration, verify_cycle_arbitration
from services.fabric.msc_plan_preferences import assess as assess_preferences, verify_cycle_preferences
from services.fabric.msc_plan_optimization import assess as assess_optimization, limits as validate_plan_limits, verify_cycle_optimization
from services.fabric.msc_plan_risk import assess as assess_risk, parse as validate_risk, verify_cycle_risk
from services.fabric.msc_plan_rollback import assess as assess_rollback, parse as validate_rollback, verify_cycle_rollback
from services.fabric.msc_decision_scope import assess as assess_targets, parse as validate_targets, verify_cycle_scope, recheck_live as recheck_live_scope
from services.fabric.msc_execution_preconditions import assess as assess_execution_preconditions
from services.fabric.msc_decision_validity import assess as assess_validity, parse as validate_validity, verify_cycle_validity, require_current as require_current_validity
from services.fabric import msc_deferred_decisions as deferred
from services.fabric import msc_decision_rejections as rejections
from services.fabric import msc_decision_corrections as corrections
from services.fabric import msc_plan_checkpoints as checkpoints
from services.fabric import msc_compensation_registry as compensation_registry
from services.fabric.msc_plan_branches import assess as assess_branches, parse as validate_branches, verify_cycle_branches
from services.fabric.msc_parallel_plan import assess as assess_parallel, parse as validate_access, verify_cycle_parallel
from services.fabric import msc_resource_reservations as reservations
from services.fabric.msc_deadline_feasibility import assess as assess_deadlines, verify_cycle_deadlines
from services.fabric.msc_planning_horizon import assess as assess_horizon, verify_cycle_horizon
from services.fabric import msc_selective_replanning as replanning
from services.fabric import msc_effect_divergence as divergence
from services.fabric import msc_decision_idempotency as decision_operations
from services.fabric import msc_local_postconditions as local_postconditions
from services.fabric import msc_plan_cancellation as cancellation
from services.fabric import msc_plan_pause as pause_control
from services.fabric.msc_completion_aggregation import from_evidence as aggregate_completion, verify_cycle_completion
from services.fabric.msc_manual_handoff import assess as assess_handoff, verify_cycle_handoff
from services.fabric import msc_planning_fairness as fairness
from services.fabric import msc_autonomy_modes as autonomy_modes
from services.fabric import msc_autonomy_allowlist as autonomy_allowlist
from services.fabric import msc_autonomy_budget as autonomy_budget
from services.fabric import msc_autonomy_runs as autonomy_runs
from services.fabric import msc_autonomy_scheduler as autonomy_scheduler
from services.fabric import msc_autonomy_due_inventory as autonomy_due_inventory
from services.fabric import msc_autonomy_tasks as autonomy_tasks
from services.fabric import msc_autonomy_task_fairness as autonomy_task_fairness
from services.fabric import msc_autonomy_review_leases as autonomy_review_leases
from services.fabric import msc_autonomy_dispatch_uncertainty as autonomy_dispatch_uncertainty
from services.fabric import msc_autonomy_attempts as autonomy_attempts
from services.fabric import msc_autonomy_retry_classification as autonomy_retry_classification
from services.fabric import msc_autonomy_retry_backoff as autonomy_retry_backoff
from services.fabric import msc_autonomy_dead_letters as autonomy_dead_letters
from services.fabric import msc_autonomy_scoped_replay as autonomy_scoped_replay
from services.fabric import msc_autonomy_cancellation as autonomy_cancellation
from services.fabric import msc_autonomy_pause as autonomy_pause
from services.fabric import msc_autonomy_emergency_stop as autonomy_emergency_stop
from services.fabric import msc_autonomy_resume as autonomy_resume
from services.fabric import msc_autonomy_dependencies as autonomy_dependencies
from services.fabric import msc_autonomy_conflict_locks as autonomy_conflict_locks
from services.fabric import msc_autonomy_resource_admission as autonomy_resource_admission
from services.fabric import msc_autonomy_task_expiry as autonomy_task_expiry
from services.fabric import msc_autonomy_curiosity as autonomy_curiosity
from services.fabric import msc_autonomy_health_diagnosis as autonomy_health_diagnosis
from services.fabric import msc_autonomy_preauthorized_recovery as autonomy_recovery
from services.fabric import msc_autonomy_outcome_verification as autonomy_outcome
from services.fabric.msc_plan_approval import policy as autonomy_review_policy, expiry as autonomy_expiry
from services.fabric import msc_decision_feedback as decision_feedback
from services.fabric import msc_decision_timeline as decision_timeline
import os
from services.fabric.msc_planning_replay import capture as capture_planning_replay, verify_cycle_planning_replay
import math
from services.fabric.msc_plan_approval import DDL as PLAN_REVIEW_DDL, authorize as authorize_plan_review, review_receipt as plan_review_receipt, store_or_check as store_or_check_plan_review
from services.fabric.msc_source_dependencies import index as source_index, validate_current, verify_current_cycle
from services.fabric import msc_source_withdrawal as source_withdrawal
from services.fabric import msc_plan_revision as revision_ledger
from services.fabric import msc_plan_approval as plan_approvals
from services.fabric import msc_decision_outcome_journal as outcome_journal
from services.fabric import msc_goal_arbitration as owner_arbitration
from services.fabric import msc_plan_preferences as owner_preferences
from services.fabric import msc_execution_preconditions as exec_preconditions
from services.fabric.msc_replay_cache import bind_dependencies,native_dependencies
from services.fabric.msc_private_reasoning_telemetry import measure, completed, summary as telemetry_summary
from services.fabric.msc_context_manifest import explicit_scope

from services.fabric.msc_cognitive_fabric import CognitiveFabricStore
from services.fabric.msc_logic_rules import LogicRuleStore


SCHEMA = "MSC-COGNITIVE-CYCLE-1.3"
_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_-]{1,63}", re.I)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_scalar(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, list):
        return [_safe_scalar(x) for x in value[:64]]
    if isinstance(value, dict):
        return {str(k)[:100]: _safe_scalar(v) for k, v in list(value.items())[:100]}
    return str(value)[:2000]


def _tokens(value: str) -> set[str]:
    return {m.group(0).lower() for m in _TOKEN_RE.finditer(value or "")}


def candidate_row(result: dict, created_at: str) -> tuple:
    return (result["cycle_id"], result["goal"], json.dumps(result["observations"], sort_keys=True),
            json.dumps(result["constraints"]), json.dumps(result, sort_keys=True), created_at)


def verify_candidate_store(con: sqlite3.Connection, result: dict, expected_row: tuple) -> None:
    """Check the core write set after the final journal insert, before commit.

    A receipt for the in-memory candidate cannot establish that its input
    columns, evidence, stage identities and associated records survived all
    writes. Use this connection so a mismatch rolls back the entire disposition.
    """
    cycle_id = result["cycle_id"]
    stored = con.execute(
        "SELECT cycle_id,goal,observations_json,constraints_json,result_json,created_at "
        "FROM cognitive_cycles WHERE cycle_id=?", (cycle_id,),
    ).fetchone()
    if stored is None or tuple(stored) != expected_row:
        raise ValueError("cognitive_candidate_store_mismatch")
    order = con.execute(
        "SELECT sequence,operation,parent_cycle_id FROM cognitive_causal_sequence WHERE operation_id=?",
        (cycle_id,),
    ).fetchone()
    if order is None or tuple(order) != (result["causal_order"]["sequence"], "cycle", None):
        raise ValueError("cognitive_candidate_order_mismatch")
    require_stage_binding(con, result["runtime_context"]["run_id"], cycle_id, "core")
    evidence = result["evidence"]
    source_withdrawal.verify_cycle_registry(
        con, cycle_id, evidence["source_dependencies"], evidence["domain_adapter"],
        evidence["source_dependency_registry"],
    )
    revision_ledger.verify_registered(con, result)


class CognitiveCycleEngine:
    def __init__(
        self,
        db_path: str | Path,
        fabric: CognitiveFabricStore,
        logic: LogicRuleStore,
        memory: Any | None = None,
        world: Any | None = None,
    ):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.fabric = fabric
        self.logic = logic
        self.memory = memory
        if world is None and memory is not None and getattr(memory, "db_path", None) is not None:
            # server_integrated creates the canonical WorldModelStore before the
            # cycle engine. Opening the same Master-owned SQLite file here gives
            # the cycle a read-only evidence view without requiring cross-store
            # globals or direct downstream access. WorldModelStore initialization
            # is schema-idempotent; cognitive cycles call only state().
            from services.fabric.msc_world_model import WorldModelStore
            world = WorldModelStore(Path(memory.db_path).parent / "world-model.sqlite3", fabric, memory)
        self.world = world
        self._lock = threading.RLock()
        self._replay_namespace=uuid.uuid4().hex
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return durable_connect(self.db_path, timeout=10.0)

    def _init_db(self) -> None:
        with self._lock, self._connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS cognitive_cycles (
                    cycle_id TEXT PRIMARY KEY,
                    goal TEXT NOT NULL,
                    observations_json TEXT NOT NULL,
                    constraints_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS cognitive_feedback (
                    feedback_id TEXT PRIMARY KEY,
                    cycle_id TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    score REAL NOT NULL,
                    notes TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS cognitive_feedback_context (
                    feedback_id TEXT PRIMARY KEY REFERENCES cognitive_feedback(feedback_id),
                    context_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS cognitive_causal_sequence (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    operation_id TEXT NOT NULL UNIQUE,
                    operation TEXT NOT NULL,
                    parent_cycle_id TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_cycles_created ON cognitive_cycles(created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_feedback_cycle ON cognitive_feedback(cycle_id, created_at DESC);
                """
            )
            con.executescript(STAGE_DDL)
            con.execute("""CREATE TABLE IF NOT EXISTS cognitive_conclusion_comparisons (
                comparison_sha256 TEXT PRIMARY KEY, previous_cycle_id TEXT NOT NULL,
                current_cycle_id TEXT NOT NULL, comparison_json TEXT NOT NULL, created_at TEXT NOT NULL)""")

            con.execute("""CREATE TABLE IF NOT EXISTS cognitive_plan_supersessions (
                previous_cycle_id TEXT PRIMARY KEY, current_cycle_id TEXT NOT NULL UNIQUE,
                supersession_sha256 TEXT NOT NULL UNIQUE, receipt_json TEXT NOT NULL,
                created_at TEXT NOT NULL)""")

            con.execute(PLAN_REVIEW_DDL)
            con.execute(plan_approvals.REVOCATIONS_DDL)
            con.executescript(deferred.DDL)
            con.executescript(rejections.DDL)
            con.executescript(corrections.DDL)
            con.executescript(checkpoints.DDL)
            con.execute(compensation_registry.DDL)
            con.execute(compensation_registry.EVIDENCE_DDL)
            con.executescript(reservations.DDL)
            con.execute(divergence.DDL)
            con.executescript(decision_operations.DDL)
            con.execute(local_postconditions.DDL)
            con.execute(cancellation.DDL)
            con.execute(pause_control.DDL)
            con.executescript(fairness.DDL)
            con.executescript(decision_feedback.DDL)
            con.execute(autonomy_modes.DDL)
            con.executescript(autonomy_budget.DDL)
            con.executescript(autonomy_runs.DDL)
            con.executescript(autonomy_scheduler.DDL)
            con.execute(autonomy_due_inventory.DDL)
            con.executescript(autonomy_tasks.DDL)
            con.executescript(autonomy_review_leases.DDL)
            con.executescript(autonomy_curiosity.DDL)
            con.executescript(autonomy_health_diagnosis.DDL)
            con.executescript(autonomy_recovery.DDL)
            con.executescript(autonomy_outcome.DDL)
            con.executescript(source_withdrawal.DDL)
            con.execute(outcome_journal.DDL)
            con.executescript(owner_arbitration.DDL)
            con.execute(owner_preferences.DDL)
            con.execute(revision_ledger.DDL)

    @staticmethod
    def _observation_facts(observations: dict[str, Any]) -> dict[str, Any]:
        return {str(k).strip()[:120]: _safe_scalar(v) for k, v in list(observations.items())[:200] if str(k).strip()}

    def _phase(self, trace: list[dict[str, Any]], name: str, source: str, target: str,
               strength: float, detail: str) -> None:
        phase_sequence = len(trace) + 1
        correlation = current_context().run_id
        parent = trace[-1]["effect_id"] if trace else None
        signal = self.fabric.pulse(source, target, strength=strength, kind=f"cycle:{name}", payload={"detail": detail, "runtime_run_id": correlation, "phase_sequence": phase_sequence, "parent_effect_id": parent})
        trace.append({"phase": name, "source": source, "target": target, "strength": strength,
                      "detail": detail, "event_id": signal["event_id"], "phase_sequence": phase_sequence,
                      "correlation_id": correlation, "effect_id": signal["event_id"], "parent_effect_id": parent})

    def _world_context(self, goal: str, observations: dict[str, Any]) -> dict[str, Any]:
        """Return relevant World Model evidence without mutating world state."""
        empty = {
            "summary": {
                "entities": 0,
                "relations": 0,
                "open_predictions": 0,
                "resolved_predictions": 0,
                "average_prediction_error": 0.0,
            },
            "relevant_entities": [],
            "relevant_relations": [],
            "freshness": {"excluded_entities": 0, "excluded_relations": 0, "refresh_requested": False},
            "read_only": True,
        }
        if self.world is None:
            return empty
        state = self.world.state(limit=100)
        scope_excluded = irrelevant_excluded = 0
        ranked: list[tuple[int, float, dict[str, Any]]] = []
        entities = state.get("entities") or []
        all_relations = state.get("relations") or []
        fresh_ids = {entity.get("entity_id") for entity in entities
                     if (entity.get("freshness") or {}).get("current_evidence_eligible") is True
                     and (entity.get("temporal") or {}).get("current_context_eligible") is not False}
        current_relations = [relation for relation in all_relations
                             if (relation.get("freshness") or {}).get("current_evidence_eligible") is True
                             and relation.get("source_id") in fresh_ids and relation.get("target_id") in fresh_ids]
        for entity in entities:
            if entity.get("entity_id") not in fresh_ids:
                continue
            if not scope_allowed(entity):
                scope_excluded += 1
                continue
            overlap = objective_overlap(goal,entity)
            if not overlap:
                irrelevant_excluded += 1
                continue
            ranked.append((overlap, float(entity.get("salience") or 0.0), entity))
        ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)
        relevant = [item[2] for item in ranked if item[0] > 0][:10]
        ids = {x.get("entity_id") for x in relevant}
        candidates = [relation for relation in current_relations
                      if relation.get("source_id") in ids and relation.get("target_id") in ids]
        relations,relationship_context=hold_legacy_edges(candidates)
        return {
            "summary": state.get("summary") or empty["summary"],
            "relevant_entities": relevant,
            "relevant_relations": relations,
            "relationship_grounding": relationship_context,
            "snapshot": state.get("snapshot"),
            "context_relevance": relevance_receipt(scope_excluded,irrelevant_excluded,len(relevant)),
            "relations_omitted_outside_selected_context": len(current_relations)-len(relations),
            "freshness": {"excluded_entities": len(entities) - len(fresh_ids),
                          "excluded_relations": len(all_relations) - len(current_relations),
                          "refresh_requested": len(entities) != len(fresh_ids) or len(all_relations) != len(current_relations),
                          "summary_is_historical": True, "refresh_dispatched": False},
            "read_only": True,
        }

    @contextual("cycle")
    @arbitrate_cognitive_write
    @reuse_completed("core")
    def run(self, *, goal: str, observations: dict[str, Any] | None = None,
            constraints: list[str] | None = None) -> dict[str, Any]:
        inputs,_ = validate_inputs(goal,observations,constraints)
        goal,observations,constraints = inputs["goal"],inputs["observations"],inputs["constraints"]
        # validate_inputs already returned a detached, bounded canonical copy.
        budget=ContextBudget(goal,observations,constraints)
        cycle_id = str(uuid.uuid4())
        journal = StageJournal(self._connect,current_context().run_id,"core")
        with measure("core"), deadline_scope(), cache_scope(inputs,current_context().receipt(),explicit_scope()):
            enter_stage("context")
            journal.advance("context",cycle_id)
            try:
                return completed(self._run_candidate(goal,observations,constraints,cycle_id,journal,budget))
            except BaseException:
                journal.fail()
                raise

    def _run_candidate(self,goal,observations,constraints,cycle_id,journal,budget):
        domain_receipt=inspect_domain(observations,explicit_scope())
        if domain_receipt["typed"]:
            from services.fabric.msc_context_manifest import current_cache_grant
            if current_cache_grant() is None:
                raise PermissionError("native_domain_current_reasoning_grant_required")
            entrypoint,grant=current_domain_scope()
            if type(grant) is not str or not plan_approvals.HEX.fullmatch(grant):
                raise PermissionError("native_domain_current_reasoning_grant_required")
            from contextlib import closing
            with closing(self._connect()) as con:
                con.execute("BEGIN")
                keys=[source_withdrawal.key("domain_input",domain_receipt["input_sha256"]),source_withdrawal.key("domain_grant",grant)]
                if domain_receipt["domain"]=="learning":
                    source_grant=native_domain.resolve(domain_receipt,grant)
                    keys.append(source_withdrawal.key("learning_source",source_grant["source_identity_sha256"]))
                source_withdrawal.require_keys(con,keys)
            domain_receipt=native_domain.read(observations,explicit_scope(),self.db_path.parent,entrypoint,grant)
            with closing(self._connect()) as con:
                con.execute("BEGIN")
                source_withdrawal.require_keys(con,source_withdrawal.domain_keys(domain_receipt))
        def recheck_domain():
            if domain_receipt["typed"]:
                entrypoint,grant=current_domain_scope()
                from contextlib import closing
                with closing(self._connect()) as con:
                    con.execute("BEGIN")
                    source_withdrawal.require_keys(con,source_withdrawal.domain_keys(domain_receipt))
                if native_domain.read(observations,explicit_scope(),self.db_path.parent,entrypoint,grant)!=domain_receipt:
                    raise ValueError("native_domain_evidence_changed")
                from contextlib import closing
                with closing(self._connect()) as con:
                    con.execute("BEGIN")
                    source_withdrawal.require_keys(con,source_withdrawal.domain_keys(domain_receipt))
        intent_receipt=inspect_intent(goal,observations,constraints)
        multi_goal_receipt=inspect_goals(goal,observations,constraints)
        arbitration=assess_arbitration(goal,observations,constraints,explicit_scope())
        normalize_goal(goal,observations,constraints,explicit_scope())
        normalize_tree(goal,observations,constraints,explicit_scope())
        graph_receipt=validate_plan_graph(goal,observations,constraints,explicit_scope())
        horizon=assess_horizon(goal,observations,constraints,explicit_scope())
        preferences=assess_preferences(goal,observations,constraints,explicit_scope())
        validate_plan_limits(observations,graph_receipt)
        validate_risk(observations,graph_receipt)
        validate_rollback(observations,graph_receipt)
        validate_targets(observations,graph_receipt)
        divergence.parse(observations,graph_receipt)
        validate_validity(observations,graph_receipt)
        validate_branches(observations,graph_receipt)
        validate_access(observations,graph_receipt)
        validate_deadlines(observations,graph_receipt)
        validate_resources(observations,graph_receipt)
        timing_as_of=_now()
        require_sources(self.memory,self.world,observations)
        model_selection,fallback_receipt=configured_fallback(self.logic,goal=goal,observations=observations,constraints=constraints,run_id=current_context().run_id)
        trace: list[dict[str, Any]] = []
        self._phase(trace, "perception", "sensory", "sensor_fusion", 0.74, "Normalized heterogeneous observations into shared evidence.")
        self._phase(trace, "attention", "sensor_fusion", "attention", 0.80, "Moved fused evidence into the attention lane.")
        self._phase(trace, "working_memory", "attention", "working_memory", 0.84, "Loaded goal, observations and constraints into working context.")
        self._phase(trace, "retrieval", "working_memory", "retrieval", 0.82, "Requested relevant semantic, episodic, procedural, relational and provenance memory.")

        grounded_observations,identity_grounding = split_identity_claims(observations)
        grounded_observations,relationship_grounding = split_relationship_claims(grounded_observations)
        grounded_observations,_ = strip_claims(grounded_observations)
        grounded_observations=filter_goal_metadata(strip_controls(grounded_observations))
        if domain_receipt["typed"]:
            grounded_observations.pop("domain_request",None)
        premises = [*constraints]
        premises.extend(f"{key}={value}" for key, value in grounded_observations.items())
        recall_query = "\n".join([goal, *premises])
        memory_recall = {"ok": True, "items": [], "count": 0, "retrieval_confidence": 0.0}
        if self.memory is not None:
            memory_recall = self.memory.recall(
                query=recall_query,
                kinds=["semantic", "episodic", "procedural", "provenance"],
                limit=10,
                touch=False,
                context_goal=goal,
            )
        memory_recall=allocate_memory(budget,memory_recall)
        self._phase(
            trace,
            "recall",
            "retrieval",
            "working_memory",
            0.76,
            f"Returned {memory_recall.get('count', 0)} differentiated Memory Fabric records into active context.",
        )

        world_context = allocate_world(budget,self._world_context(goal, observations))
        world_summary = world_context["summary"]
        world_error = max(0.0, min(1.0, float(world_summary.get("average_prediction_error") or 0.0)))
        self._phase(
            trace,
            "world_context",
            "working_memory",
            "world_model",
            0.72,
            f"Read {len(world_context['relevant_entities'])} relevant World Model entities and {len(world_context['relevant_relations'])} relations without mutating world state.",
        )

        checkpoint()
        enter_stage("inference")
        journal.advance("inference",cycle_id)
        associative = self.fabric.reason(goal=goal, premises=premises, limit=10, context_goal=goal)
        reasoning = allocate_associations(budget,associative["reasoning"])
        budget_receipt=budget.receipt()
        associative_matches = len(reasoning.get("associations") or [])
        differentiated_matches = int(memory_recall.get("count") or 0)
        memory_matches = associative_matches + differentiated_matches
        uncertainty_seed=initial_support(memory_recall,reasoning,world_error)
        confidence=uncertainty_seed["initial_planning_score_ceiling"]

        runtime_facts = {
            "goal": goal,
            "memory_matches": memory_matches,
            "differentiated_memory_matches": differentiated_matches,
            "associative_memory_matches": associative_matches,
            "world_entities": int(world_summary.get("entities") or 0),
            "world_relevant_entities": len(world_context["relevant_entities"]),
            "world_relations": int(world_summary.get("relations") or 0),
            "world_open_predictions": int(world_summary.get("open_predictions") or 0),
            "world_resolved_predictions": int(world_summary.get("resolved_predictions") or 0),
            "world_average_prediction_error": world_error,
            "confidence": confidence,
            "requires_human_approval": True,
            "may_execute": False,
        }
        if domain_receipt["typed"]:
            runtime_facts["native_domain_metadata"]=domain_receipt["native_evidence"]["projection"]
        facts = {**grounded_observations, **runtime_facts}
        def prepare_sources(snapshot):
            from services.fabric.msc_rule_revision_replay import digest as rule_digest
            source_args={"goal":goal,"memory":memory_recall,"world":world_context,"reasoning":reasoning,
                         "logical":{"rule_set_projection":{"sha256":rule_digest(snapshot["rules"])}}}
            deps=source_index(**source_args)
            if domain_receipt["typed"]:
                deps={**deps,"domain_receipt_sha256":domain_receipt["native_evidence"]["receipt_sha256"]}
            def guard():
                validate_current(self,**source_args,domain=domain_receipt)
                recheck_domain()
            bind_dependencies(deps,guard,namespace=getattr(self,"_replay_namespace",None))
        with native_dependencies(prepare_sources):
            logical = self.logic.evaluate(facts, protected_keys=set(facts) | SAFETY_KEYS, blocked_key=lambda key: multi_goal_receipt["multiple_goals"] or identity_key(key) or relationship_key(key) or causal_key(key) or control_key(key) or key in GOAL_METADATA,preserve_conflicts=True)
        manifest = build_manifest(goal=goal,constraints=constraints,observations=observations,
            memory=memory_recall,world=world_context,reasoning=reasoning,logical=logical,
            memory_available=self.memory is not None,world_available=self.world is not None,
            run_id=current_context().run_id)
        manifest["context_budget"]=budget_receipt
        if any(sum(v.values()) for v in budget_receipt["omitted"].values()):
            manifest["gaps"]=sorted(set(manifest["gaps"])|{"optional_context_omitted_by_budget"})
            manifest["status"]="context_gaps"
        evidence=evidence_envelope(observations,runtime_facts,logical)
        evidence["domain_adapter"]=domain_receipt
        evidence["intent_boundary"]=intent_receipt
        evidence["multi_goal_context"]=multi_goal_receipt
        evidence["goal_arbitration"]=arbitration
        evidence["model_selection"]=model_selection
        evidence["inference_fallback"]=fallback_receipt
        evidence["reasoning_deadline_policy"]=policy_receipt()
        evidence["reasoning_termination"]=logical["reasoning_termination"]
        evidence["replay_cache_policy"]=replay_cache_receipt({"goal":goal,"observations":observations,"constraints":constraints},current_context().receipt(),explicit_scope())
        source_args={"goal":goal,"memory":memory_recall,"world":world_context,"reasoning":reasoning,"logical":logical}
        evidence["source_dependencies"]=source_index(**source_args)
        evidence["source_dependency_registry"]=source_withdrawal.manifest(evidence["source_dependencies"],domain_receipt)
        cache_deps=evidence["source_dependencies"]
        if domain_receipt["typed"]:
            cache_deps={**cache_deps,"domain_receipt_sha256":domain_receipt["native_evidence"]["receipt_sha256"]}
        def guard():
            validate_current(self,**source_args,domain=domain_receipt)
            recheck_domain()
        bind_dependencies(cache_deps,guard,namespace=getattr(self,"_replay_namespace",None))
        evidence["rule_revision_replay"]=verify_replay(logical,facts)
        if multi_goal_receipt["multiple_goals"]:
            multi_goal_receipt=infer_goals(goal,observations,constraints,logical)
            evidence["multi_goal_context"]=multi_goal_receipt
        contradiction_graph=build_graph(evidence,world_context)
        if contradiction_graph["count"]:
            manifest["gaps"]=sorted(set(manifest["gaps"])|{"unresolved_competing_claims"})
            manifest["status"]="context_gaps"
        # Bind structured hypotheses to the exact retained native premises.
        claim_receipt=verify_claims(manifest=manifest,observations=observations,runtime_facts=runtime_facts,
                                   seed=facts,logical=logical,graph=contradiction_graph)
        evidence["claim_verification"]=claim_receipt
        evidence["assumption_ledger"]=build_ledger(run_id=current_context().run_id,goal=goal,constraints=constraints,
            observations=observations,runtime_facts=runtime_facts,claim_receipt=claim_receipt)
        consistency=assess_steps(logical,claim_receipt,evidence["assumption_ledger"])
        evidence["step_consistency"]=consistency
        constraint_receipt=check_constraints(constraints,constraint_projection(logical,evidence,contradiction_graph,observations))
        evidence["constraint_verification"]=constraint_receipt
        goal_receipt=assess_goal(goal,observations,constraints,explicit_scope(),constraint_projection(logical,evidence,contradiction_graph,observations))
        evidence["normalized_goal"]=goal_receipt
        decomposition_receipt=assess_decomposition(goal,observations,constraints,explicit_scope(),constraint_projection(logical,evidence,contradiction_graph,observations))
        evidence["goal_decomposition"]=decomposition_receipt
        evidence["plan_graph"]=graph_receipt
        evidence["planning_horizon"]=horizon
        branches=assess_branches(goal,observations,constraints,explicit_scope(),constraint_projection(logical,evidence,contradiction_graph,observations))
        evidence["plan_branches"]=branches
        evidence["plan_preferences"]=preferences
        plan_alternatives=generate_plan_alternatives(goal,observations,constraints,explicit_scope(),constraint_projection(logical,evidence,contradiction_graph,observations))
        evidence["plan_alternatives"]=plan_alternatives
        feasibility=assess_feasibility(goal,observations,constraints,explicit_scope(),constraint_projection(logical,evidence,contradiction_graph,observations))
        evidence["plan_feasibility"]=feasibility
        impact=preview_impact(goal,observations,constraints,explicit_scope(),constraint_projection(logical,evidence,contradiction_graph,observations))
        evidence["plan_impact"]=impact
        risk_receipt=assess_risk(goal,observations,constraints,explicit_scope(),constraint_projection(logical,evidence,contradiction_graph,observations))
        evidence["plan_risk"]=risk_receipt
        rollback=assess_rollback(goal,observations,constraints,explicit_scope(),constraint_projection(logical,evidence,contradiction_graph,observations))
        evidence["plan_rollback"]=rollback
        target_preview=assess_targets(goal,observations,constraints,explicit_scope(),world_context)
        evidence["decision_scope"]=target_preview
        validity=assess_validity(goal,observations,constraints,explicit_scope(),timing_as_of,evidence["source_dependencies"])
        evidence["decision_validity"]=validity
        timing=preview_timing(goal,observations,constraints,explicit_scope(),constraint_projection(logical,evidence,contradiction_graph,observations),timing_as_of)
        evidence["plan_timing"]=timing
        resources=assess_resources(goal,observations,constraints,explicit_scope(),constraint_projection(logical,evidence,contradiction_graph,observations))
        evidence["plan_resources"]=resources
        parallel=assess_parallel(goal,observations,constraints,explicit_scope(),constraint_projection(logical,evidence,contradiction_graph,observations))
        evidence["parallel_plan"]=parallel
        deadline_feasibility=assess_deadlines(goal,observations,constraints,explicit_scope(),constraint_projection(logical,evidence,contradiction_graph,observations),timing_as_of)
        evidence["deadline_feasibility"]=deadline_feasibility
        optimization=assess_optimization(goal,observations,constraints,explicit_scope(),constraint_projection(logical,evidence,contradiction_graph,observations))
        evidence["plan_optimization"]=optimization
        numerical_receipt=check_numerics(observations,constraint_projection(logical,evidence,contradiction_graph,observations))
        evidence["numerical_verification"]=numerical_receipt
        temporal_receipt=check_temporal(observations,constraint_projection(logical,evidence,contradiction_graph,observations))
        evidence["temporal_verification"]=temporal_receipt
        counterexamples=counterexample_disposition(logical.get("counterexample_search"),contradiction_graph,logical)
        evidence["counterexample_search"]=counterexamples
        alternatives=compare_alternatives(manifest=manifest,constraints=constraints,claims=claim_receipt,
            graph=contradiction_graph,counterexamples=counterexamples)
        evidence["alternative_hypotheses"]=alternatives
        causal_guard=assess_causality(observations,logical,world_context)
        evidence["causal_guard"]=causal_guard
        boundary=assess_boundary(goal=goal,constraints=constraints,observations=observations,memory=memory_recall,world=world_context,reasoning=reasoning,logical=logical)
        evidence["context_authority_boundary"]=boundary
        sufficiency=assess_sufficiency(evidence,manifest,contradiction_graph,uncertainty_seed)
        evidence["evidence_sufficiency"]=sufficiency
        # Preserve the manifest already bound to the claim receipt; use a derived checklist view.
        completion_aggregation=aggregate_completion(evidence)
        evidence["completion_aggregation"]=completion_aggregation
        review_manifest={**manifest,"gaps":sorted(set(manifest["gaps"])|({"opposing_evidence_review_required"} if counterexamples["review_hold"] else set())|({"alternative_hypotheses_review_required"} if alternatives["review_hold"] else set())|({"causal_evidence_review_required"} if causal_guard["review_hold"] else set())|({"step_dependency_review_required"} if consistency["review_hold"] else set())|({"hard_constraint_review_required"} if constraint_receipt["review_hold"] else set())|({"numerical_review_required"} if numerical_receipt["review_hold"] else set())|({"temporal_review_required"} if temporal_receipt["review_hold"] else set())|({"context_authority_review_required"} if boundary["review_hold"] else set())|({"reasoning_termination_review_required"} if logical["reasoning_termination"]["review_hold"] else set())|({"domain_review_required"} if domain_receipt["review_hold"] else set())|({"intent_review_required"} if intent_receipt["review_hold"] else set())|({"multi_goal_review_required"} if multi_goal_receipt["review_hold"] else set())|({"goal_normalization_review_required"} if goal_receipt["review_hold"] else set())|({"goal_decomposition_review_required"} if decomposition_receipt["review_hold"] else set())|({"plan_graph_review_required"} if graph_receipt["review_hold"] else set())|({"plan_alternatives_review_required"} if plan_alternatives["review_hold"] else set())|({"plan_feasibility_review_required"} if feasibility["review_hold"] else set())|({"plan_impact_review_required"} if impact["review_hold"] else set())|({"plan_timing_review_required"} if timing["review_hold"] else set())|({"plan_resources_review_required"} if resources["review_hold"] else set())|({"evidence_sufficiency_review_required"} if sufficiency["review_hold"] else set())|({"goal_arbitration_review_required"} if arbitration["review_hold"] else set())|({"plan_preferences_review_required"} if preferences["review_hold"] else set())|({"plan_optimization_review_required"} if optimization["review_hold"] else set())|({"plan_risk_review_required"} if risk_receipt["review_hold"] else set())|({"plan_rollback_review_required"} if rollback["review_hold"] else set())|({"decision_scope_review_required"} if target_preview["review_hold"] else set())|({"decision_validity_review_required"} if validity["review_hold"] else set())|({"plan_branches_review_required"} if branches["review_hold"] else set())|({"parallel_plan_review_required"} if parallel["review_hold"] else set())|({"deadline_feasibility_review_required"} if deadline_feasibility["review_hold"] else set())|({"planning_horizon_review_required"} if horizon["review_hold"] else set())|({"completion_aggregation_review_required"} if completion_aggregation["review_hold"] else set()))}
        information=missing_information(manifest=review_manifest,observations=observations,claim_receipt=claim_receipt,
                                        identity=identity_grounding,relationship=relationship_grounding)
        evidence["missing_information"]=information
        evidence["manual_handoff"]=assess_handoff(evidence,explicit_scope())
        claim_gaps=list(manifest["gaps"])
        if information["prerequisites_unresolved"]:
            claim_gaps.append("missing_information_checklist")
        if claim_receipt["unsupported_applied_keys"]:
            claim_gaps.append("unsupported_material_derivations")
        uncertainty=propagate(uncertainty_seed,gaps=claim_gaps,conflict_count=contradiction_graph["count"],
                              derivations_held=logical["contradiction_guard"]["all_rule_derivations_held"])
        # Logic saw the pre-inference ceiling. Later evidence can only lower it.
        confidence=uncertainty["planning_score_ceiling"]
        abstention=native_disposition(information,uncertainty,contradiction_graph,claim_receipt)
        evidence["abstention"]=abstention
        evidence["confidence_calibration"]=calibration_receipt()
        derived,_ = strip_claims(filter_facts(candidate_facts(logical,claim_receipt),consistency),lane="candidate_facts")
        derived=strip_controls(derived)
        self._phase(trace, "logic", "working_memory", "logic", 0.86, f"Evaluated {logical['fired_rules']} matching data rules over memory, world-state and active facts.")
        self._phase(trace, "causal", "logic", "causal_reasoning", 0.68, "Inspected structured causal claims; association and precedence do not establish causation.")
        self._phase(trace, "world_model", "causal_reasoning", "world_model", 0.67, "Used explicit World Model state as read-only evidence for consequence reasoning.")
        self._phase(trace, "prediction", "world_model", "prediction", 0.72, "Produced an expectation lane while preserving explicit prediction records for later outcome comparison.")
        self._phase(trace, "simulation", "prediction", "simulation", 0.74, "Forwarded predictions into non-executing scenario simulation.")
        self._phase(trace, "uncertainty", "logic", "uncertainty", 0.66, "Carried confidence, prediction calibration and missing-evidence signals into arbitration.")

        risks = ["Planning support is an uncalibrated policy bound; no independent factual confidence is established."]
        if consistency["review_hold"]:
            risks.append("Invalid intermediate dependencies are held along with their downstream conclusions.")
        if causal_guard["review_hold"]:
            risks.append("Structured causal claims require independent evidence and confounder review; no cause verified.")
        if counterexamples["review_hold"]:
            risks.append("Opposing evidence or incomplete counterexample review requires an explicit hold.")
        if claim_receipt["unsupported_applied_keys"]:
            risks.append("Unsupported material derivations are held; obtain admissible evidence before plan escalation.")
        if contradiction_graph["count"]:
            risks.append("Competing typed claims remain unresolved; both origins are retained, and no automatic winner is selected.")
        if logical["contradiction_guard"]["all_rule_derivations_held"]:
            risks.append("Rule derivations are held because conflicting proposals were detected.")
        if any(sum(v.values()) for v in budget_receipt["omitted"].values()):
            risks.append("Optional context was omitted by the bounded allocation; mandatory constraints remain intact.")
        if relationship_grounding["held_claim_count"] or world_context.get("relationship_grounding",{}).get("candidate_edges_held"):
            risks.append("Unreviewed relationship claims are held; scoped declaration review is required.")
        if identity_grounding["held_claim_count"]:
            risks.append("Structured identity claims remain unresolved; scoped identity confirmation is required.")
        risk = str(derived.get("risk_level") or "unknown").lower()
        if risk in {"high", "critical"}:
            risks.append(f"Observed risk level is {risk}.")
        if derived.get("needs_more_evidence"):
            risks.append("Logic Fabric requested more evidence because confidence is low.")
        if not memory_matches:
            risks.append("No related durable memory was retrieved for this goal.")
        if world_error >= 0.45:
            risks.append(f"World Model historical prediction error is {world_error:.2f}; current model confidence was calibrated downward.")
        open_predictions = int(world_summary.get("open_predictions") or 0)
        if world_context["freshness"]["refresh_requested"]:
            risks.append("World Model has historical, expired or incomplete evidence; refresh is needed before current-state reliance.")
        if open_predictions:
            risks.append(f"World Model has {open_predictions} unresolved prediction(s); their outcomes are not yet learning evidence.")

        plan = [
            "Maintain the goal, provenance and relevant observations in working memory.",
            "Use retrieved memory and rule-derived facts as evidence, not as unquestioned truth.",
            "Use selected World Model entities as read-only evidence; unreviewed relationship edges remain held.",
            "Compare predicted and counterfactual consequences before selecting a candidate plan.",
        ]
        if differentiated_matches:
            plan.append(f"Preserve provenance for {differentiated_matches} differentiated memory record(s) used during recall.")
        if world_context["freshness"]["refresh_requested"]:
            plan.append("Request fresh source observations; no refresh or external action has been dispatched.")
        if world_context["relevant_entities"]:
            plan.append(f"Preserve references to {len(world_context['relevant_entities'])} relevant World Model entity record(s) used during reasoning.")
        if derived.get("needs_more_evidence") or claim_receipt["unsupported_applied_keys"]:
            plan.append("Collect additional evidence before elevating the candidate action.")
        if derived.get("requires_human_approval", True):
            plan.append("Hold any external action behind the owner/approval gate.")
        plan.append("Record observed outcomes so prediction error, Evaluation, Reward and Learning can adapt future retrieval and model confidence.")

        # Replace speculative planning steps with the bounded clarification checklist.
        conditional=information_steps(information)
        if conditional is not None:
            plan=conditional
            risks.append("Prerequisites are unresolved; only a conditional evidence-review plan is available.")
        elif not abstention["candidate_review_permitted"]:
            plan=["Abstain from a substantive conclusion; review the available evidence and its limitations.",
                  "Keep the result conditional and request authorized evidence before reconsidering."]
            risks.append("Abstention policy withheld substantive candidate review.")
        self._phase(trace, "planning", "simulation", "planning", 0.70, f"Built {len(plan)} candidate planning steps.")
        self._phase(trace, "decision", "planning", "decision", 0.70, "Arbitrated candidate plan state using goal, memory, world evidence, uncertainty and constraints.")
        self._phase(trace, "safety", "decision", "safety", 0.94, "Applied the explicit non-execution and owner-approval boundary.")
        self._phase(trace, "evaluation", "safety", "evaluation", 0.64, "Prepared confidence, risks and candidate plan for outcome comparison.")
        self._phase(trace, "reward", "evaluation", "reward", 0.50, "Opened the value/reward lane; real reinforcement waits for observed outcome feedback.")
        self._phase(trace, "learning", "reward", "learning", 0.52, "Prepared the learning lane without claiming success before feedback.")
        self._phase(trace, "consolidation", "learning", "consolidation", 0.48, "Prepared memory consolidation; durable cycle learning waits for an outcome signal.")

        result = {
            "schema": SCHEMA,
            "cycle_id": cycle_id,
            "runtime_context": current_context().receipt(),
            "lineage": {"correlation_id": current_context().run_id, "operation_id": cycle_id,
                        "parent_operation_id": None, "external_dispatch_performed": False},
            "goal": goal,
            "observations": observations,
            "constraints": constraints,
            "memory_recall": memory_recall,
            "world_context": world_context,
            "associative_reasoning": reasoning,
            "logic": logical,
            "evidence": evidence,
            "contradiction_graph": contradiction_graph,
            "uncertainty": uncertainty,
            "context_manifest": manifest,
            "context_budget": budget_receipt,
            "identity_grounding": identity_grounding,
            "relationship_grounding": relationship_grounding,
            "candidate_plan": plan,
            "risks": risks,
            "confidence": confidence,
            "trace": trace,
            "action": {
                "status": "candidate_only",
                "requires_human_approval": True,
                "may_execute": False,
                "external_execution_performed": False,
            },
            "feedback_expected": True,
            "world_state_mutated": False,
        }
        checkpoint()
        enter_stage("verification")
        journal.advance("verification",cycle_id)
        verify_cycle_ledger(result)
        checkpoint()
        verify_cycle_alternatives(result)
        checkpoint()
        verify_cycle_causality(result)
        checkpoint()
        verify_cycle_steps(result)
        checkpoint()
        verify_cycle_replay(result)
        verify_cycle_termination(result)
        verify_cycle_cache(result)
        checkpoint()
        verify_cycle_constraints(result)
        checkpoint()
        verify_cycle_numerics(result)
        checkpoint()
        verify_cycle_temporal(result)
        checkpoint()
        verify_cycle_calibration(result)
        checkpoint()
        verify_cycle_boundary(result)
        checkpoint()
        verify_cycle_selection(result)
        checkpoint()
        verify_cycle_fallback(result)
        checkpoint()
        evidence["model_response_validation"]=assess_model_response(result)
        verify_cycle_model_response(result)
        checkpoint()
        evidence["conclusion_revision"]=conclusion_snapshot(result)
        verify_cycle_revision(result)
        evidence["long_context_preservation"]=check_long_context(result)
        verify_cycle_long_context(result)
        evidence["evidence_rationale"]=build_rationale(result)
        verify_cycle_rationale(result)
        verify_cycle_domain(result)
        verify_cycle_intent(result)
        verify_cycle_goals(result)
        verify_cycle_arbitration(result)
        evidence["independent_self_check"]=assess_self_check(result)
        verify_cycle_goal(result)
        verify_cycle_decomposition(result)
        verify_cycle_completion(result)
        verify_cycle_handoff(result)
        verify_cycle_plan_graph(result)
        verify_cycle_branches(result)
        verify_cycle_parallel(result)
        verify_cycle_deadlines(result)
        verify_cycle_horizon(result)
        verify_cycle_preferences(result)
        verify_cycle_plan_alternatives(result)
        verify_cycle_feasibility(result)
        verify_cycle_impact(result)
        verify_cycle_risk(result)
        verify_cycle_rollback(result)
        verify_cycle_scope(result)
        verify_cycle_validity(result)
        verify_cycle_timing(result)
        verify_cycle_resources(result)
        verify_cycle_optimization(result)
        verify_cycle_sufficiency(result)
        evidence["decision_outcome"]=cycle_outcome(result)
        verify_cycle_outcome(result)
        evidence["planning_replay"]=capture_planning_replay(result)
        evidence["plan_revision"]=plan_revision_snapshot(result)
        verify_cycle_plan_revision(result)
        verify_cycle_self_check(result)
        evidence["structured_inference"]=build_inference(result)
        verify_cycle_inference(result)
        checkpoint()
        result["context_compression"]=compress_context(result)
        verify_context(result,result["context_compression"])
        verify_candidate(result,current_context().run_id)
        checkpoint()
        enter_stage("disposition")
        verify_current_cycle(self,result,require_registered=False)
        recheck_domain()
        now = _now()
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            checkpoint()
            # A committed owner denial must stop unchanged candidate publication,
            # including fresh run IDs, before any completed-cycle row is inserted.
            try:
                rejections.require_candidate_admission(con,result)
            except PermissionError as exc:
                from services.fabric.msc_context_manifest import ContextHold
                raise ContextHold([str(exc)]) from None
            result["cognitive_lifecycle"]=journal.advance("disposition",cycle_id,con=con)
            sequence = con.execute("INSERT INTO cognitive_causal_sequence(operation_id,operation,parent_cycle_id) VALUES(?,'cycle',NULL)", (cycle_id,)).lastrowid
            result["causal_order"] = {"sequence": sequence, "scope": "native_cycle_store", "wall_time_is_order": False}
            expected_row = candidate_row(result, now)
            con.execute("INSERT INTO cognitive_cycles VALUES(?,?,?,?,?,?)", expected_row)
            source_withdrawal.register(con,cycle_id,evidence["source_dependency_registry"])
            revision_ledger.register(con,result)
            outcome_journal.append_original(con,result)
            verify_candidate_store(con, result, expected_row)
            checkpoint()
        return {"ok": True, "cycle": result, "created_at": now}

    @contextual("cycle")
    @arbitrate_cognitive_write
    def withdraw_reasoning_source(self,lane,reference,token):
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            result=source_withdrawal.withdraw(con,lane,reference,token,datetime.now(timezone.utc))
        # Physical eviction is conservative; retrieval also checks the durable fence.
        from services.fabric.msc_replay_cache import evict_shared
        evict_shared()
        return result

    @contextual("cycle")
    @arbitrate_cognitive_write
    def withdraw_reasoning_sources(self,entries):
        """Owner-granted multi-reference withdrawal; no public or provider route."""
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            result=source_withdrawal.withdraw_many(con,entries,datetime.now(timezone.utc))
        # Commit the entire batch before discarding shared entries. Other
        # processes and completed-candidate caches recheck the durable fence.
        from services.fabric.msc_replay_cache import evict_shared
        evict_shared()
        return result

    @contextual("cycle")
    @arbitrate_cognitive_write
    def backfill_reasoning_source_index(self,*,after="",limit=32):
        from services.fabric.msc_context_manifest import current_cache_grant
        if not explicit_scope() or current_cache_grant() is None:
            raise PermissionError("explicit_reasoning_scope_required")
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            result=source_withdrawal.backfill(con,after=after,limit=limit)
            if current_cache_grant() is None:
                raise PermissionError("explicit_reasoning_scope_required")
            return result

    def withdrawn_source_dependents(self,lane,reference,*,after="",limit=8):
        with self._lock,self._connect() as con:
            con.execute("BEGIN")
            return source_withdrawal.affected(con,lane,reference,after=after,limit=limit)

    @contextual("feedback")
    @arbitrate_cognitive_write
    def feedback(self, *, cycle_id: str, outcome: str, score: float, notes: str = "") -> dict[str, Any]:
        cycle_id = str(cycle_id or "").strip()
        outcome = str(outcome or "").strip()[:240]
        if not cycle_id:
            raise ValueError("cycle_id is required")
        if not outcome:
            raise ValueError("outcome is required")
        score = float(score)
        if not math.isfinite(score):
            raise ValueError("invalid_decision_feedback_score")
        score = max(-1.0, min(1.0, score))
        notes = str(notes or "").strip()[:5000]
        with self._lock, self._connect() as con:
            row = con.execute("SELECT goal,result_json FROM cognitive_cycles WHERE cycle_id=?", (cycle_id,)).fetchone()
            if not row:
                raise ValueError("cycle not found")
            stored = json.loads(row["result_json"])
            run_id = (stored.get("runtime_context") or {}).get("run_id")
            stages = read_receipts(con,run_id)
            if (stored.get("cognitive_lifecycle") is not None or stages) and (
                stages.get("core",{}).get("status")!="candidate_complete" or
                ("executive" in stages and stages["executive"].get("status")!="candidate_complete")
            ):
                raise ValueError("cognitive_cycle_incomplete")
            feedback_id = str(uuid.uuid4())
            now = _now()
            sequence = con.execute("INSERT INTO cognitive_causal_sequence(operation_id,operation,parent_cycle_id) VALUES(?,'feedback',?)", (feedback_id, cycle_id)).lastrowid
            con.execute("INSERT INTO cognitive_feedback VALUES(?,?,?,?,?,?)", (feedback_id, cycle_id, outcome, score, notes, now))
            con.execute("INSERT INTO cognitive_feedback_context(feedback_id,context_json) VALUES(?,?)",
                        (feedback_id, json.dumps(current_context().receipt(), sort_keys=True)))
            if stored.get("evidence",{}).get("plan_graph",{}).get("declared") is True:
                verify_context(stored,stored["context_compression"])
                receipt=decision_feedback.reported(con,stored,feedback_id,score,now)
                return {"ok":True,"feedback_id":feedback_id,"cycle_id":cycle_id,"score":score,
                    "runtime_context":current_context().receipt(),"created_at":now,
                    "learned_memory_id":None,"memory_v2_id":None,"decision_feedback":receipt,
                    "causal_order":{"sequence":sequence,"scope":"native_cycle_store","parent_cycle_id":cycle_id,"wall_time_is_order":False},
                    "lineage":{"correlation_id":current_context().run_id,"operation_id":feedback_id,
                        "parent_operation_id":cycle_id,"parent_correlation_id":run_id,"external_dispatch_performed":False}}

        importance = min(0.95, 0.45 + abs(score) * 0.45)
        learned = self.fabric.learn(
            subject=f"Cycle outcome: {row['goal'][:180]}",
            content=f"Outcome: {outcome}. Feedback score: {score:+.2f}. {notes}".strip(),
            tags=["cycle-feedback", "evaluation", "reward", "outcome", "positive" if score >= 0 else "negative"],
            importance=importance,
        )
        memory_v2_id = None
        if self.memory is not None:
            encoded = self.memory.encode(
                kind="episodic",
                subject=f"Cycle outcome: {row['goal'][:180]}",
                content=f"Outcome: {outcome}. Feedback score: {score:+.2f}. {notes}".strip(),
                tags=["cycle-feedback", "evaluation", "reward", "outcome", "positive" if score >= 0 else "negative"],
                importance=importance,
                confidence=min(0.98, 0.70 + abs(score) * 0.25),
                source_kind="cognitive-cycle-feedback",
                source_ref=cycle_id,
            )["memory"]
            memory_v2_id = encoded["memory_id"]
        signal_strength = min(0.95, 0.55 + abs(score) * 0.35)
        self.fabric.pulse("evaluation", "reward", strength=signal_strength, kind="outcome-value",
                          payload={"cycle_id": cycle_id, "feedback_id": feedback_id, "score": score})
        self.fabric.pulse("reward", "learning", strength=signal_strength, kind="reinforcement",
                          payload={"cycle_id": cycle_id, "feedback_id": feedback_id, "score": score})
        self.fabric.pulse("learning", "consolidation", strength=importance, kind="consolidate-feedback",
                          payload={"cycle_id": cycle_id, "memory_id": memory_v2_id or learned["memory"]["memory_id"]})
        self.fabric.pulse("consolidation", "semantic_memory", strength=importance, kind="store-feedback",
                          payload={"cycle_id": cycle_id, "memory_id": memory_v2_id or learned["memory"]["memory_id"]})
        return {
            "ok": True,
            "feedback_id": feedback_id,
            "lineage": {"correlation_id": current_context().run_id, "operation_id": feedback_id,
                        "parent_operation_id": cycle_id,
                        "parent_correlation_id": (json.loads(row["result_json"]).get("runtime_context") or {}).get("run_id"),
                        "external_dispatch_performed": False},
            "causal_order": {"sequence": sequence, "scope": "native_cycle_store", "parent_cycle_id": cycle_id, "wall_time_is_order": False},
            "runtime_context": current_context().receipt(),
            "cycle_id": cycle_id,
            "score": score,
            "learned_memory_id": learned["memory"]["memory_id"],
            "memory_v2_id": memory_v2_id,
            "created_at": now,
        }

    def record_conclusion_comparison(self, previous, current):
        """Internal explicit comparison of already supplied, admitted snapshots.
        No new HTTP route, implicit historical discovery or source grant.
        """
        if not explicit_scope():
            raise PermissionError("explicit_reasoning_scope_required")
        comparison=compare_conclusions(previous,current)
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            sequences=[]
            stored_cycles=[]
            for cycle in (previous,current):
                row=con.execute("SELECT c.result_json,s.sequence FROM cognitive_cycles c JOIN cognitive_causal_sequence s ON s.operation_id=c.cycle_id AND s.operation='cycle' WHERE c.cycle_id=?",
                    (cycle["cycle_id"],)).fetchone()
                if row is None:
                    raise ValueError("conclusion_revision_unavailable")
                stored=json.loads(row["result_json"])
                if (stored["context_manifest"]["scope_admission_checked"] is not True
                        or verify_cycle_revision(stored)!=verify_cycle_revision(cycle)):
                    raise ValueError("conclusion_revision_unavailable")
                verify_context(stored,stored["context_compression"])
                stages=read_receipts(con,stored["runtime_context"]["run_id"])
                if stages.get("core",{}).get("status")!="candidate_complete" or ("executive" in stages and stages["executive"]["status"]!="candidate_complete"):
                    raise ValueError("conclusion_revision_incomplete")
                sequences.append(row["sequence"])
                stored_cycles.append(stored)
            if sequences[0]>=sequences[1]:
                raise ValueError("conclusion_revision_order_invalid")
            con.execute("INSERT OR IGNORE INTO cognitive_conclusion_comparisons VALUES(?,?,?,?,?)",
                (comparison["comparison_sha256"],comparison["previous_cycle_id"],comparison["current_cycle_id"],json.dumps(comparison,sort_keys=True),_now()))
        return comparison

    @contextual("cycle")
    @arbitrate_cognitive_write
    def record_plan_supersession(self, previous, current, reason):
        """Internal review-only linkage of completed, explicitly supplied cycles."""
        if not explicit_scope():
            raise PermissionError("explicit_reasoning_scope_required")
        receipt=supersede_plans(previous,current,reason)
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            sequences=[]
            stored_cycles=[]
            for cycle in (previous,current):
                row=con.execute("SELECT c.result_json,s.sequence FROM cognitive_cycles c JOIN cognitive_causal_sequence s ON s.operation_id=c.cycle_id AND s.operation='cycle' WHERE c.cycle_id=?",
                    (cycle["cycle_id"],)).fetchone()
                if row is None:
                    raise ValueError("plan_revision_unavailable")
                stored=json.loads(row["result_json"])
                if ("plan_revision" not in stored.get("evidence",{}) or
                        stored["context_manifest"]["scope_admission_checked"] is not True or
                        verify_cycle_plan_revision(stored)!=verify_cycle_plan_revision(cycle)):
                    raise ValueError("plan_revision_unavailable")
                if any(key not in cycle or canonical(cycle[key])!=canonical(value) for key,value in stored.items()):
                    raise ValueError("plan_revision_original_cycle_mismatch")
                revision_ledger.verify_registered(con,stored)
                verify_context(stored,stored["context_compression"])
                verify_cycle_plan_graph(stored)
                verify_cycle_plan_alternatives(stored)
                verify_cycle_feasibility(stored)
                if "plan_impact" in stored["evidence"]:
                    verify_cycle_impact(stored)
                if "plan_timing" in stored["evidence"]:
                    verify_cycle_timing(stored)
                if "plan_resources" in stored["evidence"]:
                    verify_cycle_resources(stored)
                if "evidence_sufficiency" in stored["evidence"]:
                    verify_cycle_sufficiency(stored)
                if "decision_outcome" in stored["evidence"]:
                    verify_cycle_outcome(stored)
                if "goal_arbitration" in stored["evidence"]:
                    verify_cycle_arbitration(stored)
                if "plan_preferences" in stored["evidence"]:
                    verify_cycle_preferences(stored)
                if "plan_optimization" in stored["evidence"]:
                    verify_cycle_optimization(stored)
                if "plan_risk" in stored["evidence"]:
                    verify_cycle_risk(stored)
                if "plan_rollback" in stored["evidence"]:
                    verify_cycle_rollback(stored)
                if "decision_scope" in stored["evidence"]:
                    verify_cycle_scope(stored)
                if "decision_validity" in stored["evidence"]:
                    verify_cycle_validity(stored)
                if "plan_branches" in stored["evidence"]:
                    verify_cycle_branches(stored)
                if "parallel_plan" in stored["evidence"]:
                    verify_cycle_parallel(stored)
                if "deadline_feasibility" in stored["evidence"]:
                    verify_cycle_deadlines(stored)
                if "planning_horizon" in stored["evidence"]:
                    verify_cycle_horizon(stored)
                stages=read_receipts(con,stored["runtime_context"]["run_id"])
                if stages.get("core",{}).get("status")!="candidate_complete" or ("executive" in stages and stages["executive"]["status"]!="candidate_complete"):
                    raise ValueError("plan_revision_incomplete")
                sequences.append(row["sequence"])
                stored_cycles.append(stored)
            # Callers cannot substitute a changed client snapshot for the durable originals.
            receipt=supersede_plans(*stored_cycles,reason)
            if sequences[0]>=sequences[1]:
                raise ValueError("plan_revision_order_invalid")
            existing=con.execute("SELECT previous_cycle_id,current_cycle_id,supersession_sha256,receipt_json FROM cognitive_plan_supersessions WHERE previous_cycle_id=? OR current_cycle_id=?",
                (receipt["previous_cycle_id"],receipt["current_cycle_id"])).fetchall()
            if existing:
                if len(existing)!=1:
                    raise ValueError("plan_supersession_conflict")
                saved=json.loads(existing[0]["receipt_json"])
                prior={k:v for k,v in saved.items() if k!="selective_replan"}
                if (prior!=receipt or (existing[0]["previous_cycle_id"],existing[0]["current_cycle_id"],existing[0]["supersession_sha256"])
                    !=(receipt["previous_cycle_id"],receipt["current_cycle_id"],receipt["supersession_sha256"])):
                    raise ValueError("plan_supersession_conflict")
                if "selective_replan" in saved and saved["selective_replan"]!=replanning.checked(con,*stored_cycles):
                    raise ValueError("selective_replan_receipt_mismatch")
                return saved
            verify_current_cycle(self,stored_cycles[1])
            require_current_validity(stored_cycles[1],datetime.now(timezone.utc))
            for stored in stored_cycles:
                cancellation.require_active(con,stored["cycle_id"])
                pause_control.require_unpaused(con,stored["cycle_id"])
            receipt={**receipt,"selective_replan":replanning.checked(con,*stored_cycles)}
            corrections.require_not_corrected(con,receipt["previous_cycle_id"])
            corrections.require_not_corrected(con,receipt["current_cycle_id"])
            if con.execute("SELECT 1 FROM cognitive_decision_corrections WHERE current_cycle_id=?",(receipt["current_cycle_id"],)).fetchone():
                raise PermissionError("decision_correction_supersession_conflict")
            con.execute("INSERT INTO cognitive_plan_supersessions VALUES(?,?,?,?,?)",
                (receipt["previous_cycle_id"],receipt["current_cycle_id"],receipt["supersession_sha256"],json.dumps(receipt,sort_keys=True),_now()))
            reservations.release(con,receipt["previous_cycle_id"],"superseded",datetime.now(timezone.utc))
        return receipt

    @contextual("cycle")
    @arbitrate_cognitive_write
    def _plan_review(self, headers, body, *, record, rejection_recording=False, operation_key=None, cancellation_recording=False, pause_recording=False, divergence_diagnostic=False):
        """Internal only: bind review to a stored completed candidate, never dispatch."""
        from datetime import datetime, timezone
        if not explicit_scope():
            raise PermissionError("explicit_reasoning_scope_required")
        grant=authorize_plan_review(headers,body)
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",
                            (grant["cycle_id"],)).fetchone()
            if row is None:
                raise PermissionError("plan_review_revision_unavailable")
            stored=json.loads(row["result_json"])
            if ("plan_impact" not in stored.get("evidence",{}) or
                "plan_revision" not in stored["evidence"]):
                raise PermissionError("plan_review_revision_unavailable")
            verify_context(stored,stored["context_compression"])
            verify_cycle_plan_graph(stored)
            verify_cycle_plan_alternatives(stored)
            verify_cycle_feasibility(stored)
            verify_cycle_impact(stored)
            if "plan_timing" in stored["evidence"]:
                verify_cycle_timing(stored)
            if "plan_resources" in stored["evidence"]:
                verify_cycle_resources(stored)
            if "evidence_sufficiency" in stored["evidence"]:
                verify_cycle_sufficiency(stored)
            if "decision_outcome" in stored["evidence"]:
                verify_cycle_outcome(stored)
            if "goal_arbitration" in stored["evidence"]:
                verify_cycle_arbitration(stored)
            if "plan_preferences" in stored["evidence"]:
                verify_cycle_preferences(stored)
            if "plan_optimization" in stored["evidence"]:
                verify_cycle_optimization(stored)
            if "plan_risk" in stored["evidence"]:
                verify_cycle_risk(stored)
            if "plan_rollback" in stored["evidence"]:
                verify_cycle_rollback(stored)
            if "decision_scope" in stored["evidence"]:
                verify_cycle_scope(stored)
            if "plan_branches" in stored["evidence"]:
                verify_cycle_branches(stored)
            if "parallel_plan" in stored["evidence"]:
                verify_cycle_parallel(stored)
            if "deadline_feasibility" in stored["evidence"]:
                verify_cycle_deadlines(stored)
            if "planning_horizon" in stored["evidence"]:
                verify_cycle_horizon(stored)
            if "completion_aggregation" in stored["evidence"]:
                verify_cycle_completion(stored)
            if "manual_handoff" in stored["evidence"]:
                verify_cycle_handoff(stored)
            if "planning_replay" in stored["evidence"]:
                verify_cycle_planning_replay(stored)
            require_current_validity(stored,datetime.now(timezone.utc))
            verify_cycle_plan_revision(stored)
            revision_ledger.verify_registered(con,stored)
            if divergence_diagnostic:
                if record or operation_key is not None or rejection_recording or cancellation_recording or pause_recording:
                    raise ValueError("divergence_diagnostic_review_only")
            else:
                verify_current_cycle(self,stored)
                recheck_live_scope(self,stored)
            stages=read_receipts(con,stored["runtime_context"]["run_id"])
            if stages.get("core",{}).get("status")!="candidate_complete" or ("executive" in stages and stages["executive"]["status"]!="candidate_complete"):
                raise PermissionError("plan_review_revision_incomplete")
            current=authorize_plan_review(headers,body)
            if current!=grant:
                raise PermissionError("plan_review_grant_changed")
            require_current_validity(stored,datetime.now(timezone.utc))
            receipt=plan_review_receipt(stored,current)
            corrections.require_current_chain(con,stored["cycle_id"])
            if not cancellation_recording or record:
                cancellation.require_active(con,stored["cycle_id"])
            if record or not (pause_recording or cancellation_recording):
                pause_control.require_unpaused(con,stored["cycle_id"])
            if not rejection_recording or record:
                rejections.require_not_rejected(con,stored)
            now=datetime.now(timezone.utc)
            if operation_key is None:
                return store_or_check_plan_review(con,receipt,record=record,now=now)
            if not record or rejection_recording:
                raise ValueError("decision_operation_record_only")
            binding=decision_operations.bind(operation_key,"record_plan_review",receipt,{})
            def reconcile(result):
                if result!=store_or_check_plan_review(con,receipt,record=False,now=now):
                    raise ValueError("decision_operation_native_receipt_mismatch")
            def finalize(_):
                finished=datetime.now(timezone.utc)
                if authorize_plan_review(headers,body,now=finished)!=current:
                    raise PermissionError("plan_review_grant_changed")
                require_current_validity(stored,finished)
                local_postconditions.require_verified(con,binding,stored,receipt,finished)
            return decision_operations.atomic_local(con,binding,
                lambda:store_or_check_plan_review(con,receipt,record=True,now=now),reconcile,now,finalize=finalize)

    def record_plan_review(self, headers, body, *, operation_key=None):
        return self._plan_review(headers,body,record=True,operation_key=operation_key)

    def recheck_plan_review(self, headers, body):
        return self._plan_review(headers,body,record=False)

    @contextual("cycle")
    @arbitrate_cognitive_write
    def inspect_execution_preconditions(self,headers,body,*,evidence_attestations=None):
        """Native transaction-bound *review*, never an execution grant."""
        from time import monotonic_ns
        review_started=monotonic_ns()
        if not explicit_scope():
            raise PermissionError("execution_preflight_scope_required")
        review=self._plan_review(headers,body,record=False)
        grant=authorize_plan_review(headers,body)
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",
                (review["cycle_id"],)).fetchone()
            if row is None:
                raise PermissionError("execution_preflight_cycle_unavailable")
            stored=json.loads(row[0])
            if authorize_plan_review(headers,body)!=grant:
                raise PermissionError("execution_preflight_operator_grant_changed")
            from services.fabric import msc_planning_horizon as native_horizon
            review_budget=native_horizon.ReviewBudget(stored,review_started)
            review_budget.check("same_store_fence")
            now=datetime.now(timezone.utc)
            result=exec_preconditions.check_same_store_fence(con,self,stored,review,now)
            from services.fabric import msc_live_plan_feasibility as live_feasibility
            review_budget.check("native_feasibility")
            live=live_feasibility.inspect(con,self,stored,review,now,review_deadline=review_budget.deadline_seconds())
            from services.fabric import msc_live_plan_impact as live_impact
            review_budget.check("native_impact")
            impact=live_impact.inspect(con,self,stored,review,datetime.now(timezone.utc),review_deadline=review_budget.deadline_seconds())
            from services.fabric import msc_evidence_attestations as corroboration
            signed=[] if evidence_attestations is None else evidence_attestations
            review_budget.check("evidence_corroboration")
            evidence_report=corroboration.inspect(stored,review,signed,datetime.now(timezone.utc))
            # A probe is a transient observation; never cache or modify the
            # immutable plan revision. Recheck the existing grant and source
            # fences after potentially slow native resource/store reads.
            if authorize_plan_review(headers,body)!=grant or plan_review_receipt(stored,grant)!=review:
                raise PermissionError("execution_preflight_operator_grant_changed")
            finished=datetime.now(timezone.utc)
            require_current_validity(stored,finished)
            store_or_check_plan_review(con,review,record=False,now=finished)
            verify_current_cycle(self,stored)
            review_budget.check("impact_recheck")
            live_impact.recheck_return(impact,datetime.now(timezone.utc),engine=self,cycle=stored,review=review,review_deadline=review_budget.deadline_seconds())
            finished=datetime.now(timezone.utc)
            if authorize_plan_review(headers,body,now=finished)!=grant:
                raise PermissionError("execution_preflight_operator_grant_changed")
            require_current_validity(stored,finished)
            store_or_check_plan_review(con,review,record=False,now=finished)
            if corroboration.inspect(stored,review,signed,finished)!=evidence_report:
                raise PermissionError("execution_preflight_evidence_attestation_changed")
            verify_current_cycle(self,stored)
            from services.fabric import msc_parallel_plan as native_parallel
            from services.fabric import msc_branch_failure_isolation as native_isolation
            from services.fabric import msc_deadline_feasibility as native_deadlines
            review_budget.check("branch_isolation")
            state=checkpoints.recovery(con,stored) if checkpoints.load(con,stored) is not None else None
            isolation=native_isolation.live_review(stored,review,live,impact,state["uncertainties"] if state else [])
            parallel=native_parallel.native_review_waves(stored,review,impact,isolation=isolation,feasibility=live)
            from services.fabric.msc_completion_aggregation import current_review as current_completion_review
            review_budget.check("deadline_projection")
            deadline=native_deadlines.live_review(stored,review,parallel,datetime.now(timezone.utc),feasibility=live)
            review_budget.check("completion_rollup")
            completion=current_completion_review(stored,state,isolation,parallel=parallel,deadline=deadline)
            finished=datetime.now(timezone.utc)
            if authorize_plan_review(headers,body,now=finished)!=grant:
                raise PermissionError("execution_preflight_operator_grant_changed")
            require_current_validity(stored,finished)
            store_or_check_plan_review(con,review,record=False,now=finished)
            verify_current_cycle(self,stored)
            budget=review_budget.finish(stored)
            return {**result,"live_step_feasibility":live,"live_plan_impact":impact,"live_evidence_corroboration":evidence_report,
                "live_parallel_review":parallel,"live_branch_isolation":isolation,"live_deadline_review":deadline,"live_horizon_budget":budget,"live_completion_review":completion}


    @contextual("cycle")
    @arbitrate_cognitive_write
    def attest_owner_plan_preferences(self,headers,body):
        """Authenticated current preference record, never execution approval."""
        if not explicit_scope():
            raise PermissionError("owner_preference_scope_required")
        grant=owner_preferences.owner_authorize(headers,body)
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",
                (grant["cycle_id"],)).fetchone()
            if row is None:
                raise PermissionError("owner_preference_cycle_unavailable")
            stored=json.loads(row[0])
            revision_ledger.verify_registered(con,stored)
            verify_current_cycle(self,stored)
            verify_cycle_preferences(stored)
            cancellation.require_active(con,stored["cycle_id"])
            pause_control.require_unpaused(con,stored["cycle_id"])
            corrections.require_not_corrected(con,stored["cycle_id"])
            rejections.require_not_rejected(con,stored)
            require_current_validity(stored,datetime.now(timezone.utc))
            if owner_preferences.owner_authorize(headers,body)!=grant:
                raise PermissionError("owner_preference_grant_changed")
            return owner_preferences.attest(con,stored,grant,datetime.now(timezone.utc))

    @contextual("cycle")
    @arbitrate_cognitive_write
    def inspect_owner_preference_history(self,headers,body):
        if not explicit_scope():
            raise PermissionError("owner_preference_scope_required")
        grant=owner_preferences.owner_authorize(headers,body)
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",(grant["cycle_id"],)).fetchone()
            if row is None:
                raise PermissionError("owner_preference_cycle_unavailable")
            stored=json.loads(row[0])
            revision_ledger.verify_registered(con,stored)
            cancellation.require_active(con,stored["cycle_id"])
            pause_control.require_unpaused(con,stored["cycle_id"])
            corrections.require_not_corrected(con,stored["cycle_id"])
            rejections.require_not_rejected(con,stored)
            verify_current_cycle(self,stored)
            now=datetime.now(timezone.utc)
            require_current_validity(stored,now)
            report=owner_preferences.history(con,stored,grant,now)
            if owner_preferences.owner_authorize(headers,body)!=grant:
                raise PermissionError("owner_preference_grant_changed")
            require_current_validity(stored,datetime.now(timezone.utc))
            verify_current_cycle(self,stored)
            return report

    @contextual("cycle")
    @arbitrate_cognitive_write
    def record_goal_arbitration(self,headers,body):
        """Operator-authenticated goal conflict choice, without plan dispatch."""
        if not explicit_scope():
            raise PermissionError("goal_arbitration_explicit_scope_required")
        grant=owner_arbitration.owner_authorize(headers,body)
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",
                (grant["cycle_id"],)).fetchone()
            if row is None:
                raise PermissionError("goal_arbitration_cycle_missing")
            stored=json.loads(row[0])
            revision_ledger.verify_registered(con,stored)
            verify_current_cycle(self,stored)
            verify_cycle_arbitration(stored)
            cancellation.require_active(con,stored["cycle_id"])
            pause_control.require_unpaused(con,stored["cycle_id"])
            corrections.require_not_corrected(con,stored["cycle_id"])
            rejections.require_not_rejected(con,stored)
            require_current_validity(stored,datetime.now(timezone.utc))
            stages=read_receipts(con,stored["runtime_context"]["run_id"])
            if stages.get("core",{}).get("status")!="candidate_complete" or (
                "executive" in stages and stages["executive"].get("status")!="candidate_complete"):
                raise PermissionError("goal_arbitration_cycle_incomplete")
            if owner_arbitration.owner_authorize(headers,body)!=grant:
                raise PermissionError("goal_arbitration_grant_changed")
            result=owner_arbitration.record_owner_choice(con,stored["cycle_id"],
                stored["evidence"]["goal_arbitration"],body,grant,datetime.now(timezone.utc))
            return result

    @contextual("cycle")
    @arbitrate_cognitive_write
    def revoke_plan_review(self,headers,body):
        # Revocation must remain possible if the reviewed source was withdrawn.
        if not explicit_scope():
            raise PermissionError("explicit_reasoning_scope_required")
        current=authorize_plan_review(headers,body)
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row=con.execute("SELECT receipt_json FROM cognitive_plan_review_approvals WHERE grant_id=?",
                (current["grant_id"],)).fetchone()
            if row is None:
                raise PermissionError("plan_review_grant_not_recorded")
            receipt=json.loads(row[0])
            if receipt["grant_fingerprint"]!=plan_approvals.digest(current):
                raise PermissionError("plan_review_grant_changed")
            if authorize_plan_review(headers,body)!=current:
                raise PermissionError("plan_review_grant_changed")
            return plan_approvals.revoke(con,receipt,datetime.now(timezone.utc))

    @contextual("cycle")
    @arbitrate_cognitive_write
    def pause_or_resume_plan(self,headers,body,*,expected_pause_sha256=None):
        """Pause review, or reopen review after fresh authorization and source validation."""
        review=self._plan_review(headers,body,record=False,pause_recording=True)
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",(review["cycle_id"],)).fetchone()
            if row is None:
                raise PermissionError("plan_pause_candidate_unavailable")
            stored=json.loads(row[0])
            verify_context(stored,stored["context_compression"])
            cancellation.require_active(con,stored["cycle_id"])
            rejections.require_not_rejected(con,stored)
            corrections.require_not_corrected(con,stored["cycle_id"])
            if expected_pause_sha256 is not None:
                verify_current_cycle(self,stored)
            grant=authorize_plan_review(headers,body)
            if plan_review_receipt(stored,grant)!=review:
                raise PermissionError("plan_review_grant_changed")
            now=datetime.now(timezone.utc)
            require_current_validity(stored,now)
            store_or_check_plan_review(con,review,record=False,now=now)
            revision_ledger.verify_registered(con,stored)
            if expected_pause_sha256 is None:
                return pause_control.pause(con,stored,review,now)
            receipt=pause_control.resume(con,stored,review,expected_pause_sha256,now)
            verify_current_cycle(self,stored)
            finished=datetime.now(timezone.utc)
            if plan_review_receipt(stored,authorize_plan_review(headers,body,now=finished))!=review:
                raise PermissionError("plan_resume_grant_changed")
            require_current_validity(stored,finished)
            store_or_check_plan_review(con,review,record=False,now=finished)
            return receipt

    @contextual("cycle")
    @arbitrate_cognitive_write
    def cancel_plan(self,headers,body,reason):
        review=self._plan_review(headers,body,record=False,cancellation_recording=True)
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",(review["cycle_id"],)).fetchone()
            if row is None:
                raise PermissionError("plan_cancellation_candidate_unavailable")
            stored=json.loads(row[0])
            verify_context(stored,stored["context_compression"])
            grant=authorize_plan_review(headers,body)
            if plan_review_receipt(stored,grant)!=review:
                raise PermissionError("plan_review_grant_changed")
            now=datetime.now(timezone.utc)
            store_or_check_plan_review(con,review,record=False,now=now)
            revision_ledger.verify_registered(con,stored)
            return cancellation.cancel(con,stored,review,reason,now)

    def decision_rejection_inventory(self,cycle_ids):
        """Current local denial overlay for the bounded executive matrix view."""
        if (type(cycle_ids) is not list or len(cycle_ids)>100
            or any(type(cid) is not str or not 1<=len(cid)<=160 for cid in cycle_ids)):
            raise ValueError("decision_rejection_inventory_budget")
        result={}
        with self._lock,self._connect() as con:
            con.execute("BEGIN")
            for cid in dict.fromkeys(cycle_ids):
                try:
                    row=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",(cid,)).fetchone()
                    if row is None:
                        result[cid]="unavailable"
                        continue
                    cycle=json.loads(row[0])
                    if cycle["cycle_id"]!=cid:
                        raise ValueError("decision_rejection_inventory_cycle_changed")
                    pin=revision_ledger.verify_registered(con,cycle)
                    if not pin["declared"] or pin["scope_admitted"] is not True:
                        result[cid]="not_applicable"
                    elif corrections.current_chain_status(con,cid)=="corrected":
                        result[cid]="corrected"
                    else:
                        result[cid]="denied" if rejections.matching(con,cycle) else "not_rejected"
                except (ValueError,TypeError,KeyError,AttributeError,PermissionError,OverflowError,sqlite3.Error):
                    result[cid]="unavailable"
        return result

    @contextual("cycle")
    @arbitrate_cognitive_write
    def reject_decision(self, headers, body, reason):
        """Record an explicit denial using a current existing review attestation."""
        review=self._plan_review(headers,body,record=False,rejection_recording=True)
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",(review["cycle_id"],)).fetchone()
            if row is None:
                raise PermissionError("plan_review_revision_unavailable")
            stored=json.loads(row[0])
            cancellation.require_active(con,stored["cycle_id"])
            pause_control.require_unpaused(con,stored["cycle_id"])
            verify_context(stored,stored["context_compression"])
            current=authorize_plan_review(headers,body)
            if plan_review_receipt(stored,current)!=review:
                raise PermissionError("plan_review_grant_changed")
            now=datetime.now(timezone.utc)
            require_current_validity(stored,now)
            store_or_check_plan_review(con,review,record=False,now=now)
            revision_ledger.verify_registered(con,stored)
            verify_current_cycle(self,stored)
            corrections.require_not_corrected(con,stored["cycle_id"])
            receipt=rejections.record(con,stored,review,reason,now)
            reservations.release(con,stored["cycle_id"],"rejected",now)
            return receipt

    @contextual("cycle")
    @arbitrate_cognitive_write
    def correct_decision(self, previous_cycle_id, headers, body, reason):
        """Append a correction to a stored candidate; no prior outcome is edited."""
        review=self.recheck_plan_review(headers,body)
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            stored_cycles=[]
            sequences=[]
            for cid in (previous_cycle_id,review["cycle_id"]):
                row=con.execute("""SELECT c.result_json,s.sequence FROM cognitive_cycles c
                    JOIN cognitive_causal_sequence s ON s.operation_id=c.cycle_id AND s.operation='cycle'
                    WHERE c.cycle_id=?""",(cid,)).fetchone()
                if row is None:
                    raise PermissionError("decision_correction_candidate_unavailable")
                stored=json.loads(row[0])
                cancellation.require_active(con,stored["cycle_id"])
                pause_control.require_unpaused(con,stored["cycle_id"])
                verify_context(stored,stored["context_compression"])
                verify_cycle_plan_revision(stored)
                verify_cycle_outcome(stored)
                stages=read_receipts(con,stored["runtime_context"]["run_id"])
                if stages.get("core",{}).get("status")!="candidate_complete" or ("executive" in stages and stages["executive"]["status"]!="candidate_complete"):
                    raise PermissionError("decision_correction_candidate_incomplete")
                stored_cycles.append(stored)
                sequences.append(row[1])
            previous,new=stored_cycles
            cancellation.require_active(con,previous["cycle_id"])
            pause_control.require_unpaused(con,previous["cycle_id"])
            cancellation.require_active(con,new["cycle_id"])
            pause_control.require_unpaused(con,new["cycle_id"])
            verify_current_cycle(self,new)
            current=authorize_plan_review(headers,body)
            if plan_review_receipt(new,current)!=review:
                raise PermissionError("plan_review_grant_changed")
            now=datetime.now(timezone.utc)
            require_current_validity(new,now)
            store_or_check_plan_review(con,review,record=False,now=now)
            rejections.require_not_rejected(con,new)
            corrections.require_not_corrected(con,new["cycle_id"])
            revision_ledger.verify_registered(con,previous)
            revision_ledger.verify_registered(con,new)
            replanning.checked(con,previous,new)
            recheck_live_scope(self,new)
            root=corrections.chain_root(con,previous["cycle_id"])
            corrections.verified_chain(con,root)
            receipt=corrections.record(con,previous,new,review,reason,
                previous_sequence=sequences[0],new_sequence=sequences[1],now=now)
            reservations.release(con,previous["cycle_id"],"corrected",now)
            chain=corrections.verified_chain(con,root)
            if not chain or chain[-1]!=receipt:
                raise ValueError("decision_correction_chain_postcondition")
            verify_current_cycle(self,new)
            recheck_live_scope(self,new)
            finished=datetime.now(timezone.utc)
            if plan_review_receipt(new,authorize_plan_review(headers,body,now=finished))!=review:
                raise PermissionError("decision_correction_grant_changed")
            require_current_validity(new,finished)
            store_or_check_plan_review(con,review,record=False,now=finished)
            corrections.verify_invalidations(con,receipt)
            return receipt

    @contextual("cycle")
    @arbitrate_cognitive_write
    def plan_checkpoint_review(self, headers, body, *, uncertain_step_id=None, operation_key=None):
        """Initialize or inspect candidate checkpoints, optionally record uncertainty."""
        review=self.recheck_plan_review(headers,body)
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",(review["cycle_id"],)).fetchone()
            if row is None:
                raise PermissionError("plan_checkpoint_unavailable")
            stored=json.loads(row[0])
            cancellation.require_active(con,stored["cycle_id"])
            pause_control.require_unpaused(con,stored["cycle_id"])
            verify_context(stored,stored["context_compression"])
            current=authorize_plan_review(headers,body)
            if plan_review_receipt(stored,current)!=review:
                raise PermissionError("plan_review_grant_changed")
            now=datetime.now(timezone.utc)
            require_current_validity(stored,now)
            store_or_check_plan_review(con,review,record=False,now=now)
            rejections.require_not_rejected(con,stored)
            corrections.require_current_chain(con,stored["cycle_id"])
            revision_ledger.verify_registered(con,stored)
            def apply():
                result=checkpoints.initialize(con,stored,now)
                if uncertain_step_id is not None:
                    checkpoints.report_uncertain(con,stored,uncertain_step_id,now)
                    result=checkpoints.recovery(con,stored)
                return result
            def finish(result):
                finished=datetime.now(timezone.utc)
                if plan_review_receipt(stored,authorize_plan_review(headers,body,now=finished))!=review:
                    raise PermissionError("checkpoint_review_grant_changed")
                require_current_validity(stored,finished)
                store_or_check_plan_review(con,review,record=False,now=finished)
                return result
            if operation_key is None:
                return finish(apply())
            binding=decision_operations.bind(operation_key,"plan_checkpoint_review",review,{"uncertain_step_id":uncertain_step_id})
            def finalize(operation):
                local_postconditions.require_verified(con,binding,stored,review,datetime.now(timezone.utc))
                finish(operation)
            return decision_operations.atomic_local(con,binding,apply,
                lambda result:decision_operations.reconcile_checkpoints(con,stored,result,uncertain_step_id),now,finalize=finalize)

    @contextual("cycle")
    @arbitrate_cognitive_write
    def compensation_review(self, headers, body, step_id):
        """Register a non-executable compensation review for a stored step."""
        review=self.recheck_plan_review(headers,body)
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",(review["cycle_id"],)).fetchone()
            if row is None:
                raise PermissionError("compensation_candidate_unavailable")
            stored=json.loads(row[0])
            cancellation.require_active(con,stored["cycle_id"])
            pause_control.require_unpaused(con,stored["cycle_id"])
            verify_context(stored,stored["context_compression"])
            verify_current_cycle(self,stored)
            current=authorize_plan_review(headers,body)
            if plan_review_receipt(stored,current)!=review:
                raise PermissionError("plan_review_grant_changed")
            now=datetime.now(timezone.utc)
            require_current_validity(stored,now)
            store_or_check_plan_review(con,review,record=False,now=now)
            rejections.require_not_rejected(con,stored)
            corrections.require_current_chain(con,stored["cycle_id"])
            revision_ledger.verify_registered(con,stored)
            registration=compensation_registry.register(con,stored,step_id,review,now)
            from services.fabric import msc_live_plan_impact as live_impact
            impact=live_impact.inspect(con,self,stored,review,now,compensation_step_id=step_id)
            rehearsal=compensation_registry.native_rehearsal_review(stored,step_id,review,registration,impact)
            finished=datetime.now(timezone.utc)
            if plan_review_receipt(stored,authorize_plan_review(headers,body,now=finished))!=review:
                raise PermissionError("compensation_review_grant_changed")
            require_current_validity(stored,finished)
            store_or_check_plan_review(con,review,record=False,now=finished)
            verify_current_cycle(self,stored)
            live_impact.recheck_return(impact,datetime.now(timezone.utc),engine=self,cycle=stored,review=review)
            finished=datetime.now(timezone.utc)
            if plan_review_receipt(stored,authorize_plan_review(headers,body,now=finished))!=review:
                raise PermissionError("compensation_review_grant_changed")
            require_current_validity(stored,finished)
            store_or_check_plan_review(con,review,record=False,now=finished)
            history=compensation_registry.retain_committed_rehearsal(con,stored,step_id,review,registration,impact,finished)
            return {**registration,"native_rehearsal_review":rehearsal,"isolated_compensation_history":history}

    @contextual("cycle")
    @arbitrate_cognitive_write
    def resource_reservation_review(self, headers, body, *, release_reason=None):
        """Review-only accounting; no native resource allocation."""
        if release_reason is not None and release_reason not in ("cancelled","review_finished"):
            raise ValueError("invalid_reservation_release_reason")
        review=self.recheck_plan_review(headers,body)
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",(review["cycle_id"],)).fetchone()
            if row is None:
                raise PermissionError("reservation_candidate_unavailable")
            stored=json.loads(row[0])
            cancellation.require_active(con,stored["cycle_id"])
            pause_control.require_unpaused(con,stored["cycle_id"])
            verify_context(stored,stored["context_compression"])
            if release_reason is None:
                verify_current_cycle(self,stored)
            grant=authorize_plan_review(headers,body)
            if plan_review_receipt(stored,grant)!=review:
                raise PermissionError("plan_review_grant_changed")
            now=datetime.now(timezone.utc)
            require_current_validity(stored,now)
            store_or_check_plan_review(con,review,record=False,now=now)
            rejections.require_not_rejected(con,stored)
            corrections.require_not_corrected(con,stored["cycle_id"])
            if release_reason is not None:
                return reservations.release(con,stored["cycle_id"],release_reason,now)
            return reservations.reserve(con,stored,review,now,require_host_headroom=True)

    @contextual("cycle")
    @arbitrate_cognitive_write
    def reconcile_resource_reservations(self,limit=50):
        if not explicit_scope():
            raise PermissionError("explicit_reasoning_scope_required")
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            now=datetime.now(timezone.utc)
            expired=reservations.sweep(con,now,limit)
            revoked=reservations.reconcile_revoked(con,now,limit-expired) if expired<limit else 0
            return {"expired_count":expired,"revoked_count":revoked,
                    "physical_capacity_reconciled":False,"execution_allowed":False}

    @contextual("cycle")
    @arbitrate_cognitive_write
    def inspect_effect_divergence(self,headers,body,step_id):
        """Compare a declared intended projection without claiming execution."""
        from services.fabric.msc_context_manifest import ContextHold
        review=self._plan_review(headers,body,record=False,divergence_diagnostic=True)
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",(review["cycle_id"],)).fetchone()
            if row is None:
                raise PermissionError("effect_divergence_candidate_unavailable")
            stored=json.loads(row[0])
            cancellation.require_active(con,stored["cycle_id"])
            pause_control.require_unpaused(con,stored["cycle_id"])
            verify_context(stored,stored["context_compression"])
            grant=authorize_plan_review(headers,body)
            if plan_review_receipt(stored,grant)!=review:
                raise PermissionError("plan_review_grant_changed")
            now=datetime.now(timezone.utc)
            require_current_validity(stored,now)
            store_or_check_plan_review(con,review,record=False,now=now)
            rejections.require_not_rejected(con,stored)
            corrections.require_not_corrected(con,stored["cycle_id"])
            revision_ledger.verify_registered(con,stored)
            source_current=True
            try:
                verify_current_cycle(self,stored)
                recheck_live_scope(self,stored)
            except (ContextHold,ValueError,KeyError,TypeError,OSError,sqlite3.Error):
                source_current=False
            receipt=divergence.inspect(con,self,stored,step_id,review,now,source_current=source_current)
            decision_feedback.observed(con,stored,receipt,now.isoformat())
            checkpoints.recovery(con,stored)
            current=authorize_plan_review(headers,body)
            if plan_review_receipt(stored,current)!=review:
                raise PermissionError("plan_review_grant_changed")
            finished=datetime.now(timezone.utc)
            require_current_validity(stored,finished)
            store_or_check_plan_review(con,review,record=False,now=finished)
            if source_current:
                verify_current_cycle(self,stored)
                recheck_live_scope(self,stored)
            return receipt

    @contextual("cycle")
    @arbitrate_cognitive_write
    def execution_preflight(self, headers, body):
        """Internal non-dispatching preflight; review authentication is not execution authority."""
        review=self.recheck_plan_review(headers,body)
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",
                            (review["cycle_id"],)).fetchone()
            if row is None:
                raise PermissionError("plan_review_revision_unavailable")
            stored=json.loads(row["result_json"])
            cancellation.require_active(con,stored["cycle_id"])
            pause_control.require_unpaused(con,stored["cycle_id"])
            verify_context(stored,stored["context_compression"])
            superseded=con.execute("SELECT 1 FROM cognitive_plan_supersessions WHERE previous_cycle_id=?",
                                   (review["cycle_id"],)).fetchone() is not None
            require_current_validity(stored,datetime.now(timezone.utc))
            if superseded:
                raise PermissionError("execution_preflight_revision_superseded")
            receipt=exec_preconditions.check_same_store_fence(con,self,stored,review,datetime.now(timezone.utc))["preflight"]
            if checkpoints.load(con,stored) is not None:
                recovery=checkpoints.recovery(con,stored)
                if recovery["uncertainties"]:
                    receipt["blockers"]=sorted(set(receipt["blockers"])|{"checkpoint_reconciliation_required"})
                    receipt.pop("precondition_sha256")
                    receipt["precondition_sha256"]=checkpoints.digest(receipt)
            current=authorize_plan_review(headers,body)
            if plan_review_receipt(stored,current)!=review:
                raise PermissionError("plan_review_grant_changed")
            require_current_validity(stored,datetime.now(timezone.utc))
            store_or_check_plan_review(con,review,record=False,now=datetime.now(timezone.utc))
            verify_current_cycle(self,stored)
            recheck_live_scope(self,stored)
            return receipt

    @contextual("cycle")
    @arbitrate_cognitive_write
    def defer_decision(self, headers, body, *, operation_key=None):
        review=self.recheck_plan_review(headers,body)
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",(review["cycle_id"],)).fetchone()
            if row is None:
                raise PermissionError("deferred_candidate_unavailable")
            stored=json.loads(row[0])
            cancellation.require_active(con,stored["cycle_id"])
            pause_control.require_unpaused(con,stored["cycle_id"])
            verify_context(stored,stored["context_compression"])
            verify_cycle_outcome(stored)
            current=authorize_plan_review(headers,body)
            if plan_review_receipt(stored,current)!=review:
                raise PermissionError("plan_review_grant_changed")
            now=datetime.now(timezone.utc)
            store_or_check_plan_review(con,review,record=False,now=now)
            rejections.require_not_rejected(con,stored)
            corrections.require_not_corrected(con,stored["cycle_id"])
            require_current_validity(stored,now)
            if operation_key is None:
                return deferred.enqueue(con,stored,review,now)
            binding=decision_operations.bind(operation_key,"defer_decision",review,{})
            def finalize(_):
                finished=datetime.now(timezone.utc)
                if authorize_plan_review(headers,body,now=finished)!=current:
                    raise PermissionError("plan_review_grant_changed")
                require_current_validity(stored,finished)
                local_postconditions.require_verified(con,binding,stored,review,finished)
            return decision_operations.atomic_local(con,binding,lambda:deferred.enqueue(con,stored,review,now),
                lambda result:decision_operations.reconcile_deferred(con,stored["cycle_id"],result),now,finalize=finalize)

    @contextual("cycle")
    @arbitrate_cognitive_write
    def wake_deferred_decision(self, old_cycle_id, headers, body):
        review=self.recheck_plan_review(headers,body)
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",(review["cycle_id"],)).fetchone()
            if row is None:
                raise PermissionError("deferred_candidate_unavailable")
            stored=json.loads(row[0])
            cancellation.require_active(con,stored["cycle_id"])
            pause_control.require_unpaused(con,stored["cycle_id"])
            verify_context(stored,stored["context_compression"])
            verify_current_cycle(self,stored)
            current=authorize_plan_review(headers,body)
            if plan_review_receipt(stored,current)!=review:
                raise PermissionError("plan_review_grant_changed")
            now=datetime.now(timezone.utc)
            store_or_check_plan_review(con,review,record=False,now=now)
            cancellation.require_active(con,old_cycle_id)
            pause_control.require_unpaused(con,old_cycle_id)
            corrections.require_not_corrected(con,old_cycle_id)
            corrections.require_not_corrected(con,stored["cycle_id"])
            rejections.require_not_rejected(con,stored)
            revision_ledger.verify_registered(con,stored)
            require_current_validity(stored,now)
            return deferred.wake(con,old_cycle_id,stored,review,now)

    @contextual("cycle")
    @arbitrate_cognitive_write
    def notify_native_deferred_change(self,headers,body,*,after="",limit=8):
        """Explicit native event; bounded indexed wake into fresh review only."""
        review=self.recheck_plan_review(headers,body)
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",
                (review["cycle_id"],)).fetchone()
            if row is None:
                raise PermissionError("deferred_native_event_new_cycle_missing")
            stored=json.loads(row[0])
            revision_ledger.verify_registered(con,stored)
            cancellation.require_active(con,stored["cycle_id"])
            pause_control.require_unpaused(con,stored["cycle_id"])
            verify_context(stored,stored["context_compression"])
            verify_current_cycle(self,stored)
            recheck_live_scope(self,stored)
            grant=authorize_plan_review(headers,body)
            if plan_review_receipt(stored,grant)!=review:
                raise PermissionError("deferred_native_event_grant_changed")
            now=datetime.now(timezone.utc)
            require_current_validity(stored,now)
            store_or_check_plan_review(con,review,record=False,now=now)
            corrections.require_not_corrected(con,stored["cycle_id"])
            rejections.require_not_rejected(con,stored)
            return deferred.native_wake_batch(con,stored,review,now,after=after,limit=limit)

    @contextual("cycle")
    @arbitrate_cognitive_write
    def expire_deferred_decisions(self, limit=50):
        """Internal maintenance only; no public route or recurring poll."""
        if not explicit_scope():
            raise PermissionError("explicit_reasoning_scope_required")
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return {"expired_count":deferred.expire(con,datetime.now(timezone.utc),limit),"execution_allowed":False}

    @contextual("cycle")
    @arbitrate_cognitive_write
    def nominate_fair_review(self,requests):
        """Internal review nomination only. Every item requires its own current grant."""
        if type(requests) is not list or not 1<=len(requests)<=fairness.MAX_BATCH:
            raise ValueError("fair_review_batch_invalid")
        if any(type(item) is not dict or set(item)!={"headers","body"} for item in requests):
            raise ValueError("fair_review_batch_invalid")
        reviews=[self.recheck_plan_review(item["headers"],item["body"]) for item in requests]
        if len({r["cycle_id"] for r in reviews})!=len(reviews):
            raise ValueError("fair_review_batch_invalid")
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            candidates=[]
            for item,review in zip(requests,reviews):
                row=con.execute("""SELECT c.result_json,c.created_at,s.sequence FROM cognitive_cycles c
                    JOIN cognitive_causal_sequence s ON s.operation_id=c.cycle_id AND s.operation='cycle'
                    WHERE c.cycle_id=?""",(review["cycle_id"],)).fetchone()
                if row is None:
                    raise PermissionError("fair_review_candidate_unavailable")
                stored=json.loads(row[0])
                verify_context(stored,stored["context_compression"])
                cancellation.require_active(con,stored["cycle_id"])
                pause_control.require_unpaused(con,stored["cycle_id"])
                rejections.require_not_rejected(con,stored)
                corrections.require_not_corrected(con,stored["cycle_id"])
                verify_current_cycle(self,stored)
                grant=authorize_plan_review(item["headers"],item["body"])
                if plan_review_receipt(stored,grant)!=review:
                    raise PermissionError("plan_review_grant_changed")
                now=datetime.now(timezone.utc)
                require_current_validity(stored,now)
                store_or_check_plan_review(con,review,record=False,now=now)
                candidates.append(fairness.candidate(stored,review,row[1],row[2],now))
            # Recheck every candidate at the same final clock and policy
            # snapshot, so a later batch member cannot use a different tier.
            from services.fabric import msc_owner_objective_priority as owner_priority
            final_candidates=[]
            for item,review,prior in zip(requests,reviews,candidates):
                row=con.execute("SELECT result_json,created_at FROM cognitive_cycles WHERE cycle_id=?",(review["cycle_id"],)).fetchone()
                stored=json.loads(row[0])
                verify_current_cycle(self,stored)
                grant=authorize_plan_review(item["headers"],item["body"])
                if plan_review_receipt(stored,grant)!=review:
                    raise PermissionError("plan_review_grant_changed")
                now=datetime.now(timezone.utc)
                require_current_validity(stored,now)
                store_or_check_plan_review(con,review,record=False,now=now)
                current=fairness.candidate(stored,review,row[1],prior["sequence"],now)
                if current["owner_priority"]!=prior["owner_priority"]:
                    raise PermissionError("owner_objective_priority_changed")
                final_candidates.append((stored,row[1],current))
            finished=datetime.now(timezone.utc)
            policy_sha=checkpoints.digest(owner_priority.policy())
            final=[]
            for item,review,(stored,created,current) in zip(requests,reviews,final_candidates):
                grant=authorize_plan_review(item["headers"],item["body"],now=finished)
                if plan_review_receipt(stored,grant)!=review:
                    raise PermissionError("plan_review_grant_changed")
                require_current_validity(stored,finished)
                store_or_check_plan_review(con,review,record=False,now=finished)
                refreshed=fairness.candidate(stored,review,created,current["sequence"],finished)
                if (refreshed["owner_priority"]!=current["owner_priority"]
                    or refreshed["owner_priority"]["policy_sha256"]!=policy_sha):
                    raise PermissionError("owner_objective_priority_changed")
                final.append(refreshed)
            if checkpoints.digest(owner_priority.policy())!=policy_sha:
                raise PermissionError("owner_objective_priority_changed")
            nomination=fairness.nominate(con,final,finished)
            if nomination["status"]=="review_nominated":
                selected=next((i for i,r in enumerate(reviews) if r["cycle_id"]==nomination["cycle_id"]),None)
                if selected is None:
                    raise ValueError("fair_review_nomination_binding")
                stored=final_candidates[selected][0]
                review=reviews[selected]
                item=requests[selected]
                revision_ledger.verify_registered(con,stored)
                verify_current_cycle(self,stored)
                checked=datetime.now(timezone.utc)
                if plan_review_receipt(stored,authorize_plan_review(item["headers"],item["body"],now=checked))!=review:
                    raise PermissionError("fair_review_grant_changed_after_nomination")
                require_current_validity(stored,checked)
                store_or_check_plan_review(con,review,record=False,now=checked)
                if checkpoints.digest(owner_priority.policy())!=policy_sha:
                    raise PermissionError("owner_objective_priority_changed")
            return nomination

    def recent(self, limit: int = 20) -> list[dict[str, Any]]:
        limit = max(1, min(100, int(limit)))
        with self._lock, self._connect() as con:
            con.execute("BEGIN")
            rows = con.execute("SELECT c.*, s.sequence AS causal_sequence FROM cognitive_cycles c LEFT JOIN cognitive_causal_sequence s ON s.operation_id=c.cycle_id AND s.operation='cycle' ORDER BY (s.sequence IS NULL), s.sequence DESC, c.created_at DESC, c.cycle_id LIMIT ?", (limit,)).fetchall()
            output = []
            for row in rows:
                result = json.loads(row["result_json"])
                preview=history_preview(result,row["created_at"],read_receipts(con,(result.get("runtime_context") or {}).get("run_id")))
                # Existing redacted history only; do not expose raw grants, target IDs or step names.
                preview["decision_timeline"]=decision_timeline.project(con,result,datetime.now(timezone.utc),environ=os.environ)
                output.append(preview)
            return output

    @contextual("cycle")
    @arbitrate_cognitive_write
    def change_autonomy_mode(self,headers,body):
        """Internal exact operator mode transition; not a plan grant."""
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            receipt=autonomy_modes.transition(con,headers,body)
            now=datetime.now(timezone.utc)
            autonomy_runs.close_mode_mismatches(con,autonomy_modes.status(con,now=now),now)
            return receipt

    @contextual("cycle")
    @arbitrate_cognitive_write
    def reconcile_autonomy_mode_runs(self,*,after=""):
        """Trusted internal local cleanup; no dispatch or authority expansion."""
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            now=datetime.now(timezone.utc)
            return autonomy_runs.close_mode_mismatches(con,autonomy_modes.status(con,now=now),now,after=after)

    def _autonomy_admission(self,con,headers,body,request,review):
        row=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",(review["cycle_id"],)).fetchone()
        if row is None:
            raise PermissionError("autonomy_candidate_unavailable")
        stored=json.loads(row[0])
        autonomy_pause.require_open(con)
        revision_ledger.verify_registered(con,stored)
        cancellation.require_active(con,stored["cycle_id"])
        pause_control.require_unpaused(con,stored["cycle_id"])
        rejections.require_not_rejected(con,stored)
        corrections.require_not_corrected(con,stored["cycle_id"])
        verify_context(stored,stored["context_compression"])
        verify_current_cycle(self,stored)
        grant=authorize_plan_review(headers,body)
        if plan_review_receipt(stored,grant)!=review:
            raise PermissionError("plan_review_grant_changed")
        now=datetime.now(timezone.utc)
        require_current_validity(stored,now)
        store_or_check_plan_review(con,review,record=False,now=now)
        recheck_live_scope(self,stored)
        receipt=autonomy_allowlist.assess(con,stored,review,request,now=now)
        verify_current_cycle(self,stored)
        final_now=datetime.now(timezone.utc)
        require_current_validity(stored,final_now)
        if plan_review_receipt(stored,authorize_plan_review(headers,body))!=review or autonomy_allowlist.assess(con,stored,review,request,now=final_now)!=receipt:
            raise PermissionError("autonomy_action_admission_changed")
        store_or_check_plan_review(con,review,record=False,now=final_now)
        return stored,receipt,final_now

    @contextual("cycle")
    @arbitrate_cognitive_write
    def autonomy_action_preflight(self,headers,body,request):
        autonomy_allowlist.precheck(request)
        review=self.recheck_plan_review(headers,body)
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return self._autonomy_admission(con,headers,body,request,review)[1]

    @contextual("cycle")
    @arbitrate_cognitive_write
    def open_autonomy_review_run(self,headers,body,request,limits):
        autonomy_allowlist.precheck(request)
        autonomy_budget.vector(limits,limits=True)
        review=self.recheck_plan_review(headers,body)
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            stored,admission,now=self._autonomy_admission(con,headers,body,request,review)
            autonomy_pause.require_open(con)
            mode=autonomy_modes.stored(con)
            expires=min(autonomy_expiry(review["expires_at"]),autonomy_expiry(mode["expires_at"]),
                autonomy_expiry(stored["evidence"]["decision_validity"]["expires_at"]))
            return autonomy_runs.open_run(con,str(uuid.uuid4()),stored,admission,limits,expires,now)

    @contextual("cycle")
    @arbitrate_cognitive_write
    def charge_autonomy_review_attempt(self,headers,body,request,run_id,attempt_id,cost,*,parent_attempt_id=None):
        autonomy_allowlist.precheck(request)
        autonomy_budget.vector(cost)
        review=self.recheck_plan_review(headers,body)
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            stored,admission,now=self._autonomy_admission(con,headers,body,request,review)
            autonomy_pause.require_open(con)
            return autonomy_runs.charge(con,run_id,stored,admission,attempt_id,parent_attempt_id,cost,now)

    @contextual("cycle")
    @arbitrate_cognitive_write
    def close_autonomy_review_run(self,headers,body,request,run_id):
        autonomy_allowlist.precheck(request)
        review=self.recheck_plan_review(headers,body)
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            stored,admission,now=self._autonomy_admission(con,headers,body,request,review)
            run,_,_,_=autonomy_runs.load(con,run_id)
            if not autonomy_runs.matches_binding(stored,admission,run):
                raise PermissionError("autonomy_run_binding_changed")
            return autonomy_runs.close(con,run_id,"review_closed",now)

    @contextual("cycle")
    @arbitrate_cognitive_write
    def recover_autonomy_review_run(self,run_id):
        """Trusted internal reconciliation only; no HTTP route or work claim."""
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            now=datetime.now(timezone.utc)
            run,cp,terminal,base=autonomy_runs.load(con,run_id)
            if terminal is None and now>=autonomy_expiry(cp["last_charged_at"]):
                cid=run["binding"]["cycle_id"]
                row=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",(cid,)).fetchone()
                if row is None:
                    raise PermissionError("autonomy_candidate_unavailable")
                stored=json.loads(row[0])
                verify_context(stored,stored["context_compression"])
                pin=verify_cycle_plan_revision(stored)
                if (pin["revision_sha256"]!=run["binding"]["revision_sha256"] or
                    checkpoints.digest(stored["goal"])!=run["binding"]["objective_sha256"]):
                    raise ValueError("autonomy_run_binding_changed")
                mode=autonomy_modes.status(con,now=now)
                reason=None
                if cancellation.get(con,cid):
                    reason="cancelled"
                elif con.execute("SELECT 1 FROM cognitive_decision_corrections WHERE previous_cycle_id=?",(cid,)).fetchone():
                    reason="corrected"
                elif con.execute("SELECT 1 FROM cognitive_plan_supersessions WHERE previous_cycle_id=?",(cid,)).fetchone():
                    reason="superseded"
                elif rejections.matching(con,stored):
                    reason="rejected"
                elif now>=autonomy_expiry(base["expires_at"]):
                    reason="expired"
                elif (mode["effective_mode"]!=run["binding"]["mode"] or mode.get("mode_sha256")!=run["binding"]["mode_sha256"]):
                    reason="mode_changed"
                else:
                    try:
                        configured=autonomy_review_policy(os.environ)
                        matching=[g for g in configured if g["cycle_id"]==cid and autonomy_expiry(g["expires_at"])>now
                            and plan_review_receipt(stored,g)["receipt_sha256"]==run["binding"]["review_receipt_sha256"]]
                        if len(matching)!=1:
                            reason="review_revoked"
                        else:
                            store_or_check_plan_review(con,plan_review_receipt(stored,matching[0]),record=False,now=now)
                    except (ValueError,PermissionError,KeyError,TypeError):
                        reason="review_revoked"
                    if reason is None:
                        try:
                            if checkpoints.digest(autonomy_budget.policy())!=base["policy_sha256"]:
                                reason="budget_policy_changed"
                        except PermissionError:
                            reason="budget_policy_changed"
                if reason is not None:
                    autonomy_runs.close(con,run_id,reason,now)
            return autonomy_runs.recover(con,run_id,now)

    def autonomy_schedule_nomination_receipt(self,schedule_id,sequence):
        with self._lock,self._connect() as con:
            con.execute("BEGIN")
            return autonomy_scheduler.historical_nomination(con,schedule_id,sequence)

    @contextual("cycle")
    @arbitrate_cognitive_write
    def propose_autonomy_curiosity(self,task_id,expected_task_sha256,kind):
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_curiosity.propose(con,task_id,expected_task_sha256,kind,datetime.now(timezone.utc))

    @contextual("cycle")
    @arbitrate_cognitive_write
    def observe_autonomy_health(self):
        """Sample native local resources; no caller-supplied health evidence."""
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_health_diagnosis.record(con,datetime.now(timezone.utc))

    @contextual("cycle")
    @arbitrate_cognitive_write
    def sweep_expired_autonomy_review_runs(self,*,after="",limit=32):
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_runs.expire_active(con,datetime.now(timezone.utc),after=after,limit=limit)

    @contextual("cycle")
    @arbitrate_cognitive_write
    def settle_autonomy_missed_slots(self,*,after="",limit=8):
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_scheduler.settle_missed(con,datetime.now(timezone.utc),after=after,limit=limit)

    @contextual("cycle")
    @arbitrate_cognitive_write
    def discover_autonomy_curiosity(self,*,after="",limit=8):
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_curiosity.discover(con,datetime.now(timezone.utc),after=after,limit=limit)

    def preview_autonomy_local_recovery(self,task_id):
        with self._lock,self._connect() as con:
            con.execute("BEGIN")
            return autonomy_recovery.preview(con,task_id,datetime.now(timezone.utc))

    @contextual("cycle")
    @arbitrate_cognitive_write
    def apply_autonomy_local_recovery(self,task_id,action,preview_sha256,token):
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_recovery.apply(con,task_id,action,preview_sha256,token,datetime.now(timezone.utc))

    def autonomy_task_outcome_status(self,task_id):
        with self._lock,self._connect() as con:
            con.execute("BEGIN")
            return autonomy_outcome.assess_task(con,task_id,datetime.now(timezone.utc))

    @contextual("cycle")
    @arbitrate_cognitive_write
    def verify_autonomy_local_outcome(self,grant_id,proof_kind):
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_outcome.verify_local(con,grant_id,proof_kind,datetime.now(timezone.utc))

    def autonomy_health_diagnosis_inventory(self):
        with self._lock,self._connect() as con:
            con.execute("BEGIN")
            return autonomy_health_diagnosis.inventory(con,datetime.now(timezone.utc))

    def autonomy_curiosity_inventory(self,*,after="",limit=8):
        with self._lock,self._connect() as con:
            con.execute("BEGIN")
            return autonomy_curiosity.page(con,after=after,limit=limit)

    def preview_autonomy_idle_work(self):
        from services.fabric import msc_autonomy_idle_catalog as idle
        with self._lock,self._connect() as con:
            con.execute("BEGIN")
            return idle.preview(con,datetime.now(timezone.utc))

    def preview_autonomy_schedules(self):
        with self._lock,self._connect() as con:
            con.execute("BEGIN")
            return autonomy_scheduler.preview(con)

    @contextual("cycle")
    @arbitrate_cognitive_write
    def reconcile_autonomy_schedules(self,expected_revision,expected_preview_sha256):
        """Trusted internal configuration reconciliation; no caller-supplied schedule."""
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            if type(expected_preview_sha256) is not str or len(expected_preview_sha256)!=64:
                raise ValueError("scheduler_preview_pin_required")
            return autonomy_scheduler.reconcile(con,expected_revision,datetime.now(timezone.utc),expected_preview_sha256=expected_preview_sha256)

    @contextual("cycle")
    @arbitrate_cognitive_write
    def page_due_autonomy_schedules(self,expected_revision,*,limit=8):
        """Internal bounded selection; never consumes a due slot."""
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_due_inventory.page(con,expected_revision,datetime.now(timezone.utc),limit=limit,check_retry=True)

    @contextual("cycle")
    @arbitrate_cognitive_write
    def nominate_autonomy_schedule(self,schedule_id,expected_config_revision,expected_schedule_sha256):
        """Consume one logical schedule slot without creating a worker."""
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            now=datetime.now(timezone.utc)
            autonomy_tasks.require_no_dispatch_hold(con,schedule_id)
            autonomy_tasks.require_no_pending_attempt(con,schedule_id)
            autonomy_tasks.require_retry_admission(con,schedule_id,now)
            nomination=autonomy_scheduler.nominate(con,schedule_id,expected_config_revision,expected_schedule_sha256,now)
            if nomination.get("nomination_disposition")=="SKIPPED_MISSED":
                return {"nomination":nomination,"task":None,"skipped":True,"execution_allowed":False}
            task=autonomy_tasks.materialize(con,nomination,now)
            return {"nomination":nomination,"task":task,"execution_allowed":False}

    @contextual("cycle")
    @arbitrate_cognitive_write
    def transition_autonomy_review_task(self,task_id,expected_revision,expected_task_sha256,target,reason):
        """Trusted internal lifecycle bookkeeping; no worker dispatch."""
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            now=datetime.now(timezone.utc)
            if reason in ("dispatch_uncertain","retry_classification_hold","dependency_declared","preauthorized_recovery_hold"):
                raise PermissionError("autonomy_dispatch_report_required")
            if target=="RESERVED" or reason=="reservation_released":
                raise PermissionError("autonomy_review_lease_required")
            if target=="EXPIRED" and reason=="schedule_window_expired":
                return autonomy_task_expiry.settle(con,task_id,expected_revision,expected_task_sha256,now)["task"]
            return autonomy_tasks.transition(con,task_id,expected_revision,expected_task_sha256,target,reason,now)

    @contextual("cycle")
    @arbitrate_cognitive_write
    def claim_autonomy_review_task(self,task_id,expected_revision,expected_task_sha256,holder,seconds=30):
        """Internal local review bookkeeping; holder is not a worker credential."""
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_review_leases.claim(con,task_id,expected_revision,expected_task_sha256,holder,seconds,datetime.now(timezone.utc))

    @contextual("cycle")
    @arbitrate_cognitive_write
    def release_autonomy_review_task(self,task_id,generation,holder,token):
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_review_leases.release(con,task_id,generation,holder,token,datetime.now(timezone.utc))

    @contextual("cycle")
    @arbitrate_cognitive_write
    def recover_autonomy_review_task(self,task_id,expected_revision,expected_task_sha256):
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_attempts.recover(con,task_id,expected_revision,expected_task_sha256,datetime.now(timezone.utc))

    @contextual("cycle")
    @arbitrate_cognitive_write
    def report_autonomy_dispatch_uncertainty(self,task_id,generation,holder,token,reason):
        """Internal evidence intake only; never performs a dispatch."""
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_dispatch_uncertainty.report(con,task_id,generation,holder,token,reason,datetime.now(timezone.utc))

    @contextual("cycle")
    @arbitrate_cognitive_write
    def start_autonomy_review_attempt(self,task_id,generation,holder,token):
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_attempts.start(con,task_id,generation,holder,token,datetime.now(timezone.utc),recheck_resources=True)

    @contextual("cycle")
    @arbitrate_cognitive_write
    def acknowledge_autonomy_review_attempt(self,task_id,generation,holder,token,expected_start_sha256,reason):
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_attempts.acknowledge(con,task_id,generation,holder,token,expected_start_sha256,reason,datetime.now(timezone.utc))

    @contextual("cycle")
    @arbitrate_cognitive_write
    def classify_autonomy_review_failure(self,task_id,generation,holder,token,expected_start_sha256,code):
        """Trusted internal local failure intake; never dispatches or retries."""
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_retry_classification.record(con,task_id,generation,holder,token,expected_start_sha256,code,datetime.now(timezone.utc))

    def preview_autonomy_retry_backoff(self,schedule_id):
        with self._lock,self._connect() as con:
            con.execute("BEGIN")
            return autonomy_retry_backoff.inspect(con,schedule_id,datetime.now(timezone.utc))

    @contextual("cycle")
    @arbitrate_cognitive_write
    def pause_autonomy_admission(self,expected_revision,drain_seconds=30):
        """Trusted internal stop-only control; no network mutation endpoint."""
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_pause.pause(con,expected_revision,drain_seconds,datetime.now(timezone.utc))

    @contextual("cycle")
    @arbitrate_cognitive_write
    def engage_autonomy_emergency_stop(self,expected_revision,expected_control_sha256,token):
        """Authenticated stop-only control for the native local review lane."""
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_emergency_stop.engage(con,expected_revision,expected_control_sha256,token,datetime.now(timezone.utc))

    @contextual("cycle")
    @arbitrate_cognitive_write
    def declare_autonomy_task_dependencies(self,task_id,expected_revision,expected_task_sha256,parents):
        """Internal immutable prerequisite declaration before the first claim."""
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_dependencies.declare(con,task_id,expected_revision,expected_task_sha256,parents,datetime.now(timezone.utc))

    @contextual("cycle")
    @arbitrate_cognitive_write
    def expire_autonomy_review_task(self,task_id,expected_revision,expected_task_sha256):
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_task_expiry.settle(con,task_id,expected_revision,expected_task_sha256,datetime.now(timezone.utc))

    @contextual("cycle")
    @arbitrate_cognitive_write
    def sweep_expired_autonomy_tasks(self,*,after="",limit=8):
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_task_expiry.sweep(con,datetime.now(timezone.utc),after=after,limit=limit)

    def preview_autonomy_resource_admission(self):
        with self._lock,self._connect() as con:
            con.execute("BEGIN")
            return autonomy_resource_admission.inspect(con,datetime.now(timezone.utc))

    def autonomy_task_conflict_status(self,task_id):
        with self._lock,self._connect() as con:
            con.execute("BEGIN")
            task=autonomy_tasks.load(con,task_id)
            return {"scope":autonomy_conflict_locks.scope(task),"lock":autonomy_conflict_locks.load(con,task_id),
                    "execution_allowed":False,"grants_authority":False}

    def autonomy_task_dependency_status(self,task_id):
        with self._lock,self._connect() as con:
            con.execute("BEGIN")
            return autonomy_dependencies.inspect(con,autonomy_tasks.load(con,task_id),datetime.now(timezone.utc))

    def preview_autonomy_resume(self):
        with self._lock,self._connect() as con:
            con.execute("BEGIN")
            return autonomy_resume.preview(con,datetime.now(timezone.utc),include_review_runs=True)

    @contextual("cycle")
    @arbitrate_cognitive_write
    def resume_autonomy_admission(self,expected_revision,preview_sha256,token):
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_resume.resume(con,expected_revision,preview_sha256,token,datetime.now(timezone.utc),include_review_runs=True)

    def autonomy_drain_status(self,*,after="",limit=8):
        with self._lock,self._connect() as con:
            con.execute("BEGIN")
            return autonomy_pause.drain(con,datetime.now(timezone.utc),after=after,limit=limit,include_review_runs=True)

    @contextual("cycle")
    @arbitrate_cognitive_write
    def reconcile_stopped_autonomy_review_runs(self,*,after="",limit=32):
        """Settle logical runs only after pause/stop is durable."""
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_runs.reconcile_stopped(con,datetime.now(timezone.utc),after=after,limit=limit)

    @contextual("cycle")
    @arbitrate_cognitive_write
    def progress_autonomy_task_dependencies(self,*,after="",limit=8):
        """Advance verified local-review prerequisites, never dispatch work."""
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_dependencies.progress(con,datetime.now(timezone.utc),after=after,limit=limit)

    def autonomy_task_cancellation_status(self,task_id):
        with self._lock,self._connect() as con:
            con.execute("BEGIN")
            return autonomy_cancellation.status(con,task_id)

    def preview_autonomy_scoped_replay(self,task_id):
        with self._lock,self._connect() as con:
            con.execute("BEGIN")
            return autonomy_scoped_replay.preview(con,task_id,datetime.now(timezone.utc))

    @contextual("cycle")
    @arbitrate_cognitive_write
    def record_autonomy_scoped_replay_review(self,task_id,preview_sha256,idempotency_key,token):
        with self._lock,self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return autonomy_scoped_replay.request(con,task_id,preview_sha256,idempotency_key,token,datetime.now(timezone.utc))

    def inventory_autonomy_dead_letters(self,*,after="",limit=8):
        """Internal diagnostic inventory only; no recovery or reopening."""
        with self._lock,self._connect() as con:
            con.execute("BEGIN")
            return autonomy_dead_letters.page(con,datetime.now(timezone.utc),after=after,limit=limit)

    def inventory_autonomy_dispatch_holds(self,*,after="",limit=8):
        with self._lock,self._connect() as con:
            con.execute("BEGIN")
            return autonomy_dispatch_uncertainty.inventory(con,after=after,limit=limit)

    def preview_autonomy_task_fairness(self):
        with self._lock,self._connect() as con:
            con.execute("BEGIN")
            return autonomy_task_fairness.inspect(con,datetime.now(timezone.utc))

    def autonomy_status(self):
        with self._lock,self._connect() as con:
            return autonomy_modes.status(con)

    def state(self) -> dict[str, Any]:
        if not store_available("brain"):
            return {"ok": False, "summary": {}, "error": "core_read_unavailable",
                    "_snapshot_read_failures": [{"component": "brain", "reason": "initial_store_observation_unavailable"}]}
        with self._lock, self._connect() as con:
            cycles = con.execute("SELECT COUNT(*) FROM cognitive_cycles").fetchone()[0]
            feedback = con.execute("SELECT COUNT(*) FROM cognitive_feedback").fetchone()[0]
            lifecycle_receipts = recent_receipts(con)
            autonomy_status = autonomy_modes.status(con)
        failures = []
        memory_summary = None
        if self.memory is not None:
            memory = partial_read("memory_v2", lambda: self.memory.state(limit=8), failures)
            memory_summary = memory.get("summary") if memory is not None else None
        world_summary = None
        if self.world is not None:
            world = partial_read("world_model", lambda: self.world.state(limit=8), failures)
            world_summary = world.get("summary") if world is not None else None
        return {
            "ok": True,
            "schema": SCHEMA,
            "summary": {"cycles": cycles, "feedback": feedback, "memory_v2": memory_summary, "world_model": world_summary},
            "recent": self.recent(20),
            "cognitive_stage_receipts": lifecycle_receipts,
            "reasoning_telemetry": telemetry_summary(),
            "autonomy": autonomy_status,
            "_snapshot_read_failures": failures,
            "safety": {
                "external_execution": False,
                "connector_mutation": False,
                "approval_bypass": False,
                "world_state_mutation_during_cycle": False,
            },
        }
