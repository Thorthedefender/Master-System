import tempfile
import unittest
from pathlib import Path

from services.fabric.msc_attention_fabric import AttentionFabricStore
from services.fabric.msc_cognitive_cycle import CognitiveCycleEngine
from services.fabric.msc_cognitive_runtime import CognitiveRuntimeCoordinator
from services.fabric.msc_conflict_fabric import ConflictResolutionStore
from services.fabric.msc_curiosity_fabric import CuriosityFabricStore
from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
from services.fabric.msc_logic_rules import LogicRuleStore
from services.fabric.msc_memory_fabric import MemoryFabricStore


class ConflictResolutionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.fabric = ExpandedCognitiveFabricStore(root / "fabric.sqlite3")
        self.conflicts = ConflictResolutionStore(root / "conflicts.sqlite3", self.fabric)

    def tearDown(self):
        self.tmp.cleanup()

    def test_detects_structured_observation_rule_conflict(self):
        cycle = {
            "cycle_id": "cycle-conflict",
            "observations": {"risk_level": "low", "ready": True},
            "logic": {"trace": [{"name": "risk rule", "derived": {"risk_level": "high"}}]},
            "world_context": {"relevant_entities": []},
        }
        result = self.conflicts.analyze(cycle)
        self.assertEqual(result["count"], 1)
        conflict = result["conflicts"][0]
        self.assertEqual(conflict["claim_key"], "risk_level")
        self.assertEqual(conflict["severity"], "high")
        self.assertEqual(conflict["status"], "open")
        self.assertEqual(len(conflict["candidates"]), 2)

    def test_same_value_from_multiple_sources_is_not_conflict(self):
        cycle = {
            "cycle_id": "cycle-agree",
            "observations": {"ready": True},
            "logic": {"trace": [{"name": "confirm", "derived": {"ready": True}}]},
            "world_context": {"relevant_entities": []},
        }
        self.assertEqual(self.conflicts.analyze(cycle)["count"], 0)

    def test_single_world_entity_can_conflict_with_observation(self):
        cycle = {
            "cycle_id": "cycle-world",
            "observations": {"healthy": False},
            "logic": {"trace": []},
            "world_context": {"relevant_entities": [{
                "entity_id": "runtime",
                "name": "runtime",
                "confidence": 0.95,
                "state": {"healthy": True},
            }]},
        }
        result = self.conflicts.analyze(cycle)
        self.assertTrue(any(x["claim_key"] == "healthy" for x in result["conflicts"]))

    def test_resolution_records_choice_without_mutating_authoritative_state(self):
        cycle = {
            "cycle_id": "cycle-resolve",
            "observations": {"requires_approval": True},
            "logic": {"trace": [{"name": "bad input", "derived": {"requires_approval": False}}]},
            "world_context": {"relevant_entities": []},
        }
        conflict = self.conflicts.analyze(cycle)["conflicts"][0]
        result = self.conflicts.resolve(conflict["conflict_id"], selected_value=True, notes="Owner confirmed gate remains required")
        resolved = result["conflict"]
        self.assertEqual(resolved["status"], "resolved")
        self.assertTrue(resolved["resolution"]["selected_value"])
        self.assertFalse(resolved["resolution"]["authoritative_state_mutated"])
        state = self.conflicts.state()
        self.assertFalse(state["safety"]["automatic_winner_selection"])
        self.assertFalse(state["safety"]["world_model_mutation"])
        self.assertFalse(state["safety"]["external_execution"])

    def test_runtime_routes_conflict_into_attention_without_auto_resolution(self):
        root = Path(self.tmp.name)
        logic = LogicRuleStore(root / "logic.sqlite3")
        logic.create_rule(
            name="Conflicting risk claim",
            when=[{"fact": "conflict_trigger", "op": "eq", "value": True}],
            then={"risk_level": "high"},
            priority=80,
        )
        memory = MemoryFabricStore(root / "memory.sqlite3", self.fabric)
        cycles = CognitiveCycleEngine(root / "cycles.sqlite3", self.fabric, logic, memory)
        attention = AttentionFabricStore(root / "attention.sqlite3", self.fabric)
        curiosity = CuriosityFabricStore(root / "curiosity.sqlite3", self.fabric)
        runtime = CognitiveRuntimeCoordinator(cycles, attention, curiosity, self.conflicts)
        result = runtime.run(
            goal="Evaluate conflicting risk evidence",
            observations={"conflict_trigger": True, "risk_level": "low"},
        )
        self.assertGreaterEqual(result["conflicts"]["count"], 1)
        self.assertFalse(result["cycle"]["conflict_winner_selected_automatically"])
        unresolved = " ".join(result["attention"]["unresolved"])
        self.assertIn("Conflicting evidence", unresolved)
        state = runtime.state()
        self.assertGreaterEqual(state["summary"]["conflicts"]["open"], 1)
        self.assertFalse(state["safety"]["conflict_auto_resolution"])


if __name__ == "__main__":
    unittest.main()
