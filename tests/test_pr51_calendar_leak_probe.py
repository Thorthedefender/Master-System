"""PR37-464 bounded resource retention across actual synthetic reads."""
import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from services.calendar import msc_calendar_leak_probe as probe


class CalendarLeakProbeTests(unittest.TestCase):
    def test_actual_repeated_native_reads_and_failed_reads_release_resources(self):
        report = probe.measure(300)
        self.assertEqual(report["status"], "measured")
        self.assertEqual([s["cycle"] for s in report["samples"]], [0, 100, 200, 300])
        self.assertEqual(report["expected_failed_reads"], 40)
        self.assertEqual(report["observed_failed_reads"], 40)
        self.assertTrue(report["stable_read_results"])
        self.assertTrue(report["managed_connections_released"])
        self.assertTrue(report["handles_released"])
        self.assertTrue(report["threads_released"])
        self.assertIsInstance(report["steady_state_rss_slope_bytes_per_cycle"], float)
        self.assertFalse(report["zero_leak_claim"])
        self.assertEqual(report["host_acceptance"]["status"], "held")

    def test_unavailable_process_measurement_not_reported_as_zero(self):
        with patch.object(probe, "_sample", return_value=None):
            report = probe.measure(300)
        self.assertEqual(report["status"], "held")
        self.assertFalse(report["resource_samples_available"])
        self.assertIsNone(report["steady_state_rss_slope_bytes_per_cycle"])
        self.assertIsNone(report["steady_state_rss_range_bytes"])

    def test_residual_handle_and_thread_growth_holds_report(self):
        def sample(n):
            return {"rss_bytes": 10000 + n * 100, "open_handles": 4 + n, "threads": 1 + n}
        with patch.object(probe, "_sample", side_effect=[sample(n) for n in range(6)]):
            report = probe.measure(300)
        self.assertEqual(report["status"], "held")
        self.assertFalse(report["handles_released"])
        self.assertFalse(report["threads_released"])
        self.assertGreater(report["steady_state_rss_slope_bytes_per_cycle"], 0)

    def test_invalid_workload_held_before_fixture(self):
        with patch.object(probe.tempfile, "TemporaryDirectory") as temp:
            for invalid in (True, 0, 299, 301, 6001, "300"):
                with self.assertRaises(ValueError):
                    probe.measure(invalid)
            temp.assert_not_called()

    def test_manual_cli_receipt_and_nonzero_on_missing_metrics(self):
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(probe.main(["--cycles", "300"]), 0)
        report = json.loads(output.getvalue())
        self.assertEqual(report["evidence"]["evidence_class"], "synthetic_fixture")
        self.assertNotIn("synthetic.sqlite3", output.getvalue())
        with patch.object(probe, "_sample", return_value=None), redirect_stdout(io.StringIO()):
            self.assertEqual(probe.main(["--cycles", "300"]), 2)
