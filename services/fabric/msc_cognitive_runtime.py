#!/usr/bin/env python3
"""Composition layer joining cognitive cycles with executive context fabrics.

The core CognitiveCycleEngine remains responsible for deterministic reasoning,
Memory/World evidence, planning and feedback learning. This coordinator adds
Conflict Resolution, Attention + Metacognition, Curiosity, Decision Evidence,
Procedural Skill Selection, and Homeostasis/Resource regulation.

Skill matching is capability evidence only. Homeostasis is evaluated after the
current decision/skill pass so regulation biases future salience/goals instead
of retroactively rewriting the decision that produced it.
"""
from __future__ import annotations

from typing import Any
from services.system.msc_master_runtime_context import contextual, current_context
from services.system.msc_master_write_arbitration import arbitrate_cognitive_write
from services.fabric.msc_completed_candidate_reuse import reuse_completed
from services.system.msc_cross_store_snapshot import partial_read
from services.fabric.msc_reasoning_request import validate_inputs
from services.fabric.msc_cognitive_lifecycle import StageJournal, verify_candidate
from services.fabric.msc_context_compression import verify_context
from services.fabric.msc_claim_verification import candidate_facts
from services.fabric.msc_assumption_ledger import verify_cycle_ledger
from services.fabric.msc_alternative_hypotheses import verify_cycle_alternatives
from services.fabric.msc_causal_guard import verify_cycle_causality, strip_claims
from services.fabric.msc_step_consistency import verify_cycle_steps, filter_facts
from services.fabric.msc_rule_revision_replay import verify_cycle_replay
from services.fabric.msc_constraint_verification import verify_cycle_constraints
from services.fabric.msc_numerical_verification import verify_cycle_numerics
from services.fabric.msc_temporal_verification import verify_cycle_temporal
from services.fabric.msc_structured_inference import verify_cycle_inference
from services.fabric.msc_confidence_calibration import verify_cycle_calibration
from services.fabric.msc_context_authority_boundary import verify_cycle_boundary, strip_controls
from services.fabric.msc_model_response_validation import verify_cycle_model_response
from services.fabric.msc_reasoning_model_registry import verify_cycle_selection
from services.fabric.msc_inference_fallback import verify_cycle_fallback
from services.fabric.msc_reasoning_deadline import deadline_scope, enter_stage, checkpoint, policy_receipt
from services.fabric.msc_reasoning_termination import verify_cycle_termination
from services.fabric.msc_replay_cache import cache_scope, verify_cycle_cache
from services.fabric.msc_conclusion_revision import verify_cycle_revision
from services.fabric.msc_evidence_rationale import verify_cycle_rationale
from services.fabric.msc_domain_reasoning import verify_cycle_domain
from services.fabric.msc_long_context_preservation import verify_cycle_long_context
from services.fabric.msc_reasoning_intent import verify_cycle_intent
from services.fabric.msc_multi_goal_context import verify_cycle_goals
from services.fabric.msc_independent_self_check import verify_cycle_self_check
from services.fabric.msc_goal_normalization import verify_cycle_goal
from services.fabric.msc_goal_decomposition import verify_cycle_decomposition
from services.fabric.msc_completion_aggregation import verify_cycle_completion
from services.fabric.msc_manual_handoff import verify_cycle_handoff
from services.fabric.msc_planning_replay import verify_cycle_planning_replay
from services.fabric.msc_plan_graph import verify_cycle_plan_graph
from services.fabric.msc_plan_alternatives import verify_cycle_plan_alternatives
from services.fabric.msc_plan_feasibility import verify_cycle_feasibility
from services.fabric.msc_plan_revision import verify_cycle_plan_revision
from services.fabric.msc_plan_impact import verify_cycle_impact
from services.fabric.msc_plan_timing import verify_cycle_timing
from services.fabric.msc_plan_resources import verify_cycle_resources
from services.fabric.msc_evidence_sufficiency import verify_cycle_sufficiency
from services.fabric.msc_decision_outcomes import verify_cycle_outcome
from services.fabric.msc_goal_arbitration import verify_cycle_arbitration
from services.fabric.msc_plan_preferences import verify_cycle_preferences
from services.fabric.msc_plan_optimization import verify_cycle_optimization
from services.fabric.msc_plan_risk import verify_cycle_risk
from services.fabric.msc_plan_rollback import verify_cycle_rollback
from services.fabric.msc_decision_scope import verify_cycle_scope
from services.fabric.msc_decision_validity import verify_cycle_validity
from services.fabric.msc_plan_branches import verify_cycle_branches
from services.fabric.msc_parallel_plan import verify_cycle_parallel
from services.fabric.msc_deadline_feasibility import verify_cycle_deadlines
from services.fabric.msc_planning_horizon import verify_cycle_horizon
from services.fabric.msc_source_dependencies import verify_current_cycle
from services.fabric.msc_private_reasoning_telemetry import measure, completed
from services.fabric.msc_context_manifest import explicit_scope

