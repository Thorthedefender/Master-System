"""CAP-342: qualitative instrumentation lag, not historical reconstruction."""
import unittest

from services.relational.msc_instrumentation_quality import describe_sensor_deployment_lag


class SensorDeploymentLagTests(unittest.TestCase):
    def test_positive_comparable_lag(self):
        result = describe_sensor_deployment_lag(reference_depth=4, instrumented_depth=2,
            same_horizon_verified=True, comparable_scale_verified=True)
        self.assertEqual(result["deployment_lag_status"], "DECLARED_COVERAGE_LAG")

    def test_equal_and_reversed(self):
        for depth, expected in ((2, "DECLARED_DEPTHS_EQUAL"), (1, "UNRESOLVED_DEPTH_ORDER")):
            result = describe_sensor_deployment_lag(reference_depth=depth, instrumented_depth=2,
                same_horizon_verified=True, comparable_scale_verified=True)
            self.assertEqual(result["deployment_lag_status"], expected)

    def test_missing_values(self):
        for ref, observed in ((None, None), (2, None), (None, 2)):
            result = describe_sensor_deployment_lag(reference_depth=ref, instrumented_depth=observed,
                same_horizon_verified=True, comparable_scale_verified=True)
            self.assertEqual(result["deployment_lag_status"], "UNKNOWN_NO_DATA")

    def test_no_cross_horizon_or_unverified_scale_comparison(self):
        for same, comparable in ((False, True), (True, False), (False, False)):
            result = describe_sensor_deployment_lag(reference_depth=4, instrumented_depth=2,
                same_horizon_verified=same, comparable_scale_verified=comparable)
            self.assertEqual(result["deployment_lag_status"], "UNVERIFIED_COMPARABILITY")

    def test_invalid_metadata(self):
        for value in (True, -1, 1.5, "4"):
            with self.assertRaises(ValueError):
                describe_sensor_deployment_lag(reference_depth=value)
        with self.assertRaises(ValueError):
            describe_sensor_deployment_lag(same_horizon_verified=1)

    def test_no_authority_or_backfill(self):
        result = describe_sensor_deployment_lag(reference_depth=4, instrumented_depth=2,
            same_horizon_verified=True, comparable_scale_verified=True)
        for key in ("reference_depth_inferred", "numeric_lag_estimated",
                    "historical_measurement_backfilled", "independent_verification",
                    "source_evidence", "state_mutation"):
            self.assertFalse(result[key])


if __name__ == "__main__":
    unittest.main()
