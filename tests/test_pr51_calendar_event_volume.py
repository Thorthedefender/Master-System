"""PR37-454: real disposable calendar replay baseline, no live effects."""
import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
from services.calendar.msc_calendar_event_volume import measure, main
from services.calendar.msc_calendar_store import CalendarStore

class CalendarEventVolumeTests(unittest.TestCase):
    def test_replay_same_workload_preserves_unique_committed_effects(self):
        result=measure(12,3)
        self.assertEqual(result["status"],"passed")
        self.assertEqual(result["occurrences"],36)
        self.assertEqual(result["duplicate_occurrences"],24)
        self.assertEqual(result["occurrences_per_unique_effect"],3)
        self.assertEqual([r["unique_committed_events"] for r in result["snapshots"]],[12,12,12])
        self.assertEqual([r["recorded_effects"] for r in result["snapshots"]],[12,12,12])
        self.assertTrue(all(r["retained_database_bytes"]>0 for r in result["snapshots"]))
        self.assertEqual(result["audit_consistency"],"consistent_receipts")
        self.assertFalse(result["external_calendar_action_performed"])
        self.assertEqual(result["host_acceptance"]["status"],"held")

    def test_invalid_budget_rejected_before_db_creation(self):
        with patch("services.calendar.msc_calendar_event_volume.tempfile.TemporaryDirectory") as folder:
            for unique,passes in ((0,2),(201,2),(1,1),(1,6),(True,3)):
                with self.assertRaises(ValueError): measure(unique,passes)
            folder.assert_not_called()

    def test_wrong_duplicate_observation_holds_baseline(self):
        original=CalendarStore.add_event
        def inconsistent(store,**kwargs):
            row=original(store,**kwargs)
            return {**row,"deduplicated":False}
        with patch.object(CalendarStore,"add_event",inconsistent):
            result=measure(3,2)
        self.assertEqual(result["status"],"held")
        self.assertFalse(result["stable_committed_effects"])
        self.assertEqual(result["snapshots"][-1]["recorded_effects"],3)

    def test_actual_cli_receipt_bounded_and_synthetic(self):
        out=io.StringIO()
        with redirect_stdout(out):
            code=main(["--unique","4","--passes","2"])
        self.assertEqual(code,0)
        report=json.loads(out.getvalue())
        self.assertEqual(report["evidence_class"] if "evidence_class" in report else report["evidence"]["evidence_class"],"synthetic_fixture")
        self.assertEqual(report["occurrences"],8)
        self.assertNotIn("synthetic.sqlite3",out.getvalue())
