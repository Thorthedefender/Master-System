import unittest
import test_pr38_calendar_cancellation as base

class CancellationFollowupTests(base.CancellationTests):
    def test_corrupt_metadata_does_not_reuse_old_review(self):
        prior=self.preview()
        with self.store._managed_connect() as c:
            c.execute("UPDATE events SET metadata_json='invalid' WHERE event_id=?",(self.event["event_id"],))
        with self.assertRaises(ValueError):
            self.cancel(prior["review_sha256"])
        self.assertEqual(self.store.get_event(self.event["event_id"])["status"],"confirmed")
        with self.assertRaises(ValueError):
            self.preview()

    def test_invalid_stored_all_day_marker_held(self):
        with self.store._managed_connect() as c:
            c.execute("UPDATE events SET all_day=2 WHERE event_id=?",(self.event["event_id"],))
        with self.assertRaises(ValueError):
            self.preview()

    def test_parent_calendar_revision_change_holds_existing_review(self):
        prior=self.preview()
        with self.store._managed_connect() as c:
            c.execute("UPDATE calendars SET timezone='America/Chicago',updated_at='2027-01-01T00:00:00Z' WHERE calendar_id=?",(self.cal["calendar_id"],))
        with self.assertRaises(ValueError):
            self.cancel(prior["review_sha256"])
        self.assertEqual(self.store.get_event(self.event["event_id"])["status"],"confirmed")
        fresh=self.preview()
        self.assertNotEqual(fresh["review_sha256"],prior["review_sha256"])
        self.assertEqual(self.cancel(fresh["review_sha256"])["event"]["status"],"cancelled")

    def test_inactive_parent_calendar_is_not_ready_for_review(self):
        with self.store._managed_connect() as c:
            c.execute("UPDATE calendars SET status='inactive' WHERE calendar_id=?",(self.cal["calendar_id"],))
        with self.assertRaises(ValueError):
            self.preview()
        self.assertEqual(self.store.get_event(self.event["event_id"])["status"],"confirmed")
