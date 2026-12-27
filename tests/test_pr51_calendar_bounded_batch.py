"""PR37-458: ordinary CalendarStore batch in disposable local fixtures only."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from time import monotonic

from services.calendar.msc_calendar_store import CalendarStore, BATCH_MAX_RECORDS, BATCH_BUSY_TIMEOUT_MS


class CalendarBatchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = CalendarStore(Path(temp.name)/"fixture.sqlite3")
        self.calendar = self.store.create_calendar(person_id="fixture",name="Training",timezone="UTC")["calendar_id"]
        self.rows = [{"source_ref":f"fixture-{i}","title":f"Fixture {i}",
                      "start_at":"2030-01-01T12:00:00Z","timezone":"UTC"} for i in range(3)]

    def batch(self, rows=None, **extra):
        return self.store.add_event_batch(calendar_id=self.calendar, person_id="fixture",
            source_kind="fixture", actor="fixture-owner", records=self.rows if rows is None else rows, **extra)

    def counts(self):
        with closing(self.store.connect()) as c:
            return (c.execute("SELECT COUNT(*) FROM events").fetchone()[0],
                    c.execute("SELECT COUNT(*) FROM calendar_events_audit WHERE event_type='EVENT_RECORDED'").fetchone()[0])

    def test_complete_batch_preserves_exact_committed_receipts_and_replays(self):
        result=self.batch()
        self.assertEqual(result["status"],"complete")
        self.assertEqual(result["next_index"],3)
        self.assertEqual(result["transaction_max_records"],1)
        self.assertEqual(result["busy_limit_ms"],BATCH_BUSY_TIMEOUT_MS)
        self.assertEqual(self.counts(),(3,3))
        self.assertEqual(self.store.audit_integrity()["status"],"consistent_receipts")
        self.assertFalse(result["grants_authority"])
        again=self.batch(expected_batch_sha256=result["batch_sha256"])
        self.assertEqual(again["status"],"complete")
        self.assertEqual(self.counts(),(3,3))
        self.assertEqual([x["audit_receipt_sha256"] for x in result["receipts"]],
                         [x["audit_receipt_sha256"] for x in again["receipts"]])
        self.assertTrue(all(x["replayed"] for x in again["receipts"]))

    def test_mid_record_failure_rolls_back_event_and_receipt_resume_exact_batch(self):
        original=self.store._audit
        calls=0
        def fail_after_audit(*args, **kwargs):
            nonlocal calls
            original(*args,**kwargs)
            calls+=1
            if calls==2:
                raise sqlite3.OperationalError("synthetic interruption")
        with patch.object(self.store,"_audit",side_effect=fail_after_audit):
            held=self.batch()
        self.assertEqual(held["status"],"held")
        self.assertEqual(held["next_index"],1)
        self.assertEqual(len(held["receipts"]),1)
        self.assertEqual(self.counts(),(1,1))
        self.assertEqual(self.store.audit_integrity()["status"],"consistent_receipts")
        resumed=self.batch(expected_batch_sha256=held["batch_sha256"])
        self.assertEqual(resumed["status"],"complete")
        self.assertEqual(self.counts(),(3,3))
        self.assertEqual(resumed["receipts"][0]["event_id"],held["receipts"][0]["event_id"])
        self.assertTrue(resumed["receipts"][0]["replayed"])
        self.assertFalse(resumed["receipts"][1]["replayed"])

    def test_invalid_count_duplicate_and_malformed_input_held_before_any_write(self):
        for rows in ([],self.rows*(BATCH_MAX_RECORDS+1),[self.rows[0],self.rows[0]],
                     [self.rows[0],{**self.rows[1],"description":"not plain"}]):
            with self.assertRaises(ValueError):
                self.batch(rows)
        self.assertEqual(self.counts(),(0,0))

    def test_exact_maximum_is_independent_units_and_one_over_is_denied(self):
        rows=[{**self.rows[0],"source_ref":f"max-{i}"} for i in range(BATCH_MAX_RECORDS)]
        result=self.batch(rows)
        self.assertEqual(result["status"],"complete")
        self.assertEqual(len(result["receipts"]),BATCH_MAX_RECORDS)
        self.assertEqual(self.counts(),(BATCH_MAX_RECORDS,BATCH_MAX_RECORDS))
        with self.assertRaises(ValueError):
            self.batch(rows+[{**self.rows[0],"source_ref":"overflow"}])
        self.assertEqual(self.counts(),(BATCH_MAX_RECORDS,BATCH_MAX_RECORDS))

    def test_changed_checkpoint_held_before_any_new_write(self):
        done=self.batch(self.rows[:1])
        with self.assertRaisesRegex(ValueError,"checkpoint_mismatch"):
            self.batch(self.rows,expected_batch_sha256=done["batch_sha256"])
        self.assertEqual(self.counts(),(1,1))

    def test_plain_receipt_payload_and_actor_conflicts_held(self):
        done=self.batch(self.rows[:1])
        held=self.batch([{**self.rows[0],"title":"Different fixture"}])
        self.assertEqual(held["status"],"held")
        self.assertEqual(held["receipts"],[])
        self.assertEqual(self.counts(),(1,1))
        # Source-shaped event without matching audit actor must not be receipted.
        other=self.store.add_event_batch(calendar_id=self.calendar,person_id="fixture",
            actor="other-fixture",source_kind="fixture",records=self.rows[:1])
        self.assertEqual(other["status"],"held")
        self.assertEqual(other["receipts"],[])
        self.assertEqual(self.counts(),(1,1))

    def test_competing_fixture_writer_is_bounded_no_phantom_receipt(self):
        with closing(self.store.connect()) as blocker:
            blocker.execute("BEGIN IMMEDIATE")
            start=monotonic()
            held=self.batch()
            elapsed=monotonic()-start
            blocker.rollback()
        self.assertLess(elapsed,2.0) # generous fixture scheduling allowance
        self.assertEqual(held["status"],"held")
        self.assertEqual(held["receipts"],[])
        self.assertEqual(self.counts(),(0,0))
        self.assertEqual(self.store.connection_diagnostics()["active"],0)

    def test_batch_budget_expiration_before_record_does_not_start_write(self):
        with patch("services.calendar.msc_calendar_store.BATCH_MAX_SECONDS",0):
            held=self.batch()
        self.assertEqual(held["reason"],"batch_budget_elapsed")
        self.assertEqual(held["receipts"],[])
        self.assertEqual(self.counts(),(0,0))

    def test_unit_deadline_expiration_after_audit_rolls_back(self):
        original=self.store._audit
        expired=False
        def clock():
            return 10**15 if expired else monotonic()
        def expire(*args,**kwargs):
            nonlocal expired
            original(*args,**kwargs)
            expired=True
        # No artificial exception: the actual native cooperative deadline
        # checks must themselves reject/roll back after the audit write.
        with patch.object(self.store,"_audit",side_effect=expire), patch(
                "services.calendar.msc_calendar_store.monotonic",side_effect=clock):
            held=self.batch()
        self.assertEqual(held["receipts"],[])
        self.assertEqual(self.counts(),(0,0))

    def test_missing_record_receipt_cannot_resume_as_success(self):
        done=self.batch(self.rows[:1])
        with closing(self.store.connect()) as c,c:
            c.execute("DELETE FROM calendar_audit_receipts WHERE receipt_sha256=?",
                      (done["receipts"][0]["audit_receipt_sha256"],))
        held=self.batch(self.rows[:1],expected_batch_sha256=done["batch_sha256"])
        self.assertEqual(held["status"],"held")
        self.assertEqual(held["receipts"],[])
        self.assertEqual(self.counts(),(1,1))
