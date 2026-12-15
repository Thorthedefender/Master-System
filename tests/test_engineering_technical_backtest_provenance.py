"""CAP-451: non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_backtest_provenance as F


class ContractTests(unittest.TestCase):
    def test_positive(self):
        r = F(chronological_split=True, repeated_origins=True, out_of_sample_scoring=True, independent_review=True)
        self.assertEqual(r["status"], "BACKTEST_DECLARED_NOT_VERIFIED")
        self.assertFalse(r["weights_computed"])

    def test_blocked(self):
        r = F(chronological_split=False, repeated_origins=True)
        self.assertEqual(r["status"], "BACKTEST_DECLARATION_BLOCKED")
        self.assertEqual(r["blocked"], ("chronological_split",))

    def test_missing(self):
        self.assertEqual(F()["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(out_of_sample_scoring="yes")

    def test_no_authority(self):
        r = F()
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred",
                    "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(r[key], False)
