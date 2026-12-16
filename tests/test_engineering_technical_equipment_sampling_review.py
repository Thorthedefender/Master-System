"""CAP-468: non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_equipment_sampling_review as F


class ContractTests(unittest.TestCase):
    def test_complete(self):
        r = F(tolerance_order_checked=True, seed_recorded=True, safety_limits_fixed=True,
              uncertainty_only=True)
        self.assertEqual(r["status"], "SAMPLING_CONFIGURATION_DECLARED_NOT_VERIFIED")
        self.assertEqual(r["draws_executed"], 0)

    def test_blocked(self):
        for field in ("tolerance_order_checked", "safety_limits_fixed", "uncertainty_only"):
            self.assertEqual(F(**{field: False})["status"], "SAMPLING_REVIEW_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(seed_recorded=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(seed_recorded=1)

    def test_no_authority(self):
        r = F()
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred",
                    "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(r[key], False)
