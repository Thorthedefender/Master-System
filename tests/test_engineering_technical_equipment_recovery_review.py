"""CAP-463: non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_equipment_recovery_review as F


class ContractTests(unittest.TestCase):
    def test_complete(self):
        r = F(peak_load_recorded=True, recovery_observation_recorded=True, fault_review_recorded=True)
        self.assertEqual(r["status"], "RECOVERY_REVIEW_DECLARED_NOT_VERIFIED")
        self.assertIsNone(r["recovered"])
        self.assertIsNone(r["recovery_latency"])

    def test_incomplete(self):
        self.assertEqual(F(peak_load_recorded=True, recovery_observation_recorded=False)["status"],
                         "RECOVERY_REVIEW_INCOMPLETE")

    def test_missing(self):
        r = F(peak_load_recorded=True)
        self.assertEqual(r["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(r["fault_spread"])

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(fault_review_recorded=1)

    def test_no_authority(self):
        r = F()
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred",
                    "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(r[key], False)
