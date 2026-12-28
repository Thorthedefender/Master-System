import tempfile
import threading
import unittest
from pathlib import Path

from services.fabric.msc_world_model import WorldModelStore, StateRevisionConflict


class WorldRevisionTests(unittest.TestCase):
    def test_independent_writers_one_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "world.db"
            first, second = WorldModelStore(path), WorldModelStore(path)
            revision = first.state()["snapshot"]["revision"]
            barrier = threading.Barrier(2)
            results = []
            def write(store, value):
                barrier.wait(3)
                try:
                    results.append(store.observe(kind="service", name="fixture",
                        state={"queue": value}, expected_revision=revision))
                except StateRevisionConflict as exc:
                    results.append(exc.receipt())
            threads = [threading.Thread(target=write, args=(store, value))
                       for store, value in ((first, 1), (second, 2))]
            for t in threads: t.start()
            for t in threads: t.join(5)
            self.assertEqual(len(results), 2)
            winner = next(x for x in results if x["ok"])
            loser = next(x for x in results if not x["ok"])
            self.assertEqual(loser["actual_revision"], winner["revision"]["after"])
            self.assertEqual(first.state()["entities"][0]["state"], winner["entity"]["state"])
            self.assertTrue(loser["mutation_held"])
            self.assertEqual(first.state()["summary"]["entities"], 1)

    def test_stale_prediction_resolution_has_no_effect(self):
        with tempfile.TemporaryDirectory() as tmp:
            world = WorldModelStore(Path(tmp) / "world.db")
            created = world.predict(subject="fixture", expected={"ok": True})
            revision = created["revision"]["after"]
            world.observe(kind="service", name="fixture", state={"ok": True})
            with self.assertRaises(StateRevisionConflict):
                world.resolve_prediction(prediction_id=created["prediction"]["prediction_id"],
                                         observed={"ok": True}, expected_revision=revision)
            self.assertEqual(world.state()["summary"]["open_predictions"], 1)
            with self.assertRaises(ValueError):
                world.observe(kind="service", name="bad", state={}, expected_revision=True)
