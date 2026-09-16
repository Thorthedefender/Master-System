import tempfile
import unittest
from pathlib import Path

from services.fabric.msc_attention_fabric import AttentionFabricStore
from services.fabric.msc_cognitive_cycle import CognitiveCycleEngine
from services.fabric.msc_cognitive_runtime import CognitiveRuntimeCoordinator
from services.fabric.msc_conflict_fabric import ConflictResolutionStore
from services.fabric.msc_curiosity_fabric import CuriosityFabricStore
from services.fabric.msc_decision_matrix import DecisionEvidenceStore
from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
from services.fabric.msc_homeostasis_fabric import HomeostasisResourceStore
from services.fabric.msc_logic_rules import LogicRuleStore
from services.fabric.msc_memory_fabric import MemoryFabricStore


class HomeostasisRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        fabric = ExpandedCognitiveFabricStore(root / "fabric.sqlite3")
        logic = LogicRuleStore(root / "logic.sqlite3")
        memory = MemoryFabricStore(root / "memory.sqlite3", fabric)
        cycles = CognitiveCycleEngine(root / "cycles.sqlite3", fabric, logic, memory)
        attention = AttentionFabricStore(root / "attention.sqlite3", fabric)
        curiosity = CuriosityFabricStore(root / "curiosity.sqlite3", fabric)
        conflicts = ConflictResolutionStore(root / "conflicts.sqlite3", fabric)
        decisions = DecisionEvidenceStore(root / "decisions.sqlite3", fabric)
        self.homeostasis = HomeostasisResourceStore(root / "homeostasis.sqlite3", fabric)
        self.runtime = CognitiveRuntimeCoordinator(
            cycles, attention, curiosity, conflicts, decisions, self.homeostasis
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_cycle_emits_homeostasis_after_decision_matrix(self):
        result = self.runtime.run(goal="Investigate a new uncertain topic")
        self.assertIsNotNone(result["decision_matrix"])
        self.assertIsNotNone(result["homeostasis"])
        self.assertFalse(result["cycle"]["homeostasis_retroactively_rewrites_decision"])
        self.assertTrue(result["homeostasis"]["signals"]["resource_telemetry_unknown"])
        self.assertFalse(result["homeostasis"]["safety"]["fabricated_resource_telemetry"])

    def test_explicit_resource_constraint_is_visible_to_runtime_state(self):
        self.homeostasis.observe_resource(
            resource_id="storage-primary",
            resource_kind="storage",
            state={"status": "limited", "remaining_fraction": 0.1},
            source="test-provider",
            confidence=1.0,
        )
        result = self.runtime.run(goal="Plan within known storage capacity")
        self.assertEqual(result["homeostasis"]["status"], "blocked")
        state = self.runtime.state()
        self.assertEqual(state["summary"]["homeostasis"]["resources_constrained"], 1)
        self.assertFalse(state["safety"]["resource_telemetry_can_be_fabricated"])
        self.assertFalse(state["safety"]["homeostasis_can_execute"])


if __name__ == "__main__":
    unittest.main()
