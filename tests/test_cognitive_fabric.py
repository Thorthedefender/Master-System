import tempfile
import unittest
from pathlib import Path

from services.fabric.msc_cognitive_fabric import CognitiveFabricStore


class CognitiveFabricTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = CognitiveFabricStore(Path(self.tmp.name) / "fabric.sqlite3")

    def tearDown(self):
        self.tmp.cleanup()

    def test_seeded_topology(self):
        state = self.store.snapshot()
        self.assertGreaterEqual(state["totals"]["fabrics"], 20)
        self.assertGreaterEqual(state["totals"]["connections"], 30)
        self.assertEqual(state["totals"]["memories"], 0)

    def test_learning_persists_and_activates_graph(self):
        learned = self.store.learn(
            subject="MSC update boundary",
            content="Runtime updates are health-gated and roll back on failure.",
            tags=["msc", "updates", "safety"],
            importance=0.9,
        )
        self.assertTrue(learned["ok"])
        state = self.store.snapshot()
        self.assertEqual(state["totals"]["memories"], 1)
        active = {x["fabric_id"]: x["activation"] for x in state["nodes"]}
        self.assertGreater(active["learning"], 0)
        self.assertGreater(active["knowledge"], 0)

    def test_reasoning_retrieves_related_memory_without_executing_action(self):
        self.store.learn(
            subject="Receipt rule",
            content="Approved ingest handoffs use destination APIs and return receipts.",
            tags=["ingest", "receipt", "adapter"],
            importance=0.85,
        )
        result = self.store.reason(goal="How should an ingest adapter confirm a handoff?", premises=["Use approved routes only"])
        reasoning = result["reasoning"]
        self.assertTrue(reasoning["associations"])
        self.assertIn("Receipt rule", [x["subject"] for x in reasoning["associations"]])
        state = self.store.snapshot()
        self.assertFalse(state["safety"]["external_actions_executed"])

    def test_unknown_fabric_is_rejected(self):
        with self.assertRaises(ValueError):
            self.store.pulse("logic", "definitely_not_a_fabric")


if __name__ == "__main__":
    unittest.main()
