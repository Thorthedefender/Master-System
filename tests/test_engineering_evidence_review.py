"""CAP-365: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_evidence_review


class ContractTests(unittest.TestCase):
    def test_complete_declared_coverage(self):
        r = describe_engineering_evidence_review(repeated=True, cross_day=True,
            cross_context=True, independent_source_contribution=True,
            measurement_coherence=True, load_robustness=True, local_explanation_excluded=True)
        self.assertEqual(r["status"], "DECLARED_REVIEW_CRITERIA_MET_NOT_VALIDATED")
        self.assertEqual(len(r["criteria"]), 7)

    def test_missing_independent_contribution(self):
        r = describe_engineering_evidence_review(repeated=True, cross_day=True,
            cross_context=True, measurement_coherence=True, load_robustness=True,
            local_explanation_excluded=True)
        self.assertEqual(r["status"], "UNKNOWN_NO_DATA")

    def test_explicit_unmet_preserved(self):
        r = describe_engineering_evidence_review(independent_source_contribution=False)
        self.assertEqual(r["status"], "DOCUMENTATION_CRITERION_UNMET")
        self.assertEqual(r["criteria"]["cross_day"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            describe_engineering_evidence_review(repeated=1)

    def test_no_authority(self):
        r = describe_engineering_evidence_review()
        for k in ("evidence_promoted", "review_performed", "permission_granted",
                  "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation"):
            self.assertIs(r[k], False)
