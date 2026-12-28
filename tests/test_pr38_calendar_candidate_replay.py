"""Synthetic source receipt replay behavior; no service or real data."""
import tempfile
from concurrent.futures import ThreadPoolExecutor
import unittest
from pathlib import Path

from services.calendar.msc_calendar_store import CalendarStore


class CandidateReplayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = CalendarStore(Path(self.tmp.name) / "calendar.sqlite3")
        self.values = dict(person_id="fixture-subject", event_kind="appointment", title="Fixture meeting",
            start_at="2027-01-01T12:00:00+00:00", end_at="2027-01-01T13:00:00+00:00", timezone="UTC",
            source_kind="fixture",source_ref="fixture-receipt-1",source_sha256="a"*64,
            payload={"description":"Fixture agenda"}, confidence=.7)
        self.first = self.store.register_candidate(**self.values)

    def test_exact_replay_reuses_candidate(self):
        r = self.store.register_candidate(**self.values)
        self.assertEqual(r["candidate_id"], self.first["candidate_id"])
        self.assertEqual(self.store.state(person_id="fixture-subject")["summary"]["pending_candidates"], 1)

    def test_conflicting_source_revision_is_not_reported_as_accepted_replay(self):
        with self.assertRaises(ValueError):
            self.store.register_candidate(**{**self.values, "title":"Revised fixture meeting"})
        self.assertEqual(self.store.register_candidate(**self.values)["title"], "Fixture meeting")

    def test_repeated_concurrent_registration_shares_one_identity(self):
        values = {**self.values, "source_ref": "fixture-receipt-2"}
        with ThreadPoolExecutor(max_workers=2) as executor:
            result = list(executor.map(lambda _: self.store.register_candidate(**values), range(2)))
        self.assertEqual(result[0]["candidate_id"], result[1]["candidate_id"])
        self.assertEqual(self.store.state(person_id="fixture-subject")["summary"]["pending_candidates"], 2)

    def test_reference_longer_than_stored_identity_denied(self):
        with self.assertRaisesRegex(ValueError, "exceeds stored length"):
            self.store.register_candidate(**{**self.values, "source_ref":"x"*1201})
        self.assertEqual(self.store.state(person_id="fixture-subject")["summary"]["pending_candidates"], 1)

    def test_conflicting_provenance_or_payload_held(self):
        for change in ({"source_sha256":"b"*64}, {"payload":{"description":"Revised fixture agenda"}}):
            with self.subTest(change=list(change)), self.assertRaises(ValueError):
                self.store.register_candidate(**{**self.values, **change})
        self.assertEqual(self.store.state(person_id="fixture-subject")["summary"]["pending_candidates"], 1)

if __name__ == "__main__":
    unittest.main()
