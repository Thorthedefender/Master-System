import tempfile
import unittest
from pathlib import Path

from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
from services.fabric.msc_homeostasis_fabric import HomeostasisResourceStore


class HomeostasisResourceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.fabric = ExpandedCognitiveFabricStore(root / "fabric.sqlite3")
        self.store = HomeostasisResourceStore(root / "homeostasis.sqlite3", self.fabric)

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_resource_telemetry_stays_unknown(self):
        cycle = {"cycle_id": "c1", "confidence": 0.8, "world_context": {"summary": {}}}
        result = self.store.assess(cycle, attention={"load_score": 0.2, "unresolved": []})
        self.assertTrue(result["signals"]["resource_telemetry_unknown"])
        self.assertEqual(result["signals"]["resource_observations"], 0)
        self.assertFalse(result["safety"]["fabricated_resource_telemetry"])

    def test_low_confidence_and_high_load_create_regulatory_needs(self):
        cycle = {"cycle_id": "c2", "confidence": 0.2, "world_context": {"summary": {}}}
        result = self.store.assess(
            cycle,
            attention={"load_score": 0.9, "unresolved": ["missing evidence"]},
            curiosity={"items": [{"status": "open"}]},
        )
        codes = {x["code"] for x in result["needs"]}
        self.assertIn("reduce_cognitive_load", codes)
        self.assertIn("increase_evidence_confidence", codes)
        self.assertEqual(result["status"], "needs_attention")

    def test_explicit_resource_constraint_is_preserved(self):
        self.store.observe_resource(
            resource_id="gpu-local",
            resource_kind="compute",
            state={"status": "limited", "available_fraction": 0.1},
            source="owner-telemetry",
            confidence=0.95,
        )
        result = self.store.assess(
            {"cycle_id": "c3", "confidence": 0.8, "world_context": {"summary": {}}},
            attention={"load_score": 0.3, "unresolved": []},
        )
        self.assertFalse(result["signals"]["resource_telemetry_unknown"])
        self.assertEqual(result["signals"]["constrained_resources"], 1)
        self.assertEqual(result["status"], "blocked")
        self.assertIn("respect_resource_constraints", {x["code"] for x in result["needs"]})

    def test_needs_become_stale_when_condition_clears(self):
        self.store.assess(
            {"cycle_id": "c4", "confidence": 0.1, "world_context": {"summary": {}}},
            attention={"load_score": 0.1, "unresolved": []},
        )
        self.store.assess(
            {"cycle_id": "c5", "confidence": 0.9, "world_context": {"summary": {}}},
            attention={"load_score": 0.1, "unresolved": []},
        )
        need = next(x for x in self.store.state()["needs"] if x["code"] == "increase_evidence_confidence")
        self.assertEqual(need["status"], "stale")


if __name__ == "__main__":
    unittest.main()
