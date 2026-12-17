import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.fabric.msc_world_model import WorldModelStore


class WorldSnapshotTests(unittest.TestCase):
    def test_restart_revision_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "world.db"
            world = WorldModelStore(path)
            entity = world.observe(kind="service", name="fixture", state={"online": True})["entity"]
            snapshot = world.state(limit=1)
            revision = snapshot["snapshot"]["revision"]
            self.assertGreater(revision, 0)
            self.assertTrue(world.revision_matches(revision))
            with sqlite3.connect(path) as con:
                con.execute("BEGIN")
                con.execute("UPDATE world_entities SET name='uncommitted' WHERE entity_id=?", (entity["entity_id"],))
                con.rollback()
            restored = WorldModelStore(path)
            report = restored.state(limit=1)
            self.assertEqual(report["snapshot"]["revision"], revision)
            self.assertEqual(report["snapshot"]["restored_revision"], revision)
            self.assertFalse(report["snapshot"]["restored_evidence_is_current"])
            self.assertEqual(report["entities"][0]["name"], "fixture")
            restored.observe(kind="service", name="second", state={"online": False})
            self.assertFalse(world.revision_matches(revision))
            self.assertEqual(len(world.state(limit=1)["entities"]), 1)
            self.assertEqual(world.state(limit=1)["summary"]["entities"], 2)

    def test_simulation_event_invalidates_projection_without_entity_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            world = WorldModelStore(Path(tmp) / "world.db")
            item = world.observe(kind="service", name="fixture", state={"online": True})["entity"]
            before = world.state()
            world.simulate(changes=[{"entity_id": item["entity_id"], "state": {"online": False}}])
            after = world.state()
            self.assertGreater(after["snapshot"]["revision"], before["snapshot"]["revision"])
            self.assertEqual([{k: v for k, v in x.items() if k != "freshness"} for x in before["entities"]],
                             [{k: v for k, v in x.items() if k != "freshness"} for x in after["entities"]])
