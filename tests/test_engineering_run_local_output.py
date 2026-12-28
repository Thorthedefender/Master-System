"""CAP-380: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_run_local_output as F


class ContractTests(unittest.TestCase):
    def test_default(self):
        self.assertEqual(F(run_id="run-1")["status"], "RUN_LOCAL_ONLY")

    def test_request(self):
        self.assertEqual(F(run_id="run-1", persistence_requested=True)["status"],
                         "SEPARATE_PERSISTENCE_REVIEW_REQUIRED")

    def test_review_not_promotion(self):
        r = F(run_id="run-1", persistence_requested=True, review_completed=True)
        self.assertEqual(r["status"], "REVIEW_DECLARED_NOT_PROMOTED")
        self.assertIs(r["promoted"], False)

    def test_missing(self):
        self.assertEqual(F()["scope"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"run_id": " "}, {"review_completed": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for k in ("permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
