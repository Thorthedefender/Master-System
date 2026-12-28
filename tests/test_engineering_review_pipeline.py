"""CAP-366: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_review_pipeline


class ContractTests(unittest.TestCase):
    def test_complete_declarations(self):
        r = describe_engineering_review_pipeline(decode=True, routing=True,
            observation=True, baseline=True, aggregate_check=True, review=True)
        self.assertEqual(r["status"], "ALL_STAGES_DECLARED_NOT_EXECUTED")
        self.assertEqual(r["unsupported_later_stages"], [])

    def test_later_stage_after_missing(self):
        r = describe_engineering_review_pipeline(decode=True, aggregate_check=True, review=True)
        self.assertEqual(r["status"], "LATER_STAGE_WITH_UNESTABLISHED_PREDECESSOR")
        self.assertEqual(r["unsupported_later_stages"], ["aggregate_check", "review"])

    def test_unmet_and_unknown(self):
        self.assertEqual(describe_engineering_review_pipeline(decode=False)["status"], "DECLARED_INCOMPLETE")
        self.assertEqual(describe_engineering_review_pipeline(decode=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            describe_engineering_review_pipeline(review="complete")

    def test_no_authority(self):
        r = describe_engineering_review_pipeline()
        for k in ("pipeline_executed", "evidence_promoted", "permission_granted",
                  "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation"):
            self.assertIs(r[k], False)
