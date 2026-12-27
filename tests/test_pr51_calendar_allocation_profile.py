"""PR37-463 exact native timeline allocation comparison."""
import io
import json
import unittest
import tracemalloc
from contextlib import redirect_stdout
from unittest.mock import patch

from services.calendar import msc_calendar_allocation_profile as profile


class CalendarAllocationProfileTests(unittest.TestCase):
    def test_fixed_fixture_full_ordered_projection_parity_and_allocation_savings(self):
        base = profile.measure("baseline", 180)
        candidate = profile.measure("candidate", 180)
        self.assertEqual(base["status"], "measured")
        self.assertEqual(candidate["status"], "measured")
        self.assertEqual(base["complete_ordered_projection_sha256"], candidate["complete_ordered_projection_sha256"])
        self.assertEqual(base["rows_returned"], 180)
        self.assertEqual(candidate["rows_returned"], 180)
        self.assertLess(candidate["traced_peak_bytes"], base["traced_peak_bytes"])
        self.assertGreater(candidate["process_peak_rss_after_bytes"], 0)
        self.assertTrue(candidate["rss_is_process_lifetime_highwater"])
        self.assertFalse(candidate["live_host_verified"])
        self.assertEqual(candidate["host_acceptance"]["status"], "held")

    def test_invalid_fixture_inputs_rejected_before_open(self):
        with patch.object(profile.tempfile, "TemporaryDirectory") as mocked:
            for mode, count in (("invalid", 1), (True, 1), ("candidate", True),
                                ("baseline", 0), ("candidate", 2001)):
                with self.assertRaises(ValueError):
                    profile.measure(mode, count)
            mocked.assert_not_called()

    def test_tracing_released_on_failure_and_existing_tracing_not_reset(self):
        with patch.object(profile.CalendarStore, "timeline", side_effect=ValueError("fixture")):
            with self.assertRaises(ValueError):
                profile.measure("candidate", 1)
            self.assertFalse(tracemalloc.is_tracing())
        tracemalloc.start()
        try:
            with self.assertRaises(ValueError):
                profile.measure("candidate", 1)
            self.assertTrue(tracemalloc.is_tracing())
        finally:
            tracemalloc.stop()

    def test_unavailable_rss_distinct_from_zero_and_held(self):
        with patch.object(profile, "_peak_rss", return_value=None):
            report = profile.measure("candidate", 1)
        self.assertEqual(report["status"], "held")
        self.assertIsNone(report["process_peak_rss_before_bytes"])
        self.assertIsNone(report["process_peak_rss_after_bytes"])
        self.assertGreater(report["traced_peak_bytes"], 0)

    def test_cli_fixed_report_and_host_gate(self):
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(profile.main(["--mode", "candidate", "--rows", "10"]), 0)
        report = json.loads(output.getvalue())
        self.assertEqual(report["evidence"]["evidence_class"], "synthetic_fixture")
        self.assertEqual(report["rows_returned"], 10)
        self.assertNotIn("synthetic.sqlite3", output.getvalue())
