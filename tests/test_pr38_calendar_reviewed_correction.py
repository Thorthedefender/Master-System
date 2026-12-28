import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import test_pr38_calendar_cancellation as base

class ReviewedCorrectionTests(base.CancellationTests):
    def change(self):
        return {"start_at":"2027-01-02T14:00Z","end_at":"2027-01-02T15:00Z","title":"Reviewed correction"}
    def preview_edit(self,**changes):
        args=dict(person_id="fixture",event_id=self.event["event_id"],changes=self.change())
        return self.store.preview_event_correction(**dict(args,**changes))
    def apply_edit(self,pin,**changes):
        args=dict(person_id="fixture",event_id=self.event["event_id"],changes=self.change(),
                  expected_review_sha256=pin,confirm=True,actor="fixture-owner")
        return self.store.correct_reviewed_event(**dict(args,**changes))
    def test_preview_is_read_only_and_correction_preserves_original(self):
        self.store.add_reminder(self.event["event_id"],minutes_before=30)
        before=self.store.db_path.read_bytes()
        review=self.preview_edit()
        self.assertFalse(review["event_changed"])
        self.assertEqual(review["active_reminders"],1)
        self.assertEqual(self.store.db_path.read_bytes(),before)
        result=self.apply_edit(review["review_sha256"])
        self.assertEqual(result["event"]["supersedes_id"],self.event["event_id"])
        self.assertEqual(result["event"]["start_at"],"2027-01-02T14:00Z")
        self.assertEqual(result["event"]["reminders"],[])
        old=self.store.get_event(self.event["event_id"])
        self.assertEqual(old["status"],"superseded")
        self.assertEqual(old["start_at"],"2027-01-02T12:00Z")
        self.assertEqual(len(old["reminders"]),1)
        self.assertFalse(result["external_action"])
    def test_stale_wrong_scope_and_changed_proposal_held(self):
        review=self.preview_edit()
        with self.assertRaises(KeyError):self.preview_edit(person_id="foreign-fixture")
        with self.assertRaises(ValueError):self.apply_edit(review["review_sha256"],confirm=False)
        with self.assertRaises(ValueError):self.apply_edit(review["review_sha256"],changes={"title":"Other"})
        self.store.add_reminder(self.event["event_id"],minutes_before=20)
        with self.assertRaises(ValueError):self.apply_edit(review["review_sha256"])
        self.assertEqual(self.store.get_event(self.event["event_id"])["status"],"confirmed")
    def test_invalid_or_unchanged_fields_held(self):
        for changes in ({},{"title":"Fixture"},{"person_id":"foreign"},{"all_day":True},
                        {"start_at":"2027-02-30T14:00Z"},{"title":123},{"end_at":"2027-01-02T11:00Z"}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                self.preview_edit(changes=changes)
    def test_interruption_rolls_back_whole_correction(self):
        pin=self.preview_edit()["review_sha256"];original=self.store._audit
        def fail(c,event,*a,**kw):
            if event=="EVENT_RECORDED":raise RuntimeError("fixture interruption")
            return original(c,event,*a,**kw)
        with patch.object(self.store,"_audit",side_effect=fail):
            with self.assertRaises(RuntimeError):self.apply_edit(pin)
        self.assertEqual(self.store.get_event(self.event["event_id"])["status"],"confirmed")
        self.assertEqual(self.store.state(person_id="fixture")["summary"]["events"],1)
        self.assertEqual(self.apply_edit(pin)["status"],"corrected")
    def test_two_competing_reviews_never_create_two_successors(self):
        one=self.preview_edit()["review_sha256"]
        second={"title":"Alternative correction"}
        two=self.preview_edit(changes=second)["review_sha256"]
        def attempt(args):
            try:self.apply_edit(args[0],changes=args[1]);return "committed"
            except ValueError:return "held"
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(attempt,[(one,self.change()),(two,second)]))
        self.assertCountEqual(outcomes,["committed","held"])
        self.assertEqual(self.store.state(person_id="fixture")["summary"]["events"],1)
        with self.store.connect() as c:self.assertEqual(c.execute("SELECT COUNT(*) FROM events").fetchone()[0],2)
    def test_recurrence_is_not_silently_rebased(self):
        recurring=self.store.add_event(calendar_id=self.cal["calendar_id"],person_id="fixture",event_kind="appointment",
            title="Recurring fixture",start_at="2027-01-02T12:00Z",timezone="UTC",source_kind="fixture",
            source_ref="recurring",recurrence_rule="FREQ=DAILY;COUNT=3")
        with self.assertRaises(ValueError):self.preview_edit(event_id=recurring["event_id"])
    def test_dependency_and_participant_evidence_retained_without_reassignment(self):
        later=self.store.add_event(calendar_id=self.cal["calendar_id"],person_id="fixture",event_kind="task",
            title="Later fixture",start_at="2027-01-03T12:00Z",timezone="UTC",source_kind="fixture",source_ref="later")
        self.store.add_dependency(later["event_id"],self.event["event_id"])
        with self.store._managed_connect() as c:
            self.store._replace_participants(c,self.event["event_id"],[{"person_id":"fixture","role":"subject"}],"fixture-time")
        review=self.preview_edit();self.assertEqual(review["incoming_dependencies"],1)
        result=self.apply_edit(review["review_sha256"])["event"]
        self.assertEqual(result["participants"][0]["person_id"],"fixture")
        self.assertEqual(result["dependencies"],[])
        self.assertEqual(self.store.get_event(later["event_id"])["dependencies"][0]["depends_on_event_id"],self.event["event_id"])
        self.assertEqual(self.store.preview_dependency(later["event_id"],self.event["event_id"])["status"],"held")
