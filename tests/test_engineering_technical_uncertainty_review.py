"""CAP-454: non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_uncertainty_review as F


class ContractTests(unittest.TestCase):
    def test_positive(self):
        r = F(horizon_widening_reviewed=True, regime_uncertainty_reviewed=True,
              disagreement_reviewed=True, coverage_reviewed=True, excessive_disagreement=False)
        self.assertEqual(r["status"], "UNCERTAINTY_REVIEW_DECLARED_NOT_VERIFIED")
        self.assertIsNone(r["confidence_score"])

    def test_blocked(self):
        self.assertEqual(F(excessive_disagreement=True)["status"], "SINGLE_ESTIMATE_BLOCKED")
        self.assertEqual(F(coverage_reviewed=False)["status"], "UNCERTAINTY_REVIEW_INCOMPLETE")

    def test_missing(self):
        self.assertEqual(F()["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(F()["central_estimate"])

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(excessive_disagreement=1)

    def test_no_authority(self):
        r = F()
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred",
                    "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(r[key], False)
