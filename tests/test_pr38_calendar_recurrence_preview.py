"""Manual recurrence preview is bounded, local and non-mutating."""
import tempfile
import unittest
from pathlib import Path

from services.calendar.msc_calendar_recurrence import preview_recurrence
from services.calendar.msc_calendar_store import CalendarStore


class RecurrenceTests(unittest.TestCase):
    def preview(self, rule, start="2027-01-01", exclude_dates=None, limit=128,
                zone_name="UTC", all_day=True):
        return preview_recurrence(start=start,zone_name=zone_name,all_day=all_day,
            rule=rule,exclude_dates=exclude_dates,limit=limit)

    def test_daily_interval_and_manual_exception(self):
        out=self.preview("FREQ=DAILY;INTERVAL=2;COUNT=4",exclude_dates=["2027-01-03"])
        self.assertEqual(out["status"],"complete")
        self.assertEqual([x["start"] for x in out["occurrences"]],["2027-01-01","2027-01-05","2027-01-07"])
        self.assertFalse(out["event_created"])

    def test_weekly_wall_time_follows_named_zone(self):
        out=self.preview("FREQ=WEEKLY;COUNT=2", start="2027-03-07T10:00:00-06:00",
            zone_name="America/Chicago", all_day=False)
        self.assertEqual([x["start"] for x in out["occurrences"]],
            ["2027-03-07T10:00:00-06:00","2027-03-14T10:00:00-05:00"])

    def test_month_end_and_leap_year_skip_not_clamp(self):
        out=self.preview("FREQ=MONTHLY;COUNT=3", start="2027-01-31")
        self.assertEqual([x["start"] for x in out["occurrences"]],["2027-01-31","2027-03-31","2027-05-31"])
        out=self.preview("FREQ=YEARLY;COUNT=2", start="2028-02-29")
        self.assertEqual([x["start"] for x in out["occurrences"]],["2028-02-29","2032-02-29"])

    def test_finite_until_and_limit(self):
        self.assertEqual(self.preview("FREQ=DAILY;UNTIL=20270103")["count_previewed"],3)
        out=self.preview("FREQ=DAILY;COUNT=20",limit=2)
        self.assertEqual(out["status"],"truncated")
        self.assertEqual(out["count_previewed"],2)

    def test_unsupported_unbounded_duplicate_bad_until_denied(self):
        for rule in ("FREQ=DAILY", "FREQ=DAILY;COUNT=10000", "FREQ=DAILY;COUNT=2;COUNT=3",
                     "FREQ=DAILY;COUNT=2;BYDAY=MO","FREQ=DAILY;UNTIL=20270230"):
            with self.subTest(rule=rule), self.assertRaises(ValueError):
                self.preview(rule)

    def test_gap_is_held_not_shifted(self):
        with self.assertRaises(ValueError):
            self.preview("FREQ=WEEKLY;COUNT=2",start="2027-03-07T02:30:00-06:00",
                zone_name="America/Chicago",all_day=False)

    def test_store_preview_does_not_create_events_and_preserves_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=CalendarStore(Path(tmp)/"fixture.sqlite3")
            cal=store.create_calendar(person_id="fixture",name="Fixture",timezone="UTC")
            event=store.add_event(calendar_id=cal["calendar_id"],person_id="fixture",
                event_kind="event",title="Fixture",start_at="2027-01-01",timezone="UTC",all_day=True,
                source_kind="fixture",source_ref="one",recurrence_rule="FREQ=DAILY;COUNT=3")
            before=store.state(person_id="fixture")["summary"]
            out=store.preview_event_occurrences(event_id=event["event_id"],person_id="fixture")
            self.assertEqual(out["count_previewed"],3)
            self.assertEqual(store.state(person_id="fixture")["summary"],before)
            with self.assertRaises(KeyError):
                store.preview_event_occurrences(event_id=event["event_id"],person_id="other-fixture")

if __name__=="__main__":
    unittest.main()
