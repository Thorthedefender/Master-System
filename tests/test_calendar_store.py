import tempfile
import unittest
from pathlib import Path

from services.calendar.msc_calendar_store import CalendarStore


class CalendarStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = CalendarStore(Path(self.temp.name) / "calendar.sqlite3")
        self.calendar = self.store.create_calendar(
            person_id="person-owner",
            name="Personal",
            timezone="America/Chicago",
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_extracted_date_stays_candidate_until_owner_approval(self):
        candidate = self.store.register_candidate(
            person_id="person-owner",
            event_kind="appointment",
            title="Dentist appointment",
            start_at="2026-10-14T10:30:00-05:00",
            end_at="2026-10-14T11:30:00-05:00",
            timezone="America/Chicago",
            location="Example Dental",
            confidence=0.91,
            source_kind="ingest_artifact",
            source_ref="art-calendar-1:date:1",
            source_sha256="a" * 64,
            payload={
                "description": "Extracted from uploaded appointment notice",
                "participants": [
                    {
                        "person_id": "person-owner",
                        "display_name": "Owner",
                        "role": "subject",
                        "source": "owner_identity",
                    }
                ],
            },
        )
        self.assertEqual(candidate["status"], "pending")
        before = self.store.state(person_id="person-owner")
        self.assertEqual(before["summary"]["events"], 0)
        self.assertEqual(before["summary"]["pending_candidates"], 1)
        self.assertTrue(before["policy"]["extracted_dates_are_candidates"])
        self.assertTrue(before["policy"]["candidate_owner_review_required"])

        approved = self.store.review_candidate(
            candidate["candidate_id"],
            "approved",
            reviewer="person-owner",
            calendar_id=self.calendar["calendar_id"],
            person_id="person-owner",
            note="date and appointment verified",
        )
        self.assertEqual(approved["status"], "approved")
        self.assertIsNotNone(approved["resulting_event_id"])
        self.assertEqual(approved["event"]["event_kind"], "appointment")
        self.assertEqual(
            approved["event"]["metadata"]["candidate_source_ref"],
            "art-calendar-1:date:1",
        )
        self.assertEqual(len(approved["event"]["participants"]), 1)

        after = self.store.state(person_id="person-owner")
        self.assertEqual(after["summary"]["events"], 1)
        self.assertEqual(after["summary"]["pending_candidates"], 0)

    def test_rejected_candidate_never_creates_calendar_event(self):
        candidate = self.store.register_candidate(
            event_kind="deadline",
            title="Possible due date",
            start_at="2026-10-01",
            all_day=True,
            timezone="America/Chicago",
            confidence=0.55,
            source_kind="ingest_artifact",
            source_ref="art-calendar-2:date:1",
        )
        rejected = self.store.review_candidate(
            candidate["candidate_id"],
            "rejected",
            reviewer="person-owner",
            note="document was historical, not a current deadline",
        )
        self.assertEqual(rejected["status"], "rejected")
        self.assertIsNone(rejected["resulting_event_id"])
        self.assertEqual(self.store.state()["summary"]["events"], 0)

    def test_event_correction_supersedes_prior_record_without_erasing_it(self):
        original = self.store.add_event(
            calendar_id=self.calendar["calendar_id"],
            person_id="person-owner",
            event_kind="meeting",
            title="Project meeting",
            start_at="2026-10-03T09:00:00-05:00",
            end_at="2026-10-03T10:00:00-05:00",
            timezone="America/Chicago",
            source_kind="manual",
            source_ref="meeting-original",
            actor="person-owner",
        )
        corrected = self.store.add_event(
            calendar_id=self.calendar["calendar_id"],
            person_id="person-owner",
            event_kind="meeting",
            title="Project meeting",
            start_at="2026-10-03T10:00:00-05:00",
            end_at="2026-10-03T11:00:00-05:00",
            timezone="America/Chicago",
            source_kind="owner_correction",
            source_ref="meeting-correction-1",
            supersedes_id=original["event_id"],
            actor="person-owner",
        )
        self.assertEqual(corrected["supersedes_id"], original["event_id"])

        with self.store.connect() as c:
            old = c.execute(
                "SELECT status,start_at FROM events WHERE event_id=?",
                (original["event_id"],),
            ).fetchone()
        self.assertEqual(old["status"], "superseded")
        self.assertEqual(old["start_at"], "2026-10-03T09:00:00-05:00")
        timeline = self.store.timeline(person_id="person-owner")
        self.assertEqual(len(timeline), 1)
        self.assertEqual(timeline[0]["start_at"], "2026-10-03T10:00:00-05:00")

    def test_reminders_participants_and_dependencies_are_explicit(self):
        prep = self.store.add_event(
            calendar_id=self.calendar["calendar_id"],
            person_id="person-owner",
            event_kind="task",
            title="Prepare documents",
            start_at="2026-10-10T17:00:00-05:00",
            timezone="America/Chicago",
            source_kind="manual",
            source_ref="prep-task",
        )
        appointment = self.store.add_event(
            calendar_id=self.calendar["calendar_id"],
            person_id="person-owner",
            event_kind="appointment",
            title="Appointment",
            start_at="2026-10-11T09:00:00-05:00",
            timezone="America/Chicago",
            source_kind="manual",
            source_ref="appointment",
            participants=[
                {
                    "person_id": "person-owner",
                    "display_name": "Owner",
                    "role": "subject",
                    "response_status": "accepted",
                },
                {
                    "display_name": "Example Office",
                    "role": "participant",
                    "response_status": "unknown",
                },
            ],
        )
        reminder = self.store.add_reminder(
            appointment["event_id"],
            minutes_before=60,
            method="notification",
        )
        dependency = self.store.add_dependency(
            appointment["event_id"],
            prep["event_id"],
            relation="requires",
        )
        detailed = self.store.get_event(appointment["event_id"])
        self.assertEqual(len(detailed["participants"]), 2)
        self.assertEqual(detailed["reminders"][0]["reminder_id"], reminder["reminder_id"])
        self.assertEqual(
            detailed["dependencies"][0]["depends_on_event_id"],
            dependency["depends_on_event_id"],
        )


if __name__ == "__main__":
    unittest.main()
