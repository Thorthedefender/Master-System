"""CAP-421: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_independent_baseline as F


class ContractTests(unittest.TestCase):
    def test_positive(self):
        r = F(reference_baseline="BASELINE_A", branch_baseline="BASELINE_A", prior_output_used=False)
        self.assertEqual(r["status"], "BASELINE_MATCH_DECLARED_NOT_VERIFIED")
        self.assertIs(r["baseline_changed"], False)

    def test_blocked(self):
        for args in ({"prior_output_used": True}, {"reference_baseline": "BASELINE_A", "branch_baseline": "BASELINE_B"}):
            self.assertEqual(F(**args)["status"], "INDEPENDENT_BASELINE_BLOCKED")

    def test_unknown(self):
        self.assertEqual(F(reference_baseline="BASELINE_A", prior_output_used=False)["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(F(reference_baseline="BASELINE_A", branch_baseline="BASELINE_A")["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"reference_baseline": "OTHER"}, {"branch_baseline": True}, {"prior_output_used": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_independence(self):
        r = F(reference_baseline="BASELINE_B")
        self.assertIsNone(r["branch_baseline"])
        self.assertIs(r["baseline_generated"], False)

    def test_no_authority(self):
        r = F()
        for k in ("test_simulated", "baseline_changed", "permission_granted", "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
