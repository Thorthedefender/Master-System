import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path

from services.fabric.msc_observation_freshness import ObservationFreshness
from services.fabric.msc_world_model import WorldModelStore
from services.fabric.msc_cognitive_cycle import CognitiveCycleEngine


class FreshnessTests(unittest.TestCase):
    def test_monotonic_expiry_and_future_timestamp(self):
        wall = datetime(2026, 1, 1, tzinfo=timezone.utc)
        mono = [0.]
        cache = ObservationFreshness(monotonic=lambda: mono[0], wall=lambda: wall)
        row = {"updated_at": wall.isoformat()}
        cache.record("x", row)
        self.assertTrue(cache.classify("x", row, "service")["current_evidence_eligible"])
        mono[0] = 60
        self.assertEqual(cache.classify("x", row, "service")["status"], "expired")
        future = {"updated_at": (wall + timedelta(seconds=1)).isoformat()}
        cache.record("x", future)
        self.assertEqual(cache.classify("x", future, "service")["status"], "future_timestamp")
        self.assertEqual(cache.classify("x", {"updated_at": "bad"}, "service")["status"], "invalid_timestamp")

    def test_partial_merge_and_restart_excluded_from_native_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "world.db"
            world = WorldModelStore(path)
            world.observe(kind="service", name="app", state={"online": True, "queue": 0})
            engine = CognitiveCycleEngine.__new__(CognitiveCycleEngine)
            engine.world = world
            self.assertEqual(len(engine._world_context("app", {})["relevant_entities"]), 1)
            world.observe(kind="service", name="app", state={"queue": 1})
            context = engine._world_context("app", {})
            self.assertEqual(context["relevant_entities"], [])
            self.assertTrue(context["freshness"]["refresh_requested"])
            self.assertFalse(context["freshness"]["refresh_dispatched"])
            world.observe(kind="service", name="app", state={"online": True, "queue": 1})
            self.assertEqual(len(engine._world_context("app", {})["relevant_entities"]), 1)
            engine.world = WorldModelStore(path)
            self.assertEqual(engine._world_context("app", {})["relevant_entities"], [])
            self.assertEqual(engine.world.state()["summary"]["entities"], 1)
