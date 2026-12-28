import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from services.calendar.msc_calendar_store import CalendarStore

class EventReplayFollowupTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.store=CalendarStore(Path(temp.name)/"fixture.db")
        self.cal=self.store.create_calendar(person_id="fixture",name="Training",timezone="UTC")
        self.values=dict(calendar_id=self.cal["calendar_id"],person_id="fixture",event_kind="appointment",
                         title="Fixture event",start_at="2027-01-02T12:00Z",timezone="UTC",
                         source_kind="fixture",source_ref="event1",source_sha256="a"*64,metadata={"fixture":1})
        self.first=self.store.add_event(**self.values)
    def add(self,**changes):
        return self.store.add_event(**{**self.values,**changes})
    def test_conflicting_same_source_facts_are_held(self):
        for change in ({"title":"Changed title"},{"start_at":"2027-01-02T13:00Z"},{"status":"cancelled"},
                       {"source_sha256":"b"*64},{"metadata":{"fixture":2}},{"confidence":.5}):
            with self.subTest(change=change),self.assertRaises(ValueError):
                self.add(**change)
        self.assertEqual(self.store.get_event(self.first["event_id"])["title"],"Fixture event")
        self.assertEqual(self.store.state(person_id="fixture")["summary"]["events"],1)
    def test_exact_source_replay_preserves_identity(self):
        self.assertEqual(self.add()["event_id"],self.first["event_id"])
        self.assertTrue(self.add()["deduplicated"])
    def test_oversized_reference_is_not_truncated(self):
        with self.assertRaises(ValueError):
            self.add(source_ref="x"*1201)
        self.assertEqual(self.store.state(person_id="fixture")["summary"]["events"],1)
    def test_superseded_source_cannot_be_reintroduced_as_new(self):
        corrected=self.add(source_ref="corrected",title="Corrected",supersedes_id=self.first["event_id"])
        with self.assertRaises(ValueError):
            self.add()
        self.assertEqual(self.store.get_event(self.first["event_id"])["status"],"superseded")
        self.assertEqual(self.store.state(person_id="fixture")["summary"]["events"],1)
        self.assertEqual(self.store.get_event(corrected["event_id"])["title"],"Corrected")
    def test_concurrent_new_exact_request_reuses_receipt(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            result=list(pool.map(lambda _:self.add(source_ref="parallel"),range(2)))
        self.assertEqual(result[0]["event_id"],result[1]["event_id"])
        self.assertEqual(self.store.state(person_id="fixture")["summary"]["events"],2)

    def test_explicit_participant_replay_matches_normalized_receipt(self):
        participants=[{"person_id":"fixture","role":"subject","display_name":"Fixture"}]
        first=self.add(source_ref="participants",participants=participants)
        same=self.add(source_ref="participants",participants=participants)
        self.assertEqual(same["event_id"],first["event_id"])
        with self.assertRaises(ValueError):
            self.add(source_ref="participants",participants=[])
        with self.assertRaises(ValueError):
            self.add(source_ref="participants",participants=[{"person_id":"different-fixture","role":"subject"}])
        self.assertEqual(self.store.get_event(first["event_id"])["participants"],first["participants"])
