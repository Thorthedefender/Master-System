"""CAP-345: test coverage cannot establish installation or authorization."""
import unittest
from services.relational.msc_instrumentation_quality import describe_sensor_test_noninference


class SensorTestNoninferenceTests(unittest.TestCase):
    def test_diagnostic_declarations(self):
        for stage in ("TRACE", "VAPOR_DENSE", "SENSOR_WETTED", "CALIBRATABLE"):
            r = describe_sensor_test_noninference(declared_stage=stage)
            self.assertEqual(r["boundary_status"], "DIAGNOSTIC_DECLARATION_ONLY")
            self.assertEqual(r["occupancy_status"], "UNKNOWN_NO_DATA")
            self.assertEqual(r["authorization_status"], "UNKNOWN_NO_DATA")
            self.assertEqual(r["deployment_status"], "UNKNOWN_NO_DATA")

    def test_authority_exclusions(self):
        for stage in ("SELECTED", "ENACTED"):
            r = describe_sensor_test_noninference(declared_stage=stage)
            self.assertEqual(r["boundary_status"], "OUTSIDE_DIAGNOSTIC_AUTHORITY")
            self.assertEqual(r["deployment_status"], "UNKNOWN_NO_DATA")
            self.assertEqual(r["authorization_status"], "UNKNOWN_NO_DATA")

    def test_unknown(self):
        r = describe_sensor_test_noninference()
        self.assertEqual(r["boundary_status"], "UNKNOWN_NO_DATA")
        self.assertEqual(r["occupancy_status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for stage in (1, True, [], "unknown"):
            with self.assertRaises(ValueError):
                describe_sensor_test_noninference(declared_stage=stage)

    def test_no_mutation_or_inference(self):
        for stage in (None, "SENSOR_WETTED", "CALIBRATABLE", "SELECTED", "ENACTED"):
            r = describe_sensor_test_noninference(declared_stage=stage)
            for key in ("occupancy_inferred", "authorization_inferred",
                        "deployment_inferred", "consent_inferred",
                        "independent_verification", "source_evidence", "state_mutation"):
                self.assertIs(r[key], False)
