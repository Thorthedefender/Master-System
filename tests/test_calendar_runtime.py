import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

import server_runtime
from services.calendar.msc_calendar_store import CalendarStore
from services.identity.msc_identity_store import HumanIdentityStore


class CalendarRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_calendar = server_runtime.CALENDAR_STORE
        cls.original_identity = server_runtime.IDENTITY_STORE
        cls.temp = tempfile.TemporaryDirectory()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), server_runtime.H)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.host, cls.port = cls.server.server_address

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        server_runtime.CALENDAR_STORE = cls.original_calendar
        server_runtime.IDENTITY_STORE = cls.original_identity
        cls.temp.cleanup()

    def setUp(self):
        server_runtime.CALENDAR_STORE = CalendarStore(
            Path(self.temp.name) / f"{self._testMethodName}-calendar.sqlite3"
        )
        server_runtime.IDENTITY_STORE = HumanIdentityStore(
            Path(self.temp.name) / f"{self._testMethodName}-identity.sqlite3"
        )
        server_runtime.IDENTITY_STORE.create_person(
            "Owner Example",
            "self",
            person_id="person-owner",
        )

    def request(self, method, path, body=None):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        raw = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Content-Type": "application/json"} if raw is not None else {}
        conn.request(method, path, body=raw, headers=headers)
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8") or "{}")
        conn.close()
        return response.status, payload

    def test_calendar_runtime_keeps_extracted_dates_candidate_only_until_review(self):
        status, calendar = self.request(
            "POST",
            "/api/calendar/calendars",
            {
                "person_id": "person-owner",
                "name": "Personal",
                "timezone": "America/Chicago",
            },
        )
        self.assertEqual(status, 201)
        calendar_id = calendar["calendar"]["calendar_id"]

        status, candidate = self.request(
            "POST",
            "/api/calendar/candidates",
            {
                "person_id": "person-owner",
                "event_kind": "appointment",
                "title": "Dentist appointment",
                "start_at": "2026-10-14T10:30:00-05:00",
                "end_at": "2026-10-14T11:30:00-05:00",
                "timezone": "America/Chicago",
                "location": "Example Dental",
                "confidence": 0.91,
                "source_kind": "ingest_artifact",
                "source_ref": "art-calendar-runtime:date:1",
                "source_sha256": "a" * 64,
                "payload": {
                    "description": "Extracted from uploaded appointment notice",
                    "participants": [
                        {
                            "person_id": "person-owner",
                            "display_name": "Owner Example",
                            "role": "subject",
                        }
                    ],
                },
            },
        )
        self.assertEqual(status, 201)
        candidate_id = candidate["candidate"]["candidate_id"]
        self.assertEqual(candidate["candidate"]["status"], "pending")

        status, before = self.request(
            "GET",
            "/api/calendar/state?person_id=person-owner&limit=50",
        )
        self.assertEqual(status, 200)
        self.assertEqual(before["summary"]["events"], 0)
        self.assertEqual(before["summary"]["pending_candidates"], 1)
        self.assertTrue(before["policy"]["extracted_dates_are_candidates"])

        status, approved = self.request(
            "POST",
            f"/api/calendar/candidates/{candidate_id}/review",
            {
                "action": "approved",
                "calendar_id": calendar_id,
                "person_id": "person-owner",
                "note": "owner verified date and appointment",
            },
        )
        self.assertEqual(status, 200, approved)
        self.assertEqual(approved["candidate"]["status"], "approved")
        self.assertIsNotNone(approved["candidate"]["resulting_event_id"])

        status, after = self.request(
            "GET",
            "/api/calendar/state?person_id=person-owner&limit=50",
        )
        self.assertEqual(status, 200)
        self.assertEqual(after["summary"]["events"], 1)
        self.assertEqual(after["summary"]["pending_candidates"], 0)
        self.assertEqual(
            after["events"][0]["metadata"]["candidate_source_ref"],
            "art-calendar-runtime:date:1",
        )
        self.assertFalse(after["policy"]["automatic_external_calendar_actions"])

    def test_calendar_runtime_requires_canonical_identity_for_authoritative_events(self):
        status, missing_calendar = self.request(
            "POST",
            "/api/calendar/calendars",
            {
                "person_id": "person-does-not-exist",
                "name": "Should fail",
                "timezone": "America/Chicago",
            },
        )
        self.assertEqual(status, 404)
        self.assertEqual(
            missing_calendar["error"],
            "calendar_identity_or_entity_not_found",
        )

        status, missing_event = self.request(
            "POST",
            "/api/calendar/events",
            {
                "person_id": "person-does-not-exist",
                "event_kind": "meeting",
                "title": "Should fail",
                "start_at": "2026-10-20T09:00:00-05:00",
                "timezone": "America/Chicago",
            },
        )
        self.assertEqual(status, 404)
        self.assertEqual(
            missing_event["error"],
            "calendar_identity_or_entity_not_found",
        )

        status, candidate = self.request(
            "POST",
            "/api/calendar/candidates",
            {
                "event_kind": "deadline",
                "title": "Unscoped historical date",
                "start_at": "2026-10-20",
                "all_day": True,
                "timezone": "America/Chicago",
                "source_kind": "ingest_artifact",
                "source_ref": "art-calendar-unscoped:date:1",
            },
        )
        self.assertEqual(status, 201)
        self.assertEqual(candidate["candidate"]["status"], "pending")

        status, rejected = self.request(
            "POST",
            f"/api/calendar/candidates/{candidate['candidate']['candidate_id']}/review",
            {
                "action": "rejected",
                "note": "historical date was not an active deadline",
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(rejected["candidate"]["status"], "rejected")

        status, state = self.request("GET", "/api/calendar/state?limit=50")
        self.assertEqual(status, 200)
        self.assertEqual(state["summary"]["events"], 0)
        self.assertEqual(state["summary"]["pending_candidates"], 0)


if __name__ == "__main__":
    unittest.main()
