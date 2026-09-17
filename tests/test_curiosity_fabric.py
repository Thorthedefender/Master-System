import tempfile
import unittest
from pathlib import Path

from services.fabric.msc_attention_fabric import AttentionFabricStore
from services.fabric.msc_cognitive_cycle import CognitiveCycleEngine
from services.fabric.msc_cognitive_runtime import CognitiveRuntimeCoordinator
from services.fabric.msc_curiosity_fabric import CuriosityFabricStore
from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
from services.fabric.msc_logic_rules import LogicRuleStore
from services.fabric.msc_memory_fabric import MemoryFabricStore


class CuriosityFabricTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.fabric = ExpandedCognitiveFabricStore(root / "fabric.sqlite3")
        self.attention = AttentionFabricStore(root / "attention.sqlite3", self.fabric)
        self.curiosity = CuriosityFabricStore(root / "curiosity.sqlite3", self.fabric)

    def tearDown(self):
        self.tmp.cleanup()

    def test_unresolved_attention_generates_ranked_questions(self):
        focus = self.attention.focus_cycle(
            cycle_id="cycle-gap",
            goal="Understand an unfamiliar failure",
            observations={},
            constraints=[],
            confidence=0.2,
            memory_items=[],
            world_entities=[],
        )
        result = self.curiosity.refresh(focus)
        self.assertGreater(result["created_or_refreshed"], 0)
        state = self.curiosity.state()
        self.assertGreater(state["summary"]["open"], 0)
        self.assertTrue(any(item["evidence_kind"] in {"observation", "memory", "evidence"} for item in state["items"]))
        self.assertFalse(state["safety"]["performs_search"])
        self.assertFalse(state["safety"]["executes_actions"])
        self.assertFalse(state["safety"]["questions_are_truth"])

    def test_refresh_deduplicates_same_question(self):
        focus = self.attention.focus_cycle(
            cycle_id="cycle-one",
            goal="Need evidence",
            observations={},
            constraints=[],
            confidence=0.1,
        )
        self.curiosity.refresh(focus)
        before = self.curiosity.state()["summary"]["open"]
        self.curiosity.refresh(focus)
        after = self.curiosity.state()["summary"]["open"]
        self.assertEqual(before, after)

    def test_owner_can_resolve_question_without_execution(self):
        focus = self.attention.focus_cycle(
            cycle_id="cycle-resolve",
            goal="Resolve a knowledge gap",
            observations={},
            constraints=[],
            confidence=0.3,
        )
        item = self.curiosity.refresh(focus)["items"][0]
        resolved = self.curiosity.resolve(item["item_id"], "Evidence reviewed manually")
        self.assertEqual(resolved["item"]["status"], "resolved")
        self.assertEqual(resolved["item"]["resolution_notes"], "Evidence reviewed manually")

    def test_runtime_emits_curiosity_after_attention(self):
        root = Path(self.tmp.name)
        logic = LogicRuleStore(root / "logic.sqlite3")
        memory = MemoryFabricStore(root / "memory.sqlite3", self.fabric)
        cycles = CognitiveCycleEngine(root / "cycles.sqlite3", self.fabric, logic, memory)
        runtime = CognitiveRuntimeCoordinator(cycles, self.attention, self.curiosity)
        result = runtime.run(goal="Investigate a brand new topic")
        self.assertIsNotNone(result["curiosity"])
        self.assertGreaterEqual(result["curiosity"]["created_or_refreshed"], 1)
        state = runtime.state()
        self.assertIn("curiosity", state["summary"])
        self.assertFalse(state["safety"]["curiosity_can_search"])
        self.assertFalse(state["safety"]["curiosity_can_execute"])


if __name__ == "__main__":
    unittest.main()
