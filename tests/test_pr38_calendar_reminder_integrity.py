import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from services.calendar.msc_calendar_store import CalendarStore

class ReminderTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store=CalendarStore(Path(self.temp.name)/"fixture.sqlite3")
        self.cal=self.store.create_calendar(person_id="fixture",name="Fixture",timezone="UTC")
        self.event=self.make("one")
    def make(self,ref,status="confirmed"):
        return self.store.add_event(calendar_id=self.cal["calendar_id"],person_id="fixture",event_kind="event",
            title="Fixture",start_at="2027-01-02T12:00Z",timezone="UTC",source_kind="fixture",source_ref=ref,status=status)
    def add(self,minutes=20):
        return self.store.add_reminder(self.event["event_id"],minutes_before=minutes,method="notification")
    def test_exact_retry_and_concurrent_submit_preserve_one_record(self):
        first=self.add()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _:self.add(),range(2)))
        self.assertEqual(results,[first,first])
        self.assertEqual(len(self.store.get_event(self.event["event_id"])["reminders"]),1)
    def test_diff_minutes_remain_distinct(self):
        self.add(20)
        self.add(40)
        self.assertEqual(len(self.store.get_event(self.event["event_id"])["reminders"]),2)
    def test_non_integer_inputs_held(self):
        for value in (True,1.5,"20",-1,2**63):
            with self.subTest(value=str(value)),self.assertRaises(ValueError):
                self.add(value)
        self.assertEqual(self.store.get_event(self.event["event_id"])["reminders"],[])
    def test_inactive_reminders_held(self):
        for status in ("cancelled","completed"):
            e=self.make(status,status)
            with self.assertRaises((ValueError,KeyError)):
                self.store.add_reminder(e["event_id"],minutes_before=20)
            self.assertEqual(self.store.get_event(e["event_id"])["reminders"],[])

if __name__=="__main__":
    unittest.main()
