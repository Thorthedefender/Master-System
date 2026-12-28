"""CAP-464: non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_forecast_authority_guard as F


class ContractTests(unittest.TestCase):
    def test_declared_limits(self):
        r = F(presented_as_observation=False, presented_as_personal_state=False,
              presented_as_consent=False, presented_as_deterministic_decision=False,
              uncertainty_disclosed=True)
        self.assertEqual(r["status"], "AUTHORITY_LIMITS_DECLARED_NOT_VERIFIED")
        self.assertFalse(r["forecast_validated"])

    def test_blocked(self):
        for field in ("presented_as_observation", "presented_as_personal_state",
                      "presented_as_consent", "presented_as_deterministic_decision", "uncertainty_disclosed"):
            r = F(**{field: field != "uncertainty_disclosed"})
            self.assertEqual(r["status"], "FORECAST_AUTHORITY_OVERREACH_BLOCKED")
            self.assertIn(field, r["blocked"])

    def test_missing(self):
        self.assertEqual(F(uncertainty_disclosed=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(presented_as_observation=1)

    def test_no_authority(self):
        r = F()
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred",
                    "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(r[key], False)
