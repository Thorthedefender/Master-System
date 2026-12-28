"""Disposable CalendarStore receipt isolation, no active users or external calendar."""
from contextlib import closing
from pathlib import Path
import tempfile
import unittest

from services.calendar.msc_calendar_store import CalendarStore


class CalendarScopeReceiptTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.store = CalendarStore(Path(self.folder.name) / "fixture.db")
        self.first = self.store.create_calendar(person_id="fixture-a", name="A", timezone="UTC")["calendar_id"]
        self.second = self.store.create_calendar(person_id="fixture-b", name="B", timezone="UTC")["calendar_id"]
        self.other = self.store.create_calendar(person_id="fixture-a", name="Other", timezone="UTC")["calendar_id"]

    def event(self, calendar, person):
        return self.store.add_event(calendar_id=calendar, person_id=person, event_kind="event",
            title="Synthetic-only row", start_at="2030-01-01T00:00:00Z", timezone="UTC",
            source_kind="fixture", source_ref="shared-synthetic-source")

    def candidate(self, person, ref="shared-candidate-source"):
        return self.store.register_candidate(person_id=person, event_kind="event",
            title="Synthetic-only row", start_at="2030-01-01T00:00:00Z", timezone="UTC",
            source_kind="fixture", source_ref=ref)

    def counts(self):
        with closing(self.store.connect()) as con:
            return tuple(con.execute("SELECT COUNT(*) FROM " + table).fetchone()[0]
                for table in ("events","calendar_candidates","calendar_events_audit"))

    def test_event_cross_person_duplicate_held_without_new_effect(self):
        self.event(self.first,"fixture-a")
        original = self.counts()
        with self.assertRaisesRegex(ValueError, "^calendar_event_source_scope_conflict$"):
            self.event(self.second,"fixture-b")
        self.assertEqual(self.counts(),original)

    def test_event_same_person_different_calendar_duplicate_held(self):
        self.event(self.first,"fixture-a")
        original = self.counts()
        with self.assertRaisesRegex(ValueError, "^calendar_event_source_scope_conflict$"):
            self.event(self.other,"fixture-a")
        self.assertEqual(self.counts(),original)

    def test_bound_candidate_cross_person_duplicate_held(self):
        self.candidate("fixture-a")
        original = self.counts()
        with self.assertRaisesRegex(ValueError,"^calendar_candidate_source_scope_conflict$"):
            self.candidate("fixture-b")
        self.assertEqual(self.counts(),original)

    def test_bound_and_unbound_candidate_collisions_held_both_directions(self):
        self.candidate("fixture-a","bound")
        self.candidate(None,"unbound")
        original=self.counts()
        for person,ref in ((None,"bound"),("fixture-a","unbound")):
            with self.assertRaisesRegex(ValueError,"^calendar_candidate_source_scope_conflict$"):
                self.candidate(person,ref)
        self.assertEqual(self.counts(),original)

    def test_same_calendar_and_person_event_replay_remains_idempotent(self):
        first=self.event(self.first,"fixture-a")
        original=self.counts()
        again=self.event(self.first,"fixture-a")
        self.assertEqual(first["event_id"],again["event_id"])
        self.assertTrue(again["deduplicated"])
        self.assertEqual(self.counts(),original)

    def test_same_bound_or_unbound_candidate_replay_preserved(self):
        bound=self.candidate("fixture-a","bound")
        unbound=self.candidate(None,"unbound")
        original=self.counts()
        self.assertEqual(self.candidate("fixture-a","bound")["candidate_id"],bound["candidate_id"])
        self.assertEqual(self.candidate(None,"unbound")["candidate_id"],unbound["candidate_id"])
        self.assertEqual(self.counts(),original)
