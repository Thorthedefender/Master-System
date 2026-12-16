import tempfile
import unittest
from pathlib import Path
from contextlib import closing

from services.fabric.msc_world_model import WorldModelStore
from services.fabric import msc_world_subscription as subscription


class WorldSubscriptionTests(unittest.TestCase):
    def test_restart_replay_and_stale_cursor(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "world.db"
            world = WorldModelStore(path)
            world.observe(kind="service", name="fixture", state={"ready": True})
            world.observe(kind="service", name="fixture", state={"ready": False})
            self.assertEqual(world.subscription_status()["head"], 2)
            with closing(world._connect()) as con:
                con.execute("BEGIN IMMEDIATE")
                self.assertEqual(subscription.advance(con, expected_cursor=0, limit=1)["cursor"], 1)
                con.rollback()
            restored = WorldModelStore(path)
            self.assertEqual(restored.subscription_status()["cursor"], 0)
            self.assertEqual(restored.advance_subscription(expected_cursor=0, limit=1)["processed"], 1)
            self.assertFalse(world.advance_subscription(expected_cursor=0)["ok"])
            self.assertEqual(world.advance_subscription(expected_cursor=1)["cursor"], 2)
            self.assertEqual(restored.advance_subscription(expected_cursor=2)["processed"], 0)
            with closing(world._connect()) as con:
                self.assertEqual(con.execute("SELECT COUNT(*) FROM world_subscription_receipt").fetchone()[0], 2)

    def test_event_rollback_and_bounded_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            world = WorldModelStore(Path(tmp) / "world.db")
            with closing(world._connect()) as con:
                con.execute("INSERT INTO world_events VALUES('rollback','OBSERVE',NULL,'{}','fixture')")
                con.rollback()
            self.assertEqual(world.subscription_status()["head"], 0)
            for limit in (0, 101, True):
                with self.assertRaises(ValueError):
                    world.advance_subscription(expected_cursor=0, limit=limit)


    def test_deleted_feed_tail_cannot_be_acknowledged(self):
        with tempfile.TemporaryDirectory() as tmp:
            world = WorldModelStore(Path(tmp) / "world.db")
            world.observe(kind="service", name="fixture", state={})
            with closing(world._connect()) as con, con:
                con.execute("DELETE FROM world_subscription_feed")
            self.assertEqual(world.subscription_status()["head"], 1)
            with self.assertRaises(subscription.SubscriptionIntegrityError):
                world.advance_subscription(expected_cursor=0)
            self.assertEqual(world.subscription_status()["cursor"], 0)
            self.assertEqual(world.reconciliation_preview()["issues"][0]["kind"], "feed_sequence_gap")
