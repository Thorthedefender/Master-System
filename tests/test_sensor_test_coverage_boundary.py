"""CAP-343: generic equipment/software test declarations only."""
import unittest
from services.relational.msc_instrumentation_quality import describe_sensor_test_coverage


class SensorTestCoverageTests(unittest.TestCase):
    def test_candidate(self):
        self.assertEqual(describe_sensor_test_coverage(prior_trace_only=True,
            repeated_material_test_signal=True, adequate_test_coverage=True)["sensor_test_status"],
            "DECLARED_SENSOR_TEST_CANDIDATE")

    def test_negative_blocks(self):
        for key in ("prior_trace_only", "repeated_material_test_signal", "adequate_test_coverage"):
            self.assertEqual(describe_sensor_test_coverage(**{key: False})["sensor_test_status"],
                "CANDIDATE_BLOCKED")

    def test_missing_stays_unknown(self):
        self.assertEqual(describe_sensor_test_coverage()["sensor_test_status"], "UNKNOWN_NO_DATA")
        self.assertEqual(describe_sensor_test_coverage(prior_trace_only=True,
            repeated_material_test_signal=True)["sensor_test_status"], "UNKNOWN_NO_DATA")

    def test_invalid_types(self):
        for value in (1, "true", [], 0):
            with self.assertRaises(ValueError):
                describe_sensor_test_coverage(adequate_test_coverage=value)

    def test_no_authority(self):
        result = describe_sensor_test_coverage(prior_trace_only=True,
            repeated_material_test_signal=True, adequate_test_coverage=True)
        for key in ("calibration_inferred", "occupancy_inferred", "authorization_inferred",
                    "deployment_inferred", "independent_verification", "source_evidence", "state_mutation"):
            self.assertIs(result[key], False)
