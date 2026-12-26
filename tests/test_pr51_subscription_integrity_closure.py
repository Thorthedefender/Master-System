"""PR37-019/020: existing local audit metadata and transactional integrity.
No external subscriber, live state, scheduler, dispatch, agent or effect.
"""
import ast
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from services.fabric.msc_world_model import WorldModelStore
from services.fabric.msc_world_subscription import SubscriptionIntegrityError

ROOT = Path(__file__).resolve().parents[1]


class SubscriptionFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/"world.db"
        self.world = WorldModelStore(self.path)
        self.assertIsNone(self.world.fabric)
        self.assertIsNone(self.world.memory)
        # Insert synthetic audit events only, bypassing no production feature.
        with closing(self.world._connect()) as con,con:
            con.executemany("INSERT INTO world_events VALUES (?, 'OBSERVE', NULL, '{}', 'fixture')",
                            [(f"fixture-{i}",) for i in range(1,4)])

    def inventory(self):
        with closing(self.world._connect()) as con:
            return tuple(tuple(tuple(r) for r in con.execute(f"SELECT * FROM {table} ORDER BY 1"))
                         for table in ("world_events","world_subscription_feed",
                                       "world_subscription_checkpoint","world_subscription_receipt",
                                       "world_snapshot_revision"))

    def test_019_checkpoint_fault_rolls_back_all_receipts_and_reopens_unchanged(self):
        with closing(self.world._connect()) as con,con:
            con.execute("CREATE TRIGGER fixture_fail BEFORE UPDATE ON world_subscription_checkpoint "
                        "BEGIN SELECT RAISE(ABORT,'fixture'); END")
        before = self.inventory()
        with self.assertRaises(sqlite3.Error):
            self.world.advance_subscription(expected_cursor=0,limit=3)
        self.assertEqual(self.inventory(),before)
        restored = WorldModelStore(self.path)
        self.assertEqual(restored.subscription_status()["cursor"],0)
        self.assertEqual(self.inventory(),before)

    def test_019_mismatched_later_event_rolls_back_earlier_receipts(self):
        with closing(self.world._connect()) as con,con:
            con.execute("UPDATE world_events SET event_type='fixture-mismatch' WHERE event_id='fixture-2'")
        before = self.inventory()
        with self.assertRaises(SubscriptionIntegrityError):
            self.world.advance_subscription(expected_cursor=0,limit=3)
        self.assertEqual(self.inventory(),before)

    def test_019_existing_uncommitted_receipt_ahead_is_held_without_write(self):
        with closing(self.world._connect()) as con,con:
            con.execute("INSERT INTO world_subscription_receipt VALUES(2,'fixture-2','consumed')")
        before = self.inventory()
        with self.assertRaises(SubscriptionIntegrityError):
            self.world.advance_subscription(expected_cursor=0,limit=3)
        self.assertEqual(self.inventory(),before)
        self.assertFalse(self.world.subscription_status()["external_delivery"])
        self.assertFalse(self.world.subscription_status()["grants_authority"])

    def test_020_missing_receipt_preview_does_not_change_authoritative_events(self):
        self.world.advance_subscription(expected_cursor=0)
        with closing(self.world._connect()) as con,con:
            con.execute("DELETE FROM world_subscription_receipt WHERE sequence=2")
        before = self.inventory()
        for _ in range(2):
            report = self.world.reconciliation_preview()
            self.assertIn({"kind":"missing_receipt","sequence":2,"event_id":"fixture-2","repairable":True},report["issues"])
            self.assertTrue(report["preview_only"])
            self.assertFalse(report["global_snapshot"])
            self.assertFalse(report["grants_authority"])
            self.assertEqual(self.inventory(),before)

    def test_020_invalid_mixed_receipt_batch_is_atomic_and_preserves_original_events(self):
        self.world.advance_subscription(expected_cursor=0)
        with closing(self.world._connect()) as con,con:
            con.execute("DELETE FROM world_subscription_receipt WHERE sequence IN (1,2)")
        before = self.inventory()
        with self.assertRaises(SubscriptionIntegrityError):
            self.world.repair_subscription_receipts(expected_cursor=3,candidates=[
                {"sequence":1,"event_id":"fixture-1"},{"sequence":2,"event_id":"different"}])
        self.assertEqual(self.inventory(),before)

    def test_020_continuation_window_rejects_missing_bound_and_invalid_page(self):
        before = self.inventory()
        for parameters in ({"after":1},{"limit":101},{"upper":4},{"after":3,"upper":2},{"lane":"other"}):
            with self.subTest(parameters=parameters),self.assertRaises(ValueError):
                self.world.reconciliation_preview(**parameters)
            self.assertEqual(self.inventory(),before)

    def test_019_native_transaction_wrapper_and_source_dispatch_only(self):
        source = ast.parse((ROOT/"services/fabric/msc_world_model.py").read_text())
        fn=next(n for n in ast.walk(source) if isinstance(n,ast.FunctionDef) and n.name=="advance_subscription")
        self.assertIn("BEGIN IMMEDIATE",ast.unparse(fn))
        native = ast.parse((ROOT/"server_integrated.py").read_text())
        for name in ("subscription_status","advance_subscription"):
            self.assertTrue(any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)
                                and n.func.attr==name for n in ast.walk(native)))

    def test_020_native_transaction_wrapper_and_no_http_repair_source_only(self):
        source = ast.parse((ROOT/"services/fabric/msc_world_model.py").read_text())
        fn=next(n for n in ast.walk(source) if isinstance(n,ast.FunctionDef) and n.name=="repair_subscription_receipts")
        self.assertIn("BEGIN IMMEDIATE",ast.unparse(fn))
        integrated = ast.parse((ROOT/"server_integrated.py").read_text())
        self.assertTrue(any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)
                            and n.func.attr=="reconciliation_preview" for n in ast.walk(integrated)))
        for name in ("server.py","server_integrated.py","server_attention_integrated.py","server_runtime.py"):
            native = ast.parse((ROOT/name).read_text())
            self.assertFalse(any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)
                                and n.func.attr=="repair_subscription_receipts" for n in ast.walk(native)))


if __name__=="__main__":
    unittest.main()
