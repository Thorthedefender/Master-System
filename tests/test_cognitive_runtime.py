import tempfile
import unittest
from pathlib import Path

from services.fabric.msc_attention_fabric import AttentionFabricStore
from services.fabric.msc_cognitive_cycle import CognitiveCycleEngine
from services.fabric.msc_cognitive_runtime import CognitiveRuntimeCoordinator
from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
from services.fabric.msc_logic_rules import LogicRuleStore
from services.fabric.msc_memory_fabric import MemoryFabricStore


class CognitiveRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.fabric = ExpandedCognitiveFabricStore(root / "fabric.sqlite3")
        self.logic = LogicRuleStore(root / "logic.sqlite3")
        self.memory = MemoryFabricStore(root / "memory-fabric.sqlite3", self.fabric)
        self.cycles = CognitiveCycleEngine(root / "cycles.sqlite3", self.fabric, self.logic, self.memory)
        self.attention = AttentionFabricStore(root / "attention.sqlite3", self.fabric)
        self.runtime = CognitiveRuntimeCoordinator(self.cycles, self.attention)

    def tearDown(self):
        self.tmp.cleanup()

    def test_expanded_topology_keeps_round_integration_paths(self):
        state = self.fabric.snapshot(event_limit=5, memory_limit=5)
        fabric_ids = {item["fabric_id"] for item in state["nodes"]}
        required_nodes = {
            "ingest",
            "provenance",
            "identity",
            "learning",
            "retrieval",
            "relational_memory",
            "decision",
            "safety",
            "consolidation",
        }
        self.assertTrue(required_nodes.issubset(fabric_ids))

        edges = {
            (item["source"], item["target"], item["kind"])
            for item in state["edges"]
        }
        required_edges = {
            ("ingest", "provenance", "artifact_lineage"),
            ("provenance", "identity", "attribution"),
            ("provenance", "learning", "candidate_source"),
            ("provenance", "retrieval", "evidence_index"),
            ("retrieval", "relational_memory", "recall"),
            ("evaluation", "consolidation", "promote"),
            ("consolidation", "semantic_memory", "store"),
            ("planning", "decision", "candidate"),
            ("decision", "safety", "selected_candidate"),
        }
        self.assertTrue(required_edges.issubset(edges))

    def test_cycle_refreshes_active_attention_context(self):
        self.memory.encode(
            kind="semantic",
            subject="Deployment safety",
            content="Preserve rollback and require health checks.",
            tags=["deployment", "safety"],
            importance=0.8,
            confidence=0.95,
        )
        result = self.runtime.run(
            goal="Plan a safe deployment",
            observations={"risk_level": "high"},
            constraints=["Preserve rollback"],
        )
        cycle = result["cycle"]
        attention = result["attention"]
        self.assertEqual(attention["cycle_id"], cycle["cycle_id"])
        self.assertEqual(attention["goal"], cycle["goal"])
        self.assertIn("attention_context", cycle)
        self.assertFalse(cycle["durable_truth_promoted_from_attention"])
        self.assertGreater(len(attention["items"]), 0)

    def test_feedback_reflects_into_working_context(self):
        cycle = self.runtime.run(goal="Learn from observed outcome")["cycle"]
        feedback = self.runtime.feedback(
            cycle_id=cycle["cycle_id"],
            outcome="Validation succeeded",
            score=0.8,
            notes="Keep the validation sequence.",
        )
        self.assertEqual(feedback["attention"]["status"], "feedback_received")
        self.assertEqual(feedback["attention"]["outcome"]["outcome"], "Validation succeeded")

    def test_runtime_state_exposes_attention_without_execution_power(self):
        self.runtime.run(goal="Inspect metacognitive state")
        state = self.runtime.state()
        self.assertTrue(state["attention"]["summary"]["has_active_context"])
        self.assertIn("attention", state["summary"])
        self.assertFalse(state["safety"]["working_context_is_durable_truth"])
        self.assertFalse(state["safety"]["attention_can_execute"])
        self.assertFalse(state["safety"]["attention_can_approve"])
        self.assertFalse(state["safety"]["attention_can_mutate_world_model"])


if __name__ == "__main__":
    unittest.main()
