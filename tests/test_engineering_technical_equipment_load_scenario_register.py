"""CAP-462: non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_equipment_load_scenario_register as F


class ContractTests(unittest.TestCase):
    def test_complete(self):
        r = F(baseline_declared=True, low_load_declared=True, nominal_load_declared=True,
              high_load_declared=True, safety_review_declared=True)
        self.assertEqual(r["status"], "SCENARIO_REGISTER_DECLARED_NOT_VERIFIED")
        self.assertIsNone(r["scenario_results"])
        self.assertFalse(r["safety_clearance_granted"])

    def test_incomplete(self):
        self.assertEqual(F(safety_review_declared=False)["status"], "SCENARIO_REGISTER_INCOMPLETE")

    def test_missing(self):
        self.assertEqual(F(high_load_declared=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(high_load_declared=1)

    def test_no_authority(self):
        r = F()
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred",
                    "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(r[key], False)
