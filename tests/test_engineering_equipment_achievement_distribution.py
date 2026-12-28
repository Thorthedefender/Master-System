"""CAP-471: synthetic non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_equipment_achievement_distribution as F


class ContractTests(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(F(passed=2, partial=1, failed=1, total=4, evidence_bound_declared=True)["status"], "DISTRIBUTION_DECLARED_NOT_VERIFIED")
        self.assertEqual(F(passed=2, partial=1, failed=1, total=4, evidence_bound_declared=True)["distribution"], {"passed": 0.5, "partial": 0.25, "failed": 0.25})

    def test_blocked(self):
        self.assertEqual(F(passed=2, partial=1, failed=1, total=3, evidence_bound_declared=True)["status"], "DISTRIBUTION_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(total=4)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(passed=True)

    def test_no_authority(self):
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred", "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(F()[key], False)
