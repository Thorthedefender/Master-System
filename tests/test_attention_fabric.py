import tempfile
import unittest
from pathlib import Path

from services.fabric.msc_attention_fabric import AttentionFabricStore
from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore


class AttentionFabricTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.fabric = ExpandedCognitiveFabricStore(root / "fabric.sqlite3")
        self.attention = AttentionFabricStore(root / "attention.sqlite3", self.fabric)

    def tearDown(self):
        self.tmp.cleanup()

    def test_focus_cycle_tracks_goal_evidence_and_questions(self):
        state = self.attention.focus_cycle(
            cycle_id="cycle-1",
            goal="Plan safe deployment",
            observations={"risk_level": "high"},
            constraints=["Preserve rollback"],
            confidence=0.35,
            memory_items=[{
                "memory_id": "mem-1",
                "kind": "procedural",
                "subject": "Safe deploy",
                "content": "Validate, health check, rollback, approval.",
                "retrieval_score": 0.72,
                "confidence": 0.9,
            }],
            world_entities=[{
                "entity_id": "entity-1",
                "kind": "service",
                "name": "runtime",
                "state": {"healthy": True},
                "confidence": 0.95,
                "salience": 0.9,
            }],
            risks=["High-risk operation requires review."],
            world_summary={"open_predictions": 1, "average_prediction_error": 0.5},
        )
        self.assertEqual(state["goal"], "Plan safe deployment")
        self.assertEqual(state["cycle_id"], "cycle-1")
        self.assertTrue(state["unresolved"])
        types = {item["item_type"] for item in state["items"] if item["status"] == "active"}
        self.assertIn("goal", types)
        self.assertIn("memory", types)
        self.assertIn("world_entity", types)
        self.assertIn("constraint", types)
        self.assertIn("question", types)
        codes = {item["code"] for item in state["metacognition"] if item["status"] == "open"}
        self.assertIn("low_confidence", codes)
        self.assertIn("world_model_calibration", codes)

    def test_new_focus_stales_old_attention_instead_of_deleting_it(self):
        first = self.attention.focus_cycle(
            cycle_id="cycle-a", goal="First goal", observations={}, constraints=[], confidence=0.8,
            memory_items=[{"memory_id": "m1", "subject": "Old", "content": "old", "retrieval_score": 0.5, "confidence": 0.8}],
        )
        old_ids = {item["item_id"] for item in first["items"]}
        second = self.attention.focus_cycle(
            cycle_id="cycle-b", goal="Second goal", observations={}, constraints=[], confidence=0.8,
            world_entities=[{"entity_id": "e2", "name": "new", "kind": "service", "state": {}, "salience": 0.7, "confidence": 0.9}],
        )
        self.assertEqual(first["session_id"], second["session_id"])
        stale = {item["item_id"] for item in second["items"] if item["status"] == "stale"}
        self.assertTrue(old_ids & stale)
        self.assertEqual(second["goal"], "Second goal")

    def test_outcome_updates_context_without_becoming_world_state(self):
        focused = self.attention.focus_cycle(
            cycle_id="cycle-1", goal="Test outcome", observations={}, constraints=[], confidence=0.55,
        )
        updated = self.attention.record_outcome(cycle_id="cycle-1", outcome="Passed", score=0.9, notes="Useful pattern")
        self.assertEqual(updated["session_id"], focused["session_id"])
        self.assertEqual(updated["status"], "feedback_received")
        self.assertEqual(updated["outcome"]["outcome"], "Passed")
        state = self.attention.state()
        self.assertFalse(state["safety"]["working_context_is_durable_truth"])
        self.assertFalse(state["safety"]["world_model_mutation"])

    def test_attention_state_is_inspectable(self):
        self.attention.focus_cycle(cycle_id="cycle-x", goal="Inspect context", observations={"x": 1}, constraints=[], confidence=0.8)
        state = self.attention.state()
        self.assertTrue(state["summary"]["has_active_context"])
        self.assertGreater(state["summary"]["active_items"], 0)
        self.assertTrue(state["events"])
        self.assertFalse(state["safety"]["external_execution"])


if __name__ == "__main__":
    unittest.main()
