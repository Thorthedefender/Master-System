#!/usr/bin/env python3
"""Specialty cognitive fabrics layered on the core MSC graph.

Keeping this extension separate lets the stable core fabric store remain small
while giving later engines explicit places to connect retrieval, skills,
uncertainty, causal models, language, consolidation and resource control.
"""
from __future__ import annotations

from services.fabric.msc_cognitive_fabric import CognitiveFabricStore, FabricSpec, FABRICS


EXTRA_FABRICS: tuple[FabricSpec, ...] = (
    FabricSpec("retrieval", "Retrieval Fabric", "memory", "Selects and ranks durable memories relevant to the active context."),
    FabricSpec("procedural_memory", "Procedural Memory", "memory", "Stores reusable procedures, skills and action patterns separately from factual memory."),
    FabricSpec("relational_memory", "Relational Memory", "memory", "Stores explicit typed relationships between memories, entities, events and concepts."),
    FabricSpec("memory_decay", "Memory Decay Fabric", "memory", "Reduces retrieval salience over time without silently deleting durable content."),
    FabricSpec("abstraction", "Abstraction Fabric", "reasoning", "Builds higher-level concepts from repeated lower-level patterns."),
    FabricSpec("compression", "Compression Fabric", "memory", "Reduces redundant information into compact summaries while preserving provenance."),
    FabricSpec("prediction", "Prediction Fabric", "reasoning", "Maintains explicit expectations about likely next states and outcomes."),
    FabricSpec("world_model", "World Model Fabric", "reasoning", "Represents entities, state, constraints and relationships used by simulation."),
    FabricSpec("causal_reasoning", "Causal Reasoning", "reasoning", "Tracks candidate cause/effect structure separately from simple association."),
    FabricSpec("decision", "Decision Fabric", "executive", "Arbitrates among candidate plans using goals, evidence, value and constraints."),
    FabricSpec("reward", "Reward / Value Fabric", "learning", "Represents outcome value used to strengthen or weaken future behavior."),
    FabricSpec("uncertainty", "Uncertainty Fabric", "control", "Carries confidence, missing-evidence and ambiguity signals through cognition."),
    FabricSpec("curiosity", "Curiosity Fabric", "learning", "Identifies useful unknowns and proposes information-seeking goals."),
    FabricSpec("language", "Language Fabric", "reasoning", "Represents structured linguistic input/output before communication handoff."),
    FabricSpec("communication", "Communication Fabric", "output", "Packages approved information for a human or downstream communication channel."),
    FabricSpec("spatial", "Spatial Fabric", "context", "Represents location, layout, containment and spatial relationships."),
    FabricSpec("consolidation", "Consolidation Fabric", "memory", "Promotes useful experience into durable memory and merges repeated learning."),
    FabricSpec("conflict_resolution", "Conflict Resolution", "control", "Detects competing conclusions, goals or plans and routes them for arbitration."),
    FabricSpec("sensor_fusion", "Sensor Fusion", "input", "Combines heterogeneous observations into a shared evidence state."),
    FabricSpec("homeostasis", "Homeostasis Fabric", "control", "Tracks system health and internal operating needs that should influence priorities."),
    FabricSpec("resource_management", "Resource Fabric", "executive", "Tracks compute, storage, time and service availability when choosing work."),
    FabricSpec("provenance", "Provenance Fabric", "context", "Keeps source, lineage and confidence attached to facts, memories and conclusions."),
    FabricSpec("counterfactual", "Counterfactual Fabric", "reasoning", "Explores how outcomes change when assumptions or actions are altered."),
    FabricSpec("skill_selection", "Skill Selection", "executive", "Matches candidate procedures and tools to the current goal without executing them."),
)


