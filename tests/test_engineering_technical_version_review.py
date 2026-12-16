"""CAP-387: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_version_review as F


class ContractTests(unittest.TestCase):
    def test_distinct(self):
        r = F(baseline_version="v1", candidate_version="v2", new_evidence_valid=True,
              back_check_passed=True)
        self.assertEqual(r["status"], "VERSION_REVIEW_DECLARED_NOT_PROMOTED")
        self.assertIs(r["promoted"], False)

    def test_same(self):
        self.assertEqual(F(baseline_version="v1", candidate_version="v1")["status"],
                         "VERSION_REVIEW_BLOCKED")

    def test_rejected(self):
        for args in ({"new_evidence_valid": False}, {"back_check_passed": False}):
            self.assertEqual(F(**args)["status"], "VERSION_REVIEW_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(baseline_version="v1")["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"candidate_version": " "}, {"back_check_passed": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for k in ("permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
