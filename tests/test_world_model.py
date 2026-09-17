import tempfile
import unittest
from pathlib import Path

from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
from services.fabric.msc_memory_fabric import MemoryFabricStore
from services.fabric.msc_world_model import WorldModelStore


class WorldModelTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.fabric = ExpandedCognitiveFabricStore(root / "fabric.sqlite3")
        self.memory = MemoryFabricStore(root / "memory.sqlite3", self.fabric)
        self.world = WorldModelStore(root / "world.sqlite3", self.fabric, self.memory)

    def tearDown(self):
        self.tmp.cleanup()

    def test_observation_merges_entity_state(self):
        first = self.world.observe(kind="service", name="ingest", state={"online": True, "queue": 2}, confidence=0.9)["entity"]
        second = self.world.observe(kind="service", name="ingest", state={"queue": 3, "healthy": True}, confidence=0.95)["entity"]
        self.assertEqual(first["entity_id"], second["entity_id"])
        self.assertTrue(second["state"]["online"])
        self.assertEqual(second["state"]["queue"], 3)
        self.assertTrue(second["state"]["healthy"])

    def test_counterfactual_simulation_does_not_mutate_world(self):
        dependency = self.world.observe(kind="service", name="database", state={"online": True}, confidence=0.9)["entity"]
        app = self.world.observe(kind="service", name="app", state={"online": True}, confidence=0.9)["entity"]
        self.world.relate(source_id=app["entity_id"], predicate="depends_on", target_id=dependency["entity_id"], confidence=0.95)
        sim = self.world.simulate(changes=[{"entity_id": dependency["entity_id"], "state": {"online": False}}], assumptions=["Database outage"])
        self.assertFalse(sim["authoritative_mutation"])
        impacted = {x["entity_id"] for x in sim["derived_impacts"]}
        self.assertIn(app["entity_id"], impacted)
        current = next(x for x in self.world.state()["entities"] if x["entity_id"] == dependency["entity_id"])
        self.assertTrue(current["state"]["online"])

    def test_prediction_resolution_produces_error_and_learning_memory(self):
        prediction = self.world.predict(
            subject="Update health remains green",
            expected={"healthy": True, "error_count": 0},
            basis=["service:master"],
            confidence=0.8,
        )["prediction"]
        result = self.world.resolve_prediction(
            prediction_id=prediction["prediction_id"],
            observed={"healthy": False, "error_count": 2},
            notes="Health check failed after update candidate.",
        )
        self.assertGreater(result["prediction"]["error_score"], 0.5)
        self.assertLess(result["accuracy"], 0.5)
        self.assertIsNotNone(result["learned_memory_id"])
        memory = self.memory.get(result["learned_memory_id"])
        self.assertEqual(memory["kind"], "episodic")
        self.assertEqual(memory["source_ref"], prediction["prediction_id"])
        self.assertIn("prediction-error", memory["tags"])

    def test_resolving_prediction_twice_is_idempotent(self):
        prediction = self.world.predict(subject="Queue stays empty", expected={"queue": 0})["prediction"]
        first = self.world.resolve_prediction(prediction_id=prediction["prediction_id"], observed={"queue": 0})
        second = self.world.resolve_prediction(prediction_id=prediction["prediction_id"], observed={"queue": 99})
        self.assertEqual(first["prediction"]["error_score"], 0.0)
        self.assertTrue(second["already_resolved"])
        self.assertEqual(second["prediction"]["error_score"], 0.0)


if __name__ == "__main__":
    unittest.main()
