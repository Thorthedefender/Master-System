import tempfile
import unittest
from pathlib import Path
from contextlib import closing

from services.fabric.msc_world_model import WorldModelStore
from services.fabric.msc_world_subscription import SubscriptionIntegrityError


class WorldReconciliationTests(unittest.TestCase):
    def test_paged_preview_and_scoped_reconstruction(self):
        with tempfile.TemporaryDirectory() as tmp:
            world = WorldModelStore(Path(tmp) / "world.db")
            for i in range(3):
                world.observe(kind="service", name="fixture", state={"queue": i})
            world.advance_subscription(expected_cursor=0)
            with closing(world._connect()) as con, con:
                con.execute("DELETE FROM world_subscription_receipt WHERE sequence=2")
                con.execute("DELETE FROM world_events WHERE event_id=(SELECT event_id FROM world_subscription_feed WHERE sequence=3)")
            first = world.reconciliation_preview(limit=1)
            self.assertEqual(first["upper"], 3)
            self.assertFalse(first["complete"])
            world.observe(kind="service", name="new", state={"queue": 4})
            second = world.reconciliation_preview(after=first["next_after"], upper=first["upper"], limit=1)
            missing = second["issues"][0]
            self.assertEqual(missing["kind"], "missing_receipt")
            self.assertTrue(missing["repairable"])
            third = world.reconciliation_preview(after=second["next_after"], upper=first["upper"], limit=1)
            self.assertTrue(third["complete"])
            self.assertEqual(third["issues"][0]["kind"], "missing_or_mismatched_native_event")
            candidate = {k: missing[k] for k in ("sequence", "event_id")}
            before = world.state()["snapshot"]["revision"]
            repaired = world.repair_subscription_receipts(expected_cursor=3, candidates=[candidate])
            self.assertEqual(repaired["reconstructed_receipts"], 1)
            self.assertEqual(world.repair_subscription_receipts(expected_cursor=3, candidates=[candidate])["reconstructed_receipts"], 0)
            self.assertEqual(world.state()["snapshot"]["revision"], before)
            self.assertEqual(world.subscription_status()["cursor"], 3)
            world.advance_subscription(expected_cursor=3)
            with self.assertRaises(SubscriptionIntegrityError):
                world.repair_subscription_receipts(expected_cursor=3, candidates=[candidate])

    def test_orphan_and_mismatched_receipt_not_repaired(self):
        with tempfile.TemporaryDirectory() as tmp:
            world = WorldModelStore(Path(tmp) / "world.db")
            world.observe(kind="service", name="fixture", state={})
            world.advance_subscription(expected_cursor=0)
            with closing(world._connect()) as con, con:
                con.execute("UPDATE world_subscription_receipt SET event_id='wrong' WHERE sequence=1")
            report = world.reconciliation_preview(lane="receipts")
            self.assertEqual(report["issues"][0]["kind"], "orphan_or_inconsistent_receipt")
            self.assertFalse(report["issues"][0]["repairable"])
            with self.assertRaises(SubscriptionIntegrityError):
                world.repair_subscription_receipts(expected_cursor=1, candidates=[{"sequence":1,"event_id":"wrong"}])
