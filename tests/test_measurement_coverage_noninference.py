"""CAP-341: missing calibration is not absence of traffic."""
import unittest

from services.relational.msc_instrumentation_quality import describe_measurement_coverage


class MeasurementCoverageTests(unittest.TestCase):
    def test_no_calibration(self):
        result = describe_measurement_coverage(calibration_available=False, coverage_complete=True)
        self.assertEqual(result["measurement_status"], "NO_CALIBRATED_MEASUREMENT")
        self.assertEqual(result["traffic_status"], "UNKNOWN_NO_DATA")

    def test_calibrated_coverage_is_not_traffic(self):
        result = describe_measurement_coverage(calibration_available=True, coverage_complete=True)
        self.assertEqual(result["measurement_status"], "CALIBRATED_COVERAGE_DECLARED")
        self.assertEqual(result["traffic_status"], "UNKNOWN_NO_DATA")

    def test_incomplete(self):
        self.assertEqual(describe_measurement_coverage(calibration_available=True,
            coverage_complete=False)["measurement_status"], "INCOMPLETE_COVERAGE")

    def test_missing(self):
        self.assertEqual(describe_measurement_coverage()["measurement_status"], "UNKNOWN_NO_DATA")

    def test_non_boolean_rejected(self):
        for value in (0, 1, "false", []):
            with self.assertRaises(ValueError):
                describe_measurement_coverage(calibration_available=value)

    def test_non_authoritative(self):
        result = describe_measurement_coverage()
        for key in ("traffic_absence_inferred", "traffic_presence_inferred",
                    "historical_measurement_backfilled", "source_evidence", "state_mutation"):
            self.assertFalse(result[key])


if __name__ == "__main__":
    unittest.main()
