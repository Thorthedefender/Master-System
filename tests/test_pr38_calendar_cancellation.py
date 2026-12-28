import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.calendar.msc_calendar_store import CalendarStore

class CancellationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store=CalendarStore(Path(self.temp.name)/"fixture.sqlite3")
        self.cal=self.store.create_calendar(person_id="fixture",name="Training",timezone="UTC")
        self.event=self.store.add_event(calendar_id=self.cal["calendar_id"],person_id="fixture",event_kind="appointment",
            title="Fixture",start_at="2027-01-02T12:00Z",end_at="2027-01-02T13:00Z",timezone="UTC",
            source_kind="fixture",source_ref="event-one")

    def preview(self):
        return self.store.preview_cancellation(event_id=self.event["event_id"],person_id="fixture")

    def cancel(self,pin,confirm=True):
        return self.store.cancel_reviewed_event(event_id=self.event["event_id"],person_id="fixture",
            expected_review_sha256=pin,confirm=confirm,actor="fixture-owner")

    def test_preview_and_confirmation_preserve_original_until_review(self):
        review=self.preview()
        self.assertFalse(review["event_changed"])
        with self.assertRaises(ValueError):
            self.cancel(review["review_sha256"],False)
        self.assertEqual(self.store.get_event(self.event["event_id"])["status"],"confirmed")
        result=self.cancel(review["review_sha256"])
        self.assertEqual(result["event"]["status"],"cancelled")
        self.assertEqual(result["event"]["supersedes_id"],self.event["event_id"])
        self.assertEqual(self.store.get_event(self.event["event_id"])["status"],"superseded")
        self.assertEqual(self.store.get_event(self.event["event_id"])["title"],"Fixture")

    def test_changed_review_evidence_holds_and_reminder_is_preserved(self):
        review=self.preview()
        self.store.add_reminder(self.event["event_id"],minutes_before=20,method="notification")
        with self.assertRaises(ValueError):
            self.cancel(review["review_sha256"])
        self.assertEqual(self.store.get_event(self.event["event_id"])["status"],"confirmed")
        new_review=self.preview()
        self.assertEqual(new_review["active_reminders"],1)
        self.cancel(new_review["review_sha256"])
        self.assertEqual(len(self.store.get_event(self.event["event_id"])["reminders"]),1)

    def test_interruption_rolls_back_cancellation_and_original_status(self):
        review=self.preview()
        original=self.store._audit
        def fail(c,event_type,*args,**kwargs):
            if event_type=="EVENT_RECORDED":
                raise RuntimeError("fixture interruption")
            return original(c,event_type,*args,**kwargs)
        with patch.object(self.store,"_audit",side_effect=fail):
            with self.assertRaises(RuntimeError):
                self.cancel(review["review_sha256"])
        self.assertEqual(self.store.get_event(self.event["event_id"])["status"],"confirmed")
        self.assertEqual(self.store.state(person_id="fixture")["summary"]["events"],1)
        self.assertEqual(self.cancel(review["review_sha256"])["event"]["status"],"cancelled")

    def test_stale_or_unavailable_subject_holds(self):
        review=self.preview()
        with self.assertRaises(KeyError):
            self.store.preview_cancellation(event_id=self.event["event_id"],person_id="other-fixture")
        with self.assertRaises(ValueError):
            self.cancel("0"*64)
        self.cancel(review["review_sha256"])
        with self.assertRaises(ValueError):
            self.cancel(review["review_sha256"])

if __name__=="__main__":
    unittest.main()
