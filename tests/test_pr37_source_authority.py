import tempfile
import unittest
from pathlib import Path

from services.fabric.msc_conflict_fabric import ConflictResolutionStore


class SourceAuthorityTests(unittest.TestCase):
    def test_conflicting_sources_preserved_and_new_source_reopens(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = ConflictResolutionStore(Path(tmp) / "conflicts.db")
            cycle = {"cycle_id": "a", "observations": {"queue": 99},
                     "logic": {"trace": [{"rule_id": "r", "proposed": {"queue": 99}},
                                         {"rule_id": "r", "proposed": {"queue": 99}}]},
                     "world_context": {"relevant_entities": [{"entity_id": "service-a",
                         "name": "service", "confidence": .1, "state": {"queue": 2},
                         "freshness": {"current_evidence_eligible": True}}]}}
            conflict = store.analyze(cycle)["conflicts"][0]
            self.assertEqual(conflict["claim_key"], "queue")
            self.assertEqual(conflict["candidates"][0]["value"], 2)
            self.assertEqual(len(conflict["candidates"]), 3)
            self.assertIsNone(conflict["authority_review"]["automatic_winner"])
            with self.assertRaisesRegex(ValueError, "not_in_conflict"):
                store.resolve(conflict["conflict_id"], selected_value=42)
            store.resolve(conflict["conflict_id"], selected_value=2)
            cycle["cycle_id"] = "b"
            cycle["logic"]["trace"] = [{"rule_id": "r2", "proposed": {"queue": 99}}]
            reopened = store.analyze(cycle)["conflicts"][0]
            self.assertEqual(reopened["status"], "open")
            self.assertIsNone(reopened["resolution"])
            self.assertEqual(len(reopened["candidates"]), 4)
            self.assertFalse(reopened["authority_review"]["grants_authority"])
