#!/usr/bin/env python3
"""Composition layer joining cognitive cycles with active attention state.

The core CognitiveCycleEngine remains responsible for deterministic reasoning,
Memory/World evidence, planning and feedback learning. This coordinator adds the
short-lived working-focus loop: every completed thought pass refreshes the
Attention + Metacognition Fabric, and observed outcome feedback is reflected
back into that active context. Optional Curiosity Fabric then turns unresolved
attention gaps into ranked questions/evidence requests without executing them.

The coordinator does not execute external actions, approve proposals, mutate
the connector, or promote working context into durable truth.
"""
from __future__ import annotations

from typing import Any


SCHEMA = "MSC-COGNITIVE-RUNTIME-1.1"


class CognitiveRuntimeCoordinator:
    """Join a bounded cycle engine to attention and optional curiosity stores."""

    def __init__(self, cycle_engine: Any, attention_store: Any, curiosity_store: Any | None = None):
        self.cycle_engine = cycle_engine
        self.attention_store = attention_store
        self.curiosity_store = curiosity_store

    def run(self, *, goal: str, observations: dict[str, Any] | None = None,
            constraints: list[str] | None = None) -> dict[str, Any]:
        result = self.cycle_engine.run(
            goal=goal,
            observations=observations or {},
            constraints=constraints or [],
        )
        cycle = result["cycle"]
        memory = cycle.get("memory_recall") or {}
        world = cycle.get("world_context") or {}
        attention = self.attention_store.focus_cycle(
            cycle_id=cycle["cycle_id"],
            goal=cycle["goal"],
            observations=cycle.get("observations") or {},
            constraints=cycle.get("constraints") or [],
            confidence=float(cycle.get("confidence") or 0.0),
            memory_items=memory.get("items") or [],
            world_entities=world.get("relevant_entities") or [],
            risks=cycle.get("risks") or [],
            world_summary=world.get("summary") or {},
        )
        curiosity = None
        if self.curiosity_store is not None:
            curiosity = self.curiosity_store.refresh(attention)
        cycle["attention_context"] = attention
        cycle["curiosity"] = curiosity
        cycle["attention_state_mutated"] = True
        cycle["durable_truth_promoted_from_attention"] = False
        return {
            **result,
            "schema": SCHEMA,
            "cycle": cycle,
            "attention": attention,
            "curiosity": curiosity,
        }

    def feedback(self, *, cycle_id: str, outcome: str, score: float,
                 notes: str = "") -> dict[str, Any]:
        result = self.cycle_engine.feedback(
            cycle_id=cycle_id,
            outcome=outcome,
            score=score,
            notes=notes,
        )
        attention = self.attention_store.record_outcome(
            cycle_id=cycle_id,
            outcome=outcome,
            score=score,
            notes=notes,
        )
        curiosity = None
        if self.curiosity_store is not None:
            curiosity = self.curiosity_store.refresh(attention)
        return {
            **result,
            "schema": SCHEMA,
            "attention": attention,
            "curiosity": curiosity,
        }

    def state(self) -> dict[str, Any]:
        brain = self.cycle_engine.state()
        attention = self.attention_store.state()
        curiosity = self.curiosity_store.state() if self.curiosity_store is not None else None
        summary = dict(brain.get("summary") or {})
        summary["attention"] = attention.get("summary") or {}
        if curiosity is not None:
            summary["curiosity"] = curiosity.get("summary") or {}
        return {
            **brain,
            "schema": SCHEMA,
            "summary": summary,
            "attention": attention,
            "curiosity": curiosity,
            "safety": {
                **(brain.get("safety") or {}),
                "working_context_is_durable_truth": False,
                "attention_can_execute": False,
                "attention_can_approve": False,
                "attention_can_mutate_world_model": False,
                "curiosity_can_search": False,
                "curiosity_can_execute": False,
            },
        }
