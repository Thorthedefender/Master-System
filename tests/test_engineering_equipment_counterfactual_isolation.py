"""CAP-473: synthetic non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_equipment_counterfactual_isolation as F


class ContractTests(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(F(source_type="COUNTERFACTUAL", observed_intake_requested=False)["status"], "SOURCE_ISOLATION_DECLARED_NOT_VERIFIED")
        self.assertFalse(F(source_type="OBSERVED", observed_intake_requested=True)["observed_intake_granted"])

    def test_blocked(self):
        self.assertEqual(F(source_type="COUNTERFACTUAL", observed_intake_requested=True)["status"], "SOURCE_ISOLATION_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(observed_intake_requested=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(source_type="MAYBE")

    def test_no_authority(self):
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred", "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(F()[key], False)