SCHEMA = "MSC-COGNITIVE-RUNTIME-1.5"


class CognitiveRuntimeCoordinator:
    def __init__(self, cycle_engine: Any, attention_store: Any,
                 curiosity_store: Any | None = None, conflict_store: Any | None = None,
                 decision_store: Any | None = None, homeostasis_store: Any | None = None,
                 skill_store: Any | None = None):
        self.cycle_engine = cycle_engine
        self.attention_store = attention_store
        self.curiosity_store = curiosity_store
        self.conflict_store = conflict_store
        self.decision_store = decision_store
        self.homeostasis_store = homeostasis_store
        self.skill_store = skill_store

    @contextual("cycle")
    @arbitrate_cognitive_write
    @reuse_completed("executive")
    def run(self, *, goal: str, observations: dict[str, Any] | None = None,
            constraints: list[str] | None = None) -> dict[str, Any]:
        inputs,_ = validate_inputs(goal,observations,constraints)
        journal = StageJournal(self.cycle_engine._connect,current_context().run_id,"executive")
        with measure("executive"), deadline_scope(), cache_scope(inputs,current_context().receipt(),explicit_scope()):
            enter_stage("context")
            journal.advance("context")
            try:
                return completed(self._run_executive(inputs,journal))
            except BaseException:
                journal.fail()
                raise

    def _run_executive(self,inputs,journal):
        checkpoint()
        result = self.cycle_engine.run(**inputs)
        enter_stage("inference")
        cycle = result["cycle"]
        journal.advance("inference",cycle["cycle_id"])
        if cycle.get("runtime_context") != current_context().receipt():
            raise ValueError("runtime_context_receipt_mismatch")
        retained=verify_context(cycle,cycle["context_compression"])
        if retained["evidence"]["reasoning_deadline_policy"]!=policy_receipt():
            raise ValueError("reasoning_deadline_policy_mismatch")
        checkpoint()
        verify_cycle_ledger(cycle)
        checkpoint()
        verify_cycle_alternatives(cycle)
        checkpoint()
        verify_cycle_causality(cycle)
        checkpoint()
        verify_cycle_steps(cycle)
        checkpoint()
        verify_cycle_replay(cycle)
        verify_cycle_termination(cycle)
        verify_cycle_cache(cycle)
        checkpoint()
        verify_cycle_constraints(cycle)
        checkpoint()
        verify_cycle_numerics(cycle)
        checkpoint()
        verify_cycle_temporal(cycle)
        checkpoint()
        verify_cycle_calibration(cycle)
        checkpoint()
        verify_cycle_boundary(cycle)
        checkpoint()
        verify_cycle_selection(cycle)
        checkpoint()
        verify_cycle_fallback(cycle)
        checkpoint()
        verify_cycle_model_response(cycle)
        checkpoint()
        verify_cycle_revision(cycle)
        verify_cycle_rationale(cycle)
        verify_cycle_domain(cycle)
        verify_cycle_intent(cycle)
        verify_cycle_goals(cycle)
        verify_cycle_arbitration(cycle)
        verify_cycle_long_context(cycle)
        verify_cycle_goal(cycle)
        verify_cycle_decomposition(cycle)
        verify_cycle_completion(cycle)
        verify_cycle_handoff(cycle)
        verify_cycle_planning_replay(cycle)
        verify_cycle_plan_graph(cycle)
        verify_cycle_branches(cycle)
        verify_cycle_parallel(cycle)
        verify_cycle_deadlines(cycle)
        verify_cycle_horizon(cycle)
        verify_cycle_preferences(cycle)
        verify_cycle_plan_alternatives(cycle)
        verify_cycle_feasibility(cycle)
        verify_cycle_impact(cycle)
        verify_cycle_risk(cycle)
        verify_cycle_rollback(cycle)
        verify_cycle_scope(cycle)
        verify_cycle_validity(cycle)
        verify_cycle_timing(cycle)
        verify_cycle_resources(cycle)
        verify_cycle_optimization(cycle)
        verify_cycle_sufficiency(cycle)
        verify_cycle_outcome(cycle)
        verify_cycle_plan_revision(cycle)
        verify_cycle_self_check(cycle)
        verify_cycle_inference(cycle)
        checkpoint()
        verify_current_cycle(self.cycle_engine,cycle)
        memory=retained["memory_recall"]
        world=retained["world_context"]

        conflicts = None
        conflict_risks: list[str] = []
        if self.conflict_store is not None:
            conflicts = self.conflict_store.analyze(cycle)
            for conflict in conflicts.get("conflicts") or []:
                conflict_risks.append(
                    f"Conflicting evidence for '{conflict['claim_key']}' requires explicit arbitration; "
                    f"{len(conflict.get('candidates') or [])} candidate claims are preserved."
                )

        attention = self.attention_store.focus_run(
            cycle_id=cycle["cycle_id"], goal=retained["goal"],
            observations=retained["observations"], constraints=retained["constraints"],
            confidence=float(cycle.get("confidence") or 0.0), memory_items=memory.get("items") or [],
            world_entities=world.get("relevant_entities") or [],
            risks=[*(cycle.get("risks") or []), *conflict_risks], world_summary=world.get("summary") or {},
        )
        if not attention or attention.get("cycle_id")!=cycle["cycle_id"] or attention.get("slot")!="run:"+current_context().run_id:
            raise ValueError("working_context_missing_or_expired")
        curiosity = self.curiosity_store.refresh(attention) if self.curiosity_store is not None else None
        decision = self.decision_store.build(cycle, attention=attention, curiosity=curiosity, conflicts=conflicts) if self.decision_store is not None else None

        skills = None
        if (self.skill_store is not None and not retained["evidence"]["missing_information"]["prerequisites_unresolved"]
                and retained["evidence"]["abstention"]["candidate_review_permitted"]):
            decision_titles = [x.get("title", "") for x in (decision or {}).get("candidates", [])[:3]]
            skill_query = "\n".join([cycle.get("goal") or "", *(cycle.get("candidate_plan") or []), *decision_titles])
            facts,_ = strip_claims(filter_facts(candidate_facts(cycle["logic"],retained["evidence"]["claim_verification"]),retained["evidence"]["step_consistency"]),lane="candidate_facts")
            facts=strip_controls(facts)
            # Later uncertainty cannot be overwritten by the earlier logic seed.
            facts["confidence"]=cycle["confidence"]
            skills = self.skill_store.match(query=skill_query, facts=facts, limit=8)

        homeostasis = self.homeostasis_store.assess(
            cycle, attention=attention, curiosity=curiosity, conflicts=conflicts,
        ) if self.homeostasis_store is not None else None

        cycle.update({
            "conflicts": conflicts, "attention_context": attention, "curiosity": curiosity,
            "decision_matrix": decision, "skill_selection": skills, "homeostasis": homeostasis,
            "attention_state_mutated": True, "durable_truth_promoted_from_attention": False,
            "conflict_winner_selected_automatically": False, "decision_score_is_authorization": False,
            "skill_match_invokes_capability": False,
            "homeostasis_retroactively_rewrites_decision": False,
        })
        checkpoint()
        enter_stage("verification")
        journal.advance("verification",cycle["cycle_id"])
        verify_cycle_ledger(cycle)
        checkpoint()
        verify_cycle_alternatives(cycle)
        checkpoint()
        verify_cycle_causality(cycle)
        checkpoint()
        verify_cycle_steps(cycle)
        checkpoint()
        verify_cycle_replay(cycle)
        verify_cycle_termination(cycle)
        verify_cycle_cache(cycle)
        checkpoint()
        verify_cycle_constraints(cycle)
        checkpoint()
        verify_cycle_numerics(cycle)
        checkpoint()
        verify_cycle_temporal(cycle)
        checkpoint()
        verify_cycle_calibration(cycle)
        checkpoint()
        verify_cycle_boundary(cycle)
        checkpoint()
        verify_cycle_selection(cycle)
        checkpoint()
        verify_cycle_fallback(cycle)
        checkpoint()
        verify_cycle_model_response(cycle)
        checkpoint()
        verify_cycle_revision(cycle)
        verify_cycle_rationale(cycle)
        verify_cycle_domain(cycle)
        verify_cycle_intent(cycle)
        verify_cycle_goals(cycle)
        verify_cycle_arbitration(cycle)
        verify_cycle_long_context(cycle)
        verify_cycle_goal(cycle)
        verify_cycle_decomposition(cycle)
        verify_cycle_completion(cycle)
        verify_cycle_handoff(cycle)
        verify_cycle_planning_replay(cycle)
        verify_cycle_plan_graph(cycle)
        verify_cycle_branches(cycle)
        verify_cycle_parallel(cycle)
        verify_cycle_deadlines(cycle)
        verify_cycle_horizon(cycle)
        verify_cycle_preferences(cycle)
        verify_cycle_plan_alternatives(cycle)
        verify_cycle_feasibility(cycle)
        verify_cycle_impact(cycle)
        verify_cycle_risk(cycle)
        verify_cycle_rollback(cycle)
        verify_cycle_scope(cycle)
        verify_cycle_validity(cycle)
        verify_cycle_timing(cycle)
        verify_cycle_resources(cycle)
        verify_cycle_optimization(cycle)
        verify_cycle_sufficiency(cycle)
        verify_cycle_outcome(cycle)
        verify_cycle_plan_revision(cycle)
        verify_cycle_self_check(cycle)
        verify_cycle_inference(cycle)
        checkpoint()
        verify_context(cycle,cycle["context_compression"])
        verify_candidate(cycle,current_context().run_id)
        checkpoint()
        enter_stage("disposition")
        verify_current_cycle(self.cycle_engine,cycle)
        cycle["executive_lifecycle"]=journal.advance("disposition",cycle["cycle_id"])
        return {**result, "schema": SCHEMA, "cycle": cycle, "conflicts": conflicts,
                "attention": attention, "curiosity": curiosity, "decision_matrix": decision,
                "skill_selection": skills, "homeostasis": homeostasis}

    @contextual("feedback")
    @arbitrate_cognitive_write
    def feedback(self, *, cycle_id: str, outcome: str, score: float, notes: str = "") -> dict[str, Any]:
        result = self.cycle_engine.feedback(cycle_id=cycle_id, outcome=outcome, score=score, notes=notes)
        if "decision_feedback" in result:
            return {**result,"schema":SCHEMA,"attention":None,"curiosity":None}
        parent=(result.get("lineage") or {}).get("parent_correlation_id")
        attention = self.attention_store.record_run_outcome(cycle_id=cycle_id,parent_run_id=parent,outcome=outcome,score=score,notes=notes) if type(parent) is str else None
        curiosity = self.curiosity_store.refresh(attention) if self.curiosity_store is not None else None
        return {**result, "schema": SCHEMA, "attention": attention, "curiosity": curiosity}

    def state(self) -> dict[str, Any]:
        failures = []
        brain = partial_read("brain", self.cycle_engine.state, failures)
        brain = brain if brain is not None else {"ok": False, "error": "core_read_unavailable"}
        failures.extend(brain.pop("_snapshot_read_failures", []))
        attention = partial_read("attention", self.attention_store.state, failures)
        curiosity = partial_read("curiosity", self.curiosity_store.state, failures) if self.curiosity_store is not None else None
        conflicts = partial_read("conflicts", self.conflict_store.state, failures) if self.conflict_store is not None else None
        decisions = partial_read("decisions", self.decision_store.state, failures) if self.decision_store is not None else None
        homeostasis = partial_read("homeostasis", self.homeostasis_store.state, failures) if self.homeostasis_store is not None else None
        skills = partial_read("skills", self.skill_store.state, failures) if self.skill_store is not None else None
        summary = dict(brain.get("summary") or {})
        summary["attention"] = attention.get("summary") if attention is not None else None
        for name, value in (("curiosity", curiosity), ("conflicts", conflicts), ("decisions", decisions),
                            ("homeostasis", homeostasis), ("skills", skills)):
            if value is not None:
                summary[name] = value.get("summary") or {}
        return {**brain, "schema": SCHEMA, "summary": summary,
                "_snapshot_read_failures": failures,
                "attention": attention, "curiosity": curiosity, "conflicts": conflicts,
                "decisions": decisions, "homeostasis": homeostasis, "skills": skills,
                "safety": {**(brain.get("safety") or {}),
                    "working_context_is_durable_truth": False, "attention_can_execute": False,
                    "attention_can_approve": False, "attention_can_mutate_world_model": False,
                    "curiosity_can_search": False, "curiosity_can_execute": False,
                    "conflict_auto_resolution": False, "conflict_resolution_mutates_authoritative_state": False,
                    "decision_score_is_authorization": False, "decision_matrix_can_execute": False,
                    "decision_matrix_can_self_approve": False, "skill_match_can_execute": False,
                    "skill_match_can_self_approve": False, "homeostasis_can_execute": False,
                    "homeostasis_can_rewrite_goals": False, "resource_telemetry_can_be_fabricated": False}}
