"""CAP-472: synthetic non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_equipment_branch_bounds as F


class ContractTests(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(F(lower=1, central=2, upper=4, confidence_declared=True, rationale_declared=True)["status"], "BRANCH_BOUNDS_DECLARED_NOT_VERIFIED")

    def test_blocked(self):
        self.assertEqual(F(lower=5, upper=2)["status"], "BRANCH_BOUNDS_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(central=2)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(lower=-1)

    def test_no_authority(self):
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred", "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(F()[key], False)
