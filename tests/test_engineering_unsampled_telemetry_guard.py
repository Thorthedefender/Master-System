"""CAP-479: synthetic non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_unsampled_telemetry_guard as F


class ContractTests(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(F(startup_observed=True, voltage_sampled=True, temperature_sampled=False, vibration_sampled=False, default_substitution=False)["status"], "PARTIAL_TELEMETRY_COVERAGE")
        r = F(startup_observed=True, default_substitution=False)
        self.assertEqual(r["channels"], {"voltage": "UNKNOWN_NO_DATA", "temperature": "UNKNOWN_NO_DATA", "vibration": "UNKNOWN_NO_DATA"})
        self.assertEqual(r["measurement_values"], {"voltage": None, "temperature": None, "vibration": None})

    def test_blocked(self):
        self.assertEqual(F(startup_observed=True, default_substitution=True)["status"], "TELEMETRY_DEFAULT_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(startup_observed=True, default_substitution=False)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(voltage_sampled=1)

    def test_no_authority(self):
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred", "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(F()[key], False)
