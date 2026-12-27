"""Actual native typed lifecycle journal projection on private disposable DBs."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from services.system.msc_master_lifecycle import LifecycleCoordinator,JOURNAL_LIMIT,TIMELINE_LIMIT
from services.system.msc_master_startup_migrations import apply_startup_migrations,BASE


class LifecycleTimelineEvidenceTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.path=self.root/"master.db"
        apply_startup_migrations(self.path,(BASE,),allow_create=True)

    def test_failed_stop_is_visible_and_reopen_retains_prior_receipt(self):
        life=LifecycleCoordinator(self.root,"server")
        life.start(True)
        life.begin_drain()
        life.finish(worker_stopped=False,timeout=0)
        self.assertEqual(life.snapshot()["timeline"]["receipts"][0]["reason"],"worker_stop_timeout")
        other=LifecycleCoordinator(self.root,"server")
        snapshot=other.snapshot()
        self.assertEqual(snapshot["stage"],"booting")
        timeline=snapshot["timeline"]
        self.assertEqual(timeline["status"],"available")
        self.assertEqual(timeline["receipts"][0]["reason"],"recovered_unclean_generation")
        self.assertEqual(timeline["receipts"][1]["stage"],"interrupted")
        self.assertEqual(timeline["receipts"][1]["reason"],"worker_stop_timeout")
        self.assertFalse(timeline["live_status_verified"])

    def test_actual_retention_and_read_page_are_bounded(self):
        for _ in range(JOURNAL_LIMIT//4+3):
            life=LifecycleCoordinator(self.root,"server")
            life.start(True)
            life.begin_drain()
            life.finish(worker_stopped=True,timeout=0)
        with closing(sqlite3.connect(self.path)) as c:
            count=c.execute("SELECT COUNT(*) FROM master_lifecycle_journal").fetchone()[0]
        self.assertEqual(count,JOURNAL_LIMIT)
        timeline=life.snapshot()["timeline"]
        self.assertEqual(timeline["sampled_rows"],TIMELINE_LIMIT)
        self.assertEqual(len(timeline["receipts"]),TIMELINE_LIMIT)
        self.assertTrue(timeline["more_retained"])
        self.assertEqual(timeline["invalid_sampled_rows"],0)
        self.assertFalse(timeline["complete_history"])

    def test_corrupted_receipt_does_not_hide_valid_stop_or_leak_raw_reason(self):
        life=LifecycleCoordinator(self.root,"server")
        life.start(False)
        life.begin_drain(fault="shutdown_failed")
        life.finish(worker_stopped=True,timeout=0)
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute("UPDATE master_lifecycle_journal SET reason=? WHERE stage='degraded'",("private fixture marker",))
        before=self.path.read_bytes()
        timeline=life.snapshot()["timeline"]
        self.assertEqual(timeline["status"],"partial")
        self.assertEqual(timeline["invalid_sampled_rows"],1)
        self.assertEqual(timeline["sampled_rows"],4)
        self.assertEqual(timeline["receipts"][0]["reason"],"shutdown_failed")
        self.assertNotIn("private fixture marker",str(timeline))
        self.assertEqual(self.path.read_bytes(),before)

    def test_backward_wall_clock_keeps_receipt_order_and_missing_store_unknown(self):
        life=LifecycleCoordinator(self.root,"server")
        life.start(True)
        life.begin_drain()
        life.finish(worker_stopped=True,timeout=0)
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute("UPDATE master_lifecycle_journal SET recorded_ms=1000-receipt_id")
        timeline=life.snapshot()["timeline"]
        self.assertEqual(timeline["ordering"],"receipt_id_desc_not_wall_clock")
        self.assertEqual([row["stage"] for row in timeline["receipts"]],["stopped","draining","running","booting"])
        self.path.rename(self.root/"retained.db")
        timeline=life.snapshot()["timeline"]
        self.assertEqual(timeline["status"],"unavailable")
        self.assertIsNone(timeline["sampled_rows"])
        self.assertIsNone(timeline["invalid_sampled_rows"])
        self.assertFalse(self.path.exists())
