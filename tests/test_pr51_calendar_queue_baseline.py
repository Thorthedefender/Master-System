"""PR37-455 native Calendar candidate queue counts, age and review evidence."""
from contextlib import closing
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from services.calendar.msc_calendar_store import CalendarStore

NOW="2030-01-03T12:00:00+00:00"

class CalendarQueueBaselineTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store=CalendarStore(Path(temp.name)/"fixture.db")

    def candidate(self, ref, at, person="fixture-person"):
        with patch("services.calendar.msc_calendar_store.now",return_value=at):
            return self.store.register_candidate(event_kind="event",title="private synthetic title",
                start_at="2030-01-04T12:00:00+00:00",timezone="UTC",
                source_kind="fixture",source_ref=ref,person_id=person)

    def state(self, person="fixture-person"):
        with patch("services.calendar.msc_calendar_store.now",return_value=NOW):
            return self.store.state(person_id=person)["candidate_queue_baseline"]

    def test_actual_scope_counts_age_and_review_throughput(self):
        self.candidate("old","2030-01-02T10:00:00+00:00")
        self.candidate("recent","2030-01-03T11:30:00+00:00")
        terminal=self.candidate("decided","2030-01-03T09:00:00+00:00")
        self.candidate("outside","2030-01-03T11:45:00+00:00","other-person")
        with patch("services.calendar.msc_calendar_store.now",return_value="2030-01-03T11:50:00+00:00"):
            self.store.review_candidate(terminal["candidate_id"],"rejected",reviewer="fixture-reviewer")
        result=self.state()
        self.assertEqual(result["status"],"observed")
        self.assertEqual(result["state_counts"],{"pending":2,"approved":0,"rejected":1,"outdated":0})
        self.assertEqual(result["arrivals"],1)
        self.assertEqual(result["review_completions"],1)
        self.assertEqual(result["throughput_per_hour"],1)
        self.assertEqual(result["oldest_pending_seconds"],93600)
        self.assertEqual(result["pending_age_buckets"],{"under_one_hour":1,"one_to_24_hours":0,"at_least_24_hours":1})
        self.assertEqual(self.state(None)["arrivals"],2)
        self.assertFalse(result["external_delivery_measured"])
        self.assertEqual(result["ingest_candidate_queue_status"],"not_measured")
        self.assertNotIn("private synthetic title",str(result))
        self.assertNotIn("fixture-person",str(result))

    def test_empty_distinct_from_missing_or_inconsistent_receipt(self):
        empty=self.state()
        self.assertEqual(empty["status"],"observed")
        self.assertEqual(empty["pending_review"],0)
        self.assertIsNone(empty["oldest_pending_seconds"])
        terminal=self.candidate("decided","2030-01-03T09:00:00+00:00")
        with patch("services.calendar.msc_calendar_store.now",return_value="2030-01-03T11:50:00+00:00"):
            self.store.review_candidate(terminal["candidate_id"],"rejected",reviewer="fixture-reviewer")
        with closing(self.store.connect()) as c,c:
            c.execute("DELETE FROM calendar_candidate_reviews")
        held=self.state()
        self.assertEqual(held["status"],"held")
        self.assertIsNone(held["review_completions"])
        self.assertIsNone(held["pending_review"])

    def test_future_or_naive_queue_timestamp_held(self):
        row=self.candidate("future","2030-01-04T00:00:00+00:00")
        self.assertEqual(self.state()["status"],"held")
        with closing(self.store.connect()) as c,c:
            c.execute("UPDATE calendar_candidates SET created_at=?,updated_at=? WHERE candidate_id=?",
                ("2030-01-03T09:00:00","2030-01-03T09:00:00",row["candidate_id"]))
        self.assertEqual(self.state()["status"],"held")
        self.assertIsNone(self.state()["arrivals"])

    def test_bounded_queue_scope_held_without_partial_counts(self):
        for i in range(3):
            self.candidate(f"bounded-{i}","2030-01-03T10:00:00+00:00")
        with patch("services.calendar.msc_calendar_queue_baseline.MAX_ROWS",2):
            result=self.state()
        self.assertEqual(result["reason"],"candidate_scope_over_budget")
        self.assertIsNone(result["state_counts"])

    def test_snapshot_read_preserves_persisted_queue(self):
        self.candidate("readonly","2030-01-03T10:00:00+00:00")
        def rows():
            with closing(self.store.connect()) as c:
                return [tuple(r) for r in c.execute("SELECT * FROM calendar_candidates")]
        before=rows()
        self.assertEqual(self.state(),self.state())
        self.assertEqual(rows(),before)
