"""PR37-286: actual CalendarStore state and synthetic event lifecycle."""
import tempfile
import unittest
from pathlib import Path
from services.calendar.msc_calendar_store import CalendarStore, calendar_capability_inventory

class CalendarCapabilityInventoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = CalendarStore(Path(temp.name) / "calendar.sqlite3")

    def test_actual_empty_state_contains_inventory_without_events(self):
        state = self.store.state(person_id="fixture")
        self.assertEqual(state["capability_inventory"], calendar_capability_inventory())
        self.assertEqual(state["summary"]["events"], 0)
        self.assertEqual(state["events"], [])
        self.assertFalse(state["capability_inventory"]["grant_verified"])
        self.assertFalse(state["capability_inventory"]["automatic_external_actions"])

    def test_declared_implemented_operations_have_existing_methods(self):
        inventory = calendar_capability_inventory()
        methods = {"view_calendar_state":"state", "view_person_timeline":"timeline",
            "create_calendar":"create_calendar", "create_event":"add_event",
            "register_candidate":"register_candidate","review_candidate":"review_candidate",
            "review_ingest_candidate":"review_ingest_candidate","record_reminder":"add_reminder",
            "record_dependency":"add_dependency"}
        rows = {r["id"]:r for r in inventory["operations"]}
        self.assertEqual(len(rows),len(inventory["operations"]))
        self.assertEqual({key for key,row in rows.items() if row["status"]=="implemented"},set(methods))
        for key,method in methods.items():
            self.assertTrue(callable(getattr(self.store,method)))
            self.assertIn(rows[key]["authority"],("existing_read_boundary","existing_owner_review_boundary"))
        for key in ("external_calendar_sync","send_invitations","deliver_external_reminders"):
            self.assertEqual(rows[key]["status"],"unavailable")
            self.assertEqual(rows[key]["authority"],"none")

    def test_candidate_does_not_create_event_until_review(self):
        cal = self.store.create_calendar(person_id="fixture",name="Training",timezone="UTC")
        candidate = self.store.register_candidate(person_id="fixture",event_kind="event",
            title="Training item",start_at="2030-01-01T12:00:00+00:00",timezone="UTC",
            source_kind="fixture",source_ref="fixture-1")
        before = self.store.state(person_id="fixture")
        self.assertEqual(before["summary"]["events"],0)
        self.assertEqual(before["summary"]["pending_candidates"],1)
        self.store.review_candidate(candidate["candidate_id"],"approved",reviewer="fixture",
            calendar_id=cal["calendar_id"],person_id="fixture")
        after = self.store.state(person_id="fixture")
        self.assertEqual(after["summary"]["events"],1)
        self.assertEqual(after["summary"]["pending_candidates"],0)
        self.assertEqual(after["capability_inventory"],before["capability_inventory"])
        self.assertFalse(after["policy"]["automatic_external_calendar_actions"])

    def test_independent_inventory_reads_do_not_change_other_copies(self):
        first=calendar_capability_inventory()
        first["operations"][0]["status"]="unavailable"
        self.assertEqual(calendar_capability_inventory()["operations"][0]["status"],"implemented")
