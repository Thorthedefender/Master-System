"""Disposable synthetic candidate review/retry checks."""
import tempfile
from concurrent.futures import ThreadPoolExecutor
import unittest
from pathlib import Path
from unittest.mock import patch

from services.calendar.msc_calendar_store import CalendarStore


class CandidateReviewAtomicTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "calendar.sqlite3"
        self.store = CalendarStore(self.db)
        self.calendar = self.store.create_calendar(person_id="person-fixture", name="Fixture", timezone="UTC")
        self.candidate = self.store.register_candidate(
            person_id="person-fixture", event_kind="appointment", title="Synthetic appointment",
            start_at="2027-01-01T12:00:00+00:00", timezone="UTC",
            source_kind="fixture", source_ref="fixture-date-1",
        )

    def review(self):
        return self.store.review_candidate(self.candidate["candidate_id"], "approved",
            reviewer="fixture-owner", person_id="person-fixture",
            calendar_id=self.calendar["calendar_id"], note="Review fixture")

    def test_interrupted_review_keeps_candidate_pending_and_no_event(self):
        original = self.store._audit
        def interrupt(conn, event_type, *args, **kwargs):
            if event_type == "CANDIDATE_REVIEWED":
                raise RuntimeError("synthetic interrupted review")
            return original(conn, event_type, *args, **kwargs)
        with patch.object(self.store, "_audit", side_effect=interrupt):
            with self.assertRaisesRegex(RuntimeError, "synthetic interrupted review"):
                self.review()
        self.store = CalendarStore(self.db)
        state = self.store.state(person_id="person-fixture")
        self.assertEqual(state["summary"]["events"], 0)
        self.assertEqual(state["summary"]["pending_candidates"], 1)
        result = self.review()
        self.assertEqual(result["status"], "approved")
        self.assertEqual(self.store.state(person_id="person-fixture")["summary"]["events"], 1)

    def test_success_persists_event_and_review_after_reopen(self):
        approved = self.review()
        reopened = CalendarStore(self.db)
        self.assertEqual(reopened.state(person_id="person-fixture")["summary"]["events"], 1)
        self.assertEqual(reopened.get_event(approved["resulting_event_id"])["title"], "Synthetic appointment")

    def test_duplicate_concurrent_review_commits_one_result(self):
        def attempt():
            try:
                return self.review()["status"]
            except ValueError:
                return "already_reviewed"
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: attempt(), range(2)))
        self.assertCountEqual(results, ["approved", "already_reviewed"])
        self.assertEqual(self.store.state(person_id="person-fixture")["summary"]["events"], 1)

    def test_preexisting_unreviewed_event_is_held_for_recovery(self):
        original = self.store.add_event(calendar_id=self.calendar["calendar_id"],
            person_id="person-fixture", event_kind="appointment", title="Historical fixture",
            start_at="2027-01-01T12:00:00+00:00", timezone="UTC",
            source_kind="calendar_candidate", source_ref=self.candidate["candidate_id"])
        with self.assertRaisesRegex(ValueError, "review recovery required"):
            self.review()
        with self.assertRaisesRegex(ValueError, "review recovery required"):
            self.store.review_candidate(self.candidate["candidate_id"], "rejected", reviewer="fixture-owner")
        state = self.store.state(person_id="person-fixture")
        self.assertEqual(state["summary"]["events"], 1)
        self.assertEqual(state["summary"]["pending_candidates"], 1)
        self.assertEqual(self.store.get_event(original["event_id"])["title"], "Historical fixture")

    def test_review_preserves_already_assigned_subject(self):
        alternate = self.store.create_calendar(person_id="alternate-fixture", name="Other fixture", timezone="UTC")
        with self.assertRaises(ValueError):
            self.store.review_candidate(self.candidate["candidate_id"], "approved",
                reviewer="fixture-owner", person_id="alternate-fixture", calendar_id=alternate["calendar_id"])
        self.assertEqual(self.store.state(person_id="person-fixture")["summary"]["pending_candidates"], 1)
        self.assertEqual(self.store.state(person_id="alternate-fixture")["summary"]["events"], 0)
        self.assertEqual(self.review()["status"], "approved")

    def test_conflicting_second_decision_preserves_original(self):
        approved = self.review()
        with self.assertRaises(ValueError):
            self.store.review_candidate(self.candidate["candidate_id"], "rejected", reviewer="fixture-owner")
        self.assertEqual(self.store.get_event(approved["resulting_event_id"])["status"], "confirmed")
        self.assertEqual(self.store.state(person_id="person-fixture")["summary"]["events"], 1)


if __name__=="__main__":
    unittest.main()
