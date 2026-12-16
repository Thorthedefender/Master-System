"""CAP-377: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_test_milestones as F


class ContractTests(unittest.TestCase):
    def test_history_not_current(self):
        r = F(first_recorded_occurrence=True, historical_provenance_valid=True)
        self.assertEqual(r["historical_status"], "DECLARED_PRESENT_NOT_VERIFIED")
        self.assertEqual(r["current_status"], "UNKNOWN_NO_DATA")

    def test_current_negative(self):
        r = F(first_recorded_occurrence=True, historical_provenance_valid=True,
              current_retest_passed=False, current_provenance_valid=True)
        self.assertEqual(r["current_status"], "DECLARED_ABSENT_NOT_VERIFIED")

    def test_current_independent_and_blocked(self):
        r = F(current_retest_passed=True, current_provenance_valid=True,
              historical_provenance_valid=False)
        self.assertEqual(r["historical_status"], "DECLARED_PROVENANCE_BLOCKED")
        self.assertEqual(r["current_status"], "DECLARED_PRESENT_NOT_VERIFIED")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(current_retest_passed=1)

    def test_no_authority(self):
        r = F()
        for k in ("anchor_created", "qualification_verified", "calibration_performed",
                  "permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation"):
            self.assertIs(r[k], False)
