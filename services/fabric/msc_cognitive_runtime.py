#!/usr/bin/env python3
"""Composition layer joining cognitive cycles with executive context fabrics.

The core CognitiveCycleEngine remains responsible for deterministic reasoning,
Memory/World evidence, planning and feedback learning. This coordinator adds
Conflict Resolution, Attention + Metacognition, Curiosity, a Decision Evidence
Matrix, and Homeostasis/Resource regulation around that pass.

Homeostasis is evaluated after the current decision matrix so regulatory needs
bias future salience/goals instead of retroactively rewriting the decision that
produced them. The coordinator never executes external actions or self-approves.
"""
from __future__ import annotations

from typing import Any

SCHEMA = "MSC-COGNITIVE-RUNTIME-1.4"


class CognitiveRuntimeCoordinator:
    def __init__(self, cycle_engine: Any, attention_store: Any,
                 curiosity_store: Any | None = None, conflict_store: Any | None = None,
                 decision_store: Any | None = None, homeostasis_store: Any | None = None):
        self.cycle_engine = cycle_engine
        self.attention_store = attention_store
        self.curiosity_store = curiosity_store
        self.conflict_store = conflict_store
        self.decision_store = decision_store
        self.homeostasis_store = homeostasis_store

    def run(self, *, goal: str, observations: dict[str, Any] | None = None,
            constraints: list[str] | None = None) -> dict[str, Any]:
        result = self.cycle_engine.run(goal=goal, observations=observations or {}, constraints=constraints or [])
        cycle = result["cycle"]
        memory = cycle.get("memory_recall") or {}
        world = cycle.get("world_context") or {}

        conflicts = None
        conflict_risks: list[str] = []
        if self.conflict_store is not None:
            conflicts = self.conflict_store.analyze(cycle)
            for conflict in conflicts.get("conflicts") or []:
                conflict_risks.append(
                    f"Conflicting evidence for '{conflict['claim_key']}' requires explicit arbitration; "
                    f"{len(conflict.get('candidates') or [])} candidate claims are preserved."
                )

        attention = self.attention_store.focus_cycle(
            cycle_id=cycle["cycle_id"], goal=cycle["goal"],
            observations=cycle.get("observations") or {},
            constraints=cycle.get("constraints") or [],
            confidence=float(cycle.get("confidence") or 0.0),
            memory_items=memory.get("items") or [],
            world_entities=world.get("relevant_entities") or [],
            risks=[*(cycle.get("risks") or []), *conflict_risks],
            world_summary=world.get("summary") or {},
        )
        curiosity = self.curiosity_store.refresh(attention) if self.curiosity_store is not None else None
        decision = self.decision_store.build(
            cycle, attention=attention, curiosity=curiosity, conflicts=conflicts,
        ) if self.decision_store is not None else None
        homeostasis = self.homeostasis_store.assess(
            cycle, attention=attention, curiosity=curiosity, conflicts=conflicts,
        ) if self.homeostasis_store is not None else None

        cycle.update({
            "conflicts": conflicts,
            "attention_context": attention,
            "curiosity": curiosity,
            "decision_matrix": decision,
            "homeostasis": homeostasis,
            "attention_state_mutated": True,
            "durable_truth_promoted_from_attention": False,
            "conflict_winner_selected_automatically": False,
            "decision_score_is_authorization": False,
            "homeostasis_retroactively_rewrites_decision": False,
        })
        return {**result, "schema": SCHEMA, "cycle": cycle, "conflicts": conflicts,
                "attention": attention, "curiosity": curiosity,
                "decision_matrix": decision, "homeostasis": homeostasis}

    def feedback(self, *, cycle_id: str, outcome: str, score: float,
                 notes: str = "") -> dict[str, Any]:
        result = self.cycle_engine.feedback(cycle_id=cycle_id, outcome=outcome, score=score, notes=notes)
        attention = self.attention_store.record_outcome(cycle_id=cycle_id, outcome=outcome, score=score, notes=notes)
        curiosity = self.curiosity_store.refresh(attention) if self.curiosity_store is not None else None
        return {**result, "schema": SCHEMA, "attention": attention, "curiosity": curiosity}

    def state(self) -> dict[str, Any]:
        brain = self.cycle_engine.state()
        attention = self.attention_store.state()
        curiosity = self.curiosity_store.state() if self.curiosity_store is not None else None
        conflicts = self.conflict_store.state() if self.conflict_store is not None else None
        decisions = self.decision_store.state() if self.decision_store is not None else None
        homeostasis = self.homeostasis_store.state() if self.homeostasis_store is not None else None
        summary = dict(brain.get("summary") or {})
        summary["attention"] = attention.get("summary") or {}
        for name, value in (("curiosity", curiosity), ("conflicts", conflicts),
                            ("decisions", decisions), ("homeostasis", homeostasis)):
            if value is not None:
                summary[name] = value.get("summary") or {}
        return {**brain, "schema": SCHEMA, "summary": summary,
                "attention": attention, "curiosity": curiosity,
                "conflicts": conflicts, "decisions": decisions,
                "homeostasis": homeostasis,
                "safety": {**(brain.get("safety") or {}),
                    "working_context_is_durable_truth": False,
                    "attention_can_execute": False,
                    "attention_can_approve": False,
                    "attention_can_mutate_world_model": False,
                    "curiosity_can_search": False,
                    "curiosity_can_execute": False,
                    "conflict_auto_resolution": False,
                    "conflict_resolution_mutates_authoritative_state": False,
                    "decision_score_is_authorization": False,
                    "decision_matrix_can_execute": False,
                    "decision_matrix_can_self_approve": False,
                    "homeostasis_can_execute": False,
                    "homeostasis_can_rewrite_goals": False,
                    "resource_telemetry_can_be_fabricated": False}}
