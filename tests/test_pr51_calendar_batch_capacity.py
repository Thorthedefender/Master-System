"""Native manual Calendar batch capacity admission, disposable synthetic stores."""
from collections import namedtuple
from unittest.mock import patch

import unittest
import test_pr51_calendar_bounded_batch as fixture


Usage = namedtuple("Usage", "total used free")

class CalendarBatchCapacityTests(unittest.TestCase):
    setUp = fixture.CalendarBatchTests.setUp
    batch = fixture.CalendarBatchTests.batch
    counts = fixture.CalendarBatchTests.counts
    def test_low_space_holds_new_event_receipt_and_preserves_original(self):
        first = self.batch(self.rows[:1])
        before = self.store.db_path.read_bytes()
        with patch("shutil.disk_usage", return_value=Usage(100,100,0)):
            result = self.batch()
        self.assertEqual(result["status"], "held")
        self.assertEqual(result["reason"], "disk_reserve_insufficient")
        self.assertEqual(result["next_index"], 1)
        self.assertEqual(result["receipts"][0]["audit_receipt_sha256"], first["receipts"][0]["audit_receipt_sha256"])
        self.assertTrue(result["receipts"][0]["replayed"])
        self.assertEqual(self.store.db_path.read_bytes(), before)
        self.assertEqual(self.counts(), (1,1))
        self.assertFalse(result["capacity_hold"]["space_reserved"])

    def test_observation_failure_held_not_zero(self):
        with patch("shutil.disk_usage", side_effect=OSError("private fixture marker")):
            result = self.batch()
        self.assertEqual(result["reason"], "disk_capacity_observation_unavailable")
        self.assertIsNone(result["capacity_hold"]["observed_available_bytes"])
        self.assertEqual(self.counts(), (0,0))
        self.assertNotIn("private fixture marker", str(result))

    def test_falling_capacity_mid_batch_keeps_committed_prefix(self):
        with patch("shutil.disk_usage", side_effect=[Usage(10**10,0,10**10), Usage(100,100,0)]):
            held = self.batch()
        self.assertEqual(held["next_index"], 1)
        self.assertEqual(held["reason"], "disk_reserve_insufficient")
        self.assertEqual(self.counts(), (1,1))
        resumed = self.batch(expected_batch_sha256=held["batch_sha256"])
        self.assertEqual(resumed["status"], "complete")
        self.assertEqual(resumed["receipts"][0]["audit_receipt_sha256"], held["receipts"][0]["audit_receipt_sha256"])
        self.assertEqual(self.counts(), (3,3))

    def test_all_existing_replays_do_not_require_new_capacity(self):
        done = self.batch()
        with patch("shutil.disk_usage", side_effect=AssertionError("not a new write")):
            again = self.batch(expected_batch_sha256=done["batch_sha256"])
        self.assertEqual(again["status"], "complete")
        self.assertTrue(all(row["replayed"] for row in again["receipts"]))
        self.assertIsNone(again["capacity_hold"])

    def test_capacity_preview_is_read_only_and_never_selects_deletion(self):
        before = self.store.db_path.read_bytes()
        report = self.store.batch_capacity_preview()
        self.assertEqual(report["status"], "admitted")
        self.assertGreaterEqual(report["required_available_bytes"], report["required_reserve_bytes"])
        self.assertIsNone(report["retention_eligible_bytes"])
        self.assertFalse(report["deletion_authorized"])
        self.assertFalse(report["physical_capacity_guaranteed"])
        self.assertEqual(self.store.db_path.read_bytes(), before)

    def test_invalid_observation_does_not_admit(self):
        with patch("shutil.disk_usage", return_value=Usage(100,100,True)):
            result = self.batch()
        self.assertEqual(result["reason"], "disk_capacity_observation_unavailable")
        self.assertEqual(self.counts(), (0,0))