EXTRA_EDGES: tuple[tuple[str, str, str, float], ...] = (
    ("sensory", "sensor_fusion", "combine", 0.90),
    ("sensor_fusion", "attention", "evidence", 0.90),
    ("sensor_fusion", "provenance", "source", 0.75),
    ("ingest", "provenance", "artifact_lineage", 0.95),
    ("provenance", "identity", "attribution", 0.85),
    ("provenance", "learning", "candidate_source", 0.90),
    ("provenance", "retrieval", "evidence_index", 0.82),
    ("working_memory", "retrieval", "query", 0.95),
    ("retrieval", "semantic_memory", "recall", 0.90),
    ("retrieval", "episodic_memory", "recall", 0.85),
    ("retrieval", "procedural_memory", "recall", 0.75),
    ("retrieval", "relational_memory", "recall", 0.78),
    ("retrieval", "working_memory", "return", 0.95),
    ("semantic_memory", "abstraction", "patterns", 0.80),
    ("episodic_memory", "abstraction", "patterns", 0.70),
    ("relational_memory", "knowledge", "relations", 0.88),
    ("provenance", "relational_memory", "lineage", 0.82),
    ("abstraction", "knowledge", "concept", 0.85),
    ("knowledge", "compression", "summarize", 0.70),
    ("compression", "semantic_memory", "compact", 0.75),
    ("evaluation", "consolidation", "promote", 0.90),
    ("learning", "consolidation", "candidate", 0.90),
    ("consolidation", "semantic_memory", "store", 0.95),
    ("consolidation", "episodic_memory", "store", 0.85),
    ("consolidation", "procedural_memory", "skill", 0.75),
    ("consolidation", "relational_memory", "link", 0.78),
    ("metacognition", "memory_decay", "regulate", 0.55),
    ("memory_decay", "retrieval", "salience", 0.60),
    ("knowledge", "world_model", "state", 0.85),
    ("spatial", "world_model", "space", 0.80),
    ("timeline", "world_model", "time", 0.80),
    ("provenance", "world_model", "lineage", 0.70),
    ("world_model", "prediction", "model", 0.90),
    ("prediction", "simulation", "forecast", 0.90),
    ("world_model", "causal_reasoning", "structure", 0.80),
    ("logic", "causal_reasoning", "constraints", 0.75),
    ("causal_reasoning", "prediction", "cause_effect", 0.85),
    ("simulation", "counterfactual", "baseline", 0.80),
    ("counterfactual", "planning", "alternatives", 0.75),
    ("uncertainty", "attention", "priority", 0.75),
    ("logic", "uncertainty", "confidence", 0.80),
    ("prediction", "uncertainty", "error_bound", 0.75),
    ("uncertainty", "curiosity", "unknown", 0.80),
    ("curiosity", "goals", "question", 0.70),
    ("evaluation", "reward", "value", 0.90),
    ("reward", "learning", "reinforce", 0.95),
    ("reward", "decision", "utility", 0.75),
    ("planning", "decision", "candidate", 0.90),
    ("goals", "decision", "priority", 0.90),
    ("uncertainty", "decision", "confidence", 0.80),
    ("conflict_resolution", "decision", "arbitrate", 0.90),
    ("logic", "conflict_resolution", "conflict", 0.75),
    ("decision", "safety", "selected_candidate", 0.95),
    ("procedural_memory", "skill_selection", "skills", 0.90),
    ("planning", "skill_selection", "need", 0.75),
    ("skill_selection", "decision", "capability", 0.75),
    ("language", "working_memory", "linguistic_context", 0.80),
    ("working_memory", "language", "compose", 0.70),
    ("language", "communication", "message", 0.90),
    ("safety", "communication", "gate", 0.90),
    ("homeostasis", "salience", "internal_need", 0.85),
    ("homeostasis", "goals", "maintenance_goal", 0.70),
    ("resource_management", "planning", "capacity", 0.85),
    ("resource_management", "decision", "cost", 0.80),
    ("metacognition", "uncertainty", "monitor", 0.90),
    ("orchestration", "resource_management", "schedule", 0.75),
)


class ExpandedCognitiveFabricStore(CognitiveFabricStore):
    """Core store plus explicit specialty fabric nodes and pathways."""

    @property
    def fabric_ids(self) -> set[str]:
        return {spec.fabric_id for spec in (*FABRICS, *EXTRA_FABRICS)}

    def _init_db(self) -> None:
        super()._init_db()
        # Reuse the core store's locking/connection policy.  Nodes/edges are
        # declarative and idempotent, so upgrades can safely add new fabrics.
        from services.fabric.msc_cognitive_fabric import _utcnow
        now = _utcnow()
        with self._lock, self._connect() as con:
            for spec in EXTRA_FABRICS:
                con.execute(
                    """INSERT INTO fabric_nodes(fabric_id,title,category,role,activation,updated_at)
                       VALUES(?,?,?,?,0,?)
                       ON CONFLICT(fabric_id) DO UPDATE SET
                         title=excluded.title,category=excluded.category,role=excluded.role""",
                    (spec.fabric_id, spec.title, spec.category, spec.role, now),
                )
            for source, target, kind, weight in EXTRA_EDGES:
                con.execute(
                    """INSERT INTO fabric_edges(source,target,kind,weight,uses,updated_at)
                       VALUES(?,?,?,?,0,?)
                       ON CONFLICT(source,target,kind) DO NOTHING""",
                    (source, target, kind, weight, now),
                )
