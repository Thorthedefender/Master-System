"""PR37-456: actual synthetic profiling command and native query parity."""
import io
import json
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch
from services.calendar.msc_calendar_profile import profile, main

class CalendarQueryProfileTests(unittest.TestCase):
    def test_native_timeline_profile_measures_both_plans_and_amplification(self):
        report=profile(2400,200)
        before,after=report["baseline"],report["candidate"]
        self.assertTrue(report["result_parity"])
        self.assertTrue(report["candidate_index_observed"])
        self.assertEqual(before["ordered_id_sha256"],after["ordered_id_sha256"])
        self.assertEqual(before["rows_returned"],200)
        self.assertEqual(after["rows_returned"],200)
        self.assertTrue(any("TEMP B-TREE" in row for row in before["root_query_plan"]))
        self.assertFalse(any("TEMP B-TREE" in row for row in after["root_query_plan"]))
        self.assertLess(after["native_vm_steps"],before["native_vm_steps"])
        self.assertEqual(after["native_select_count"],601)
        self.assertTrue(report["remaining_query_amplification"])
        self.assertGreater(after["instrumented_elapsed_ns"],0)
        self.assertEqual(report["evidence_class"],"synthetic_fixture")
        self.assertFalse(report["live_host_verified"])
        self.assertFalse(report["host_acceptance_verified"])

    def test_manual_command_outputs_bounded_structured_receipt(self):
        out=io.StringIO()
        with redirect_stdout(out):
            code=main(["--events","60","--limit","10"])
        self.assertEqual(code,0)
        report=json.loads(out.getvalue())
        self.assertEqual(report["fixture_events"],60)
        self.assertEqual(report["candidate"]["rows_returned"],10)
        self.assertIn("sqlite_version",report)
        self.assertFalse(report["instrumented_timing_is_wall_clock_claim"])
        self.assertNotIn("fixture-owner",out.getvalue())
        self.assertNotIn("synthetic.sqlite3",out.getvalue())

    def test_invalid_budget_rejected_before_any_fixture(self):
        with patch("services.calendar.msc_calendar_profile.tempfile.TemporaryDirectory") as temp:
            for events,limit in ((2,1),(10001,1),(3,0),(3,501),(True,2)):
                with self.subTest(events=events,limit=limit),self.assertRaises(ValueError):
                    profile(events,limit)
            temp.assert_not_called()
        with redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as result:
            main(["--events","10001"])
        self.assertEqual(result.exception.code,2)
