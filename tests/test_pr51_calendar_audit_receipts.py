"""PR37-439: actual synthetic CalendarStore append-only audit receipts."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from services.calendar.msc_calendar_store import CalendarStore

class CalendarAuditReceiptTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path=Path(folder.name)/"fixture.sqlite3"
        self.store=CalendarStore(self.path)
        self.cal=self.store.create_calendar(person_id="fixture",name="Training",timezone="UTC")

    def event(self,ref="one",supersedes=None):
        return self.store.add_event(calendar_id=self.cal["calendar_id"],person_id="fixture",
            event_kind="event",title="Synthetic item",start_at="2030-01-01",timezone="UTC",
            source_kind="fixture",source_ref=ref,supersedes_id=supersedes)

    def test_actual_append_and_correction_preserve_prior_receipts(self):
        item=self.event()
        before=self.store.audit_integrity()
        self.assertEqual(before["status"],"consistent_receipts")
        pin=before["head_sha256"]
        with closing(self.store.connect()) as c:
            previous=[tuple(r) for r in c.execute("SELECT * FROM calendar_audit_receipts ORDER BY seq")]
        self.event("two",item["event_id"])
        after=self.store.audit_integrity()
        self.assertEqual(after["status"],"consistent_receipts")
        self.assertEqual(after["checked_receipts"],before["checked_receipts"]+2)
        self.assertFalse(after["historical_authenticity_verified"])
        self.assertEqual(self.store.audit_integrity(pin)["reason"],"independent_head_mismatch")
        self.assertTrue(self.store.audit_integrity(after["head_sha256"])["independent_head_matched"])
        with closing(self.store.connect()) as c:
            rows=[tuple(r) for r in c.execute("SELECT * FROM calendar_audit_receipts ORDER BY seq")]
        self.assertEqual(rows[:len(previous)],previous)

    def test_altered_receipt_source_holds_and_state_reports_same(self):
        self.event()
        with closing(self.store.connect()) as c,c:
            c.execute("UPDATE calendar_events_audit SET payload_json='{}' WHERE seq=1")
        result=self.store.audit_integrity()
        self.assertEqual(result["status"],"held")
        self.assertEqual(result["reason"],"audit_receipt_mismatch")
        self.assertEqual(self.store.state(person_id="fixture")["audit_integrity"]["status"],"held")

    def test_missing_tail_receipt_and_insert_held_without_new_event(self):
        self.event()
        with closing(self.store.connect()) as c,c:
            c.execute("DELETE FROM calendar_audit_receipts WHERE seq=(SELECT MAX(seq) FROM calendar_audit_receipts)")
        result=self.store.audit_integrity()
        self.assertEqual(result["status"],"held")
        self.assertEqual(result["reason"],"missing_audit_receipt")
        before=self.store.state(person_id="fixture")["summary"]["events"]
        with self.assertRaisesRegex(ValueError,"calendar_audit_receipt_discontinuity"):
            self.event("new")
        self.assertEqual(self.store.state(person_id="fixture")["summary"]["events"],before)

    def test_historical_unbound_rows_never_retroactively_certified(self):
        with closing(self.store.connect()) as c,c:
            # Model disposable historical schema with no receipt data.
            c.execute("DROP TABLE calendar_audit_receipts")
            c.execute("DROP TABLE calendar_audit_chain_checkpoint")
        self.store=CalendarStore(self.path)
        old=self.store.audit_integrity()
        self.assertEqual(old["status"],"no_bound_receipts")
        self.assertEqual(old["historical_unbound_rows"],1)
        self.event()
        current=self.store.audit_integrity()
        self.assertEqual(current["status"],"consistent_receipts")
        self.assertEqual(current["historical_unbound_rows"],1)
        self.assertEqual(current["checked_receipts"],1)
        self.assertFalse(current["historical_authenticity_verified"])

    def test_all_receipts_deleted_but_checkpoint_holds(self):
        with closing(self.store.connect()) as c,c:
            c.execute("DELETE FROM calendar_audit_receipts")
        self.assertEqual(self.store.audit_integrity()["reason"],"audit_checkpoint_mismatch")
        with self.assertRaisesRegex(ValueError,"calendar_audit_receipt_discontinuity"):
            self.event()

    def test_budget_and_invalid_pin_are_held(self):
        self.event()
        self.assertEqual(self.store.audit_integrity("invalid")["reason"],"invalid_expected_head")
        with patch("services.calendar.msc_calendar_store.AUDIT_REVIEW_LIMIT",1):
            self.assertEqual(self.store.audit_integrity()["reason"],"audit_review_budget_exceeded")
