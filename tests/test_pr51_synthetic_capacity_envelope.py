"""Fixed discrete synthetic CalendarStore capacity measurements only."""
import contextlib
import io
import tracemalloc
import unittest
from unittest.mock import patch

from services.system import msc_synthetic_capacity_envelope as capacity


class SyntheticCapacityEnvelopeTests(unittest.TestCase):
    def test_actual_six_fixed_points_and_two_repeats(self):
        result=capacity.measure()
        self.assertEqual(result["status"],"passed")
        self.assertEqual(len(result["points"]),6)
        self.assertFalse(result["maximum_capacity_measured"])
        self.assertIsNone(result["supported_host_limit"])
        self.assertFalse(result["deployed_capacity_verified"])
        self.assertEqual(result["host_acceptance"]["status"],"held")
        for case in result["points"]:
            self.assertTrue(case["stable"])
            self.assertEqual(len(case["samples"]),2)
            self.assertGreater(case["instrumented_whole_fixture_units_per_second_range"]["minimum"],0)
            self.assertGreater(case["traced_python_peak_bytes_range"]["maximum"],0)
            if case["workload"]=="timeline":
                self.assertEqual(case["observed_bottleneck"]["rows"],case["parameters"][1])
                self.assertGreater(case["observed_bottleneck"]["native_select_count"],1)

    def test_unrepeatable_sample_holds_and_no_extrapolation(self):
        good={"valid":True,"stable_metrics":{"occurrences":60},"observed":{},"fixture_elapsed_ns":1000,"traced_python_peak_bytes":10}
        bad={**good,"stable_metrics":{"occurrences":61}}
        with patch.object(capacity,"_sample",side_effect=[good,bad]):
            result=capacity.measure()
        self.assertEqual(result["status"],"held")
        self.assertEqual(len(result["points"]),1)
        self.assertNotIn("instrumented_whole_fixture_units_per_second_range",result["points"][0])
        self.assertIsNone(result["supported_host_limit"])

    def test_existing_tracer_is_not_stopped_or_used_as_own_measurement(self):
        if tracemalloc.is_tracing():
            self.skipTest("test runner already tracing")
        tracemalloc.start()
        try:
            result=capacity.measure()
            self.assertEqual(result["status"],"held")
            self.assertEqual(result["points"],[])
            self.assertTrue(tracemalloc.is_tracing())
        finally:
            tracemalloc.stop()

    def test_cli_does_not_accept_external_database_or_unbounded_workload(self):
        with contextlib.redirect_stderr(io.StringIO()),patch.object(capacity,"measure") as measure:
            for arg in (["--database","fixture"],["--count","999999"]):
                with self.assertRaises(SystemExit) as error:
                    capacity.main(arg)
                self.assertEqual(error.exception.code,2)
            measure.assert_not_called()
