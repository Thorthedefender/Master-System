"""CAP-450: non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_ensemble_declarations as F


class ContractTests(unittest.TestCase):
    def test_positive(self):
        r = F(m0=True, m2=False, m6=True)
        self.assertEqual(r["available_candidates"], ("M0", "M6"))
        self.assertNotIn("M2", r["unknown_candidates"])
        self.assertEqual(r["status"], "CANDIDATES_DECLARED_NOT_VERIFIED")

    def test_blocked(self):
        self.assertEqual(F(**{f"m{i}": False for i in range(7)})["status"], "NO_CANDIDATES_DECLARED")

    def test_missing(self):
        self.assertEqual(F()["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(len(F()["unknown_candidates"]), 7)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(m1=1)

    def test_no_authority(self):
        r = F()
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred",
                    "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(r[key], False)
