"""Synthetic time/interval validation for ordinary calendar entries."""
import tempfile
import unittest
from pathlib import Path

from services.calendar.msc_calendar_store import CalendarStore


class TemporalInputTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = CalendarStore(Path(self.temp.name) / "events.sqlite3")
        self.cal = self.store.create_calendar(person_id="fixture", name="Fixture", timezone="America/Chicago")
        self.seq = 0

    def add(self, start, end=None, tz="America/Chicago", all_day=False):
        self.seq += 1
        return self.store.add_event(calendar_id=self.cal["calendar_id"], person_id="fixture",
            event_kind="event", title="Fixture event", start_at=start, end_at=end,
            timezone=tz, all_day=all_day, source_kind="fixture", source_ref=f"time:{self.seq}")

    def assert_held(self, start, end=None, tz="America/Chicago", all_day=False):
        count = self.store.state(person_id="fixture")["summary"]["events"]
        with self.assertRaises(ValueError):
            self.add(start, end, tz, all_day)
        self.assertEqual(self.store.state(person_id="fixture")["summary"]["events"], count)

    def test_invalid_zone_and_invalid_dates_are_held(self):
        self.assert_held("2027-01-01T12:30", tz="Not_A_Zone")
        self.assert_held("2027-02-29T12:30")
        self.assert_held("not a date")

    def test_local_spring_forward_gap_and_fall_fold_are_held(self):
        self.assert_held("2027-03-14T02:30")
        self.assert_held("2027-11-07T01:30")

    def test_explicit_fold_offsets_order_real_instants(self):
        self.add("2027-11-07T01:45:00-05:00", "2027-11-07T01:15:00-06:00")
        self.assert_held("2027-11-07T01:15:00-06:00", "2027-11-07T01:45:00-05:00")

    def test_ordinary_local_and_overnight_valid(self):
        event = self.add("2027-02-03T23:20", "2027-02-04T01:00")
        self.assertEqual(event["start_at"], "2027-02-03T23:20")
        self.assert_held("2027-02-03T23:20", "2027-02-03T01:00")

    def test_date_boundaries_are_not_guessed(self):
        event = self.add("2028-02-29","2028-03-01",all_day=True)
        self.assertTrue(event["all_day"])
        # A legacy date-precision event stays a date, not an invented time
        # or asserted all-day event.
        date_only = self.add("2028-02-29")
        self.assertFalse(date_only["all_day"])
        self.assertEqual(date_only["start_at"], "2028-02-29")
        self.assert_held("2028-02-29", "2028-03-01T10:00")
        self.assert_held("2028-02-29","2028-02-28",all_day=True)
        self.assert_held("2028-02-29T09:00",all_day=True)

    def test_invalid_candidate_is_not_registered(self):
        with self.assertRaises(ValueError):
            self.store.register_candidate(person_id="fixture",event_kind="event",title="Fixture",
                start_at="2027-11-07T01:30",timezone="America/Chicago",source_kind="fixture",source_ref="candidate")
        self.assertEqual(self.store.state(person_id="fixture")["summary"]["pending_candidates"],0)


if __name__=="__main__":
    unittest.main()
