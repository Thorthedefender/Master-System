import tempfile
import unittest
from pathlib import Path
from services.calendar.msc_calendar_availability import preview_window, MAX_EVENTS
from services.calendar.msc_calendar_store import CalendarStore

class AvailabilityTests(unittest.TestCase):
    def preview(self,rows,buffer=0):
        return preview_window(start="2027-01-01T12:00Z",end="2027-01-01T13:00Z",
            zone_name="UTC",event_rows=rows,travel_buffer_minutes=buffer)

    @staticmethod
    def row(start,end=None,all_day=False,recurrence=None):
        return {"start_at":start,"end_at":end,"timezone":"UTC",
                "all_day":all_day,"recurrence_rule":recurrence}

    def test_touching_boundary_not_conflict_unless_buffer(self):
        row=self.row("2027-01-01T11:00Z","2027-01-01T12:00Z")
        self.assertEqual(self.preview([row])["status"],"available_in_observed_rows")
        self.assertEqual(self.preview([row],15)["status"],"conflict")

    def test_overlapping_offset_is_compared_as_absolute_time(self):
        self.assertEqual(self.preview([self.row("2027-01-01T07:30-05:00","2027-01-01T08:30-05:00")])["conflicts"],1)

    def test_all_day_and_date_precision_distinguished(self):
        self.assertEqual(self.preview([self.row("2027-01-01",all_day=True)])["conflicts"],1)
        self.assertEqual(self.preview([self.row("2027-01-01")])["status"],"held_uncertain_events")

    def test_recurrence_unknown_end_and_malformed_hold(self):
        for row in (self.row("2026-12-01T12:00Z","2026-12-01T13:00Z",recurrence="FREQ=DAILY"),
                    self.row("2027-01-01T11:00Z"),self.row("invalid")):
            self.assertEqual(self.preview([row])["status"],"held_uncertain_events")

    def test_scan_and_buffer_bounded(self):
        self.assertEqual(self.preview([self.row("2027-01-01")]*(MAX_EVENTS+1))["status"],"held_source_limit")
        with self.assertRaises(ValueError):
            self.preview([],241)

    def test_store_preview_read_only_for_selected_subject(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=CalendarStore(Path(tmp)/"fixture.sqlite3")
            cal=store.create_calendar(person_id="fixture",name="Example",timezone="UTC")
            store.add_event(calendar_id=cal["calendar_id"],person_id="fixture",event_kind="event",
                title="Synthetic",start_at="2027-01-01T12:30Z",end_at="2027-01-01T13:30Z",
                timezone="UTC",source_kind="fixture",source_ref="one")
            before=store.state(person_id="fixture")["summary"]
            out=store.preview_availability(person_id="fixture",start_at="2027-01-01T12:00Z",
                end_at="2027-01-01T13:00Z",timezone="UTC")
            self.assertEqual(out["status"],"conflict")
            self.assertFalse(out["event_created"])
            self.assertEqual(store.state(person_id="fixture")["summary"],before)
            with self.assertRaises(KeyError):
                store.preview_availability(person_id="unavailable-fixture",start_at="2027-01-01T12:00Z",
                    end_at="2027-01-01T13:00Z",timezone="UTC")

if __name__=="__main__":
    unittest.main()
