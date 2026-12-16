"""CAP-392: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_promotion_vocabulary as F


class ContractTests(unittest.TestCase):
    def test_vocabulary(self):
        for outcome in ("VALIDATED_AND_PROMOTED", "NOT_PROMOTED", "FAILED_VALIDATION", "REVIEW_REQUIRED"):
            r = F(declared_outcome=outcome, record_provenance_valid=True)
            self.assertEqual(r["declared_outcome"], outcome)
            self.assertEqual(r["status"], "OUTCOME_DECLARED_NOT_VERIFIED")

    def test_not_promotion(self):
        r = F(declared_outcome="VALIDATED_AND_PROMOTED", record_provenance_valid=True)
        self.assertIs(r["promotion_performed"], False)
        self.assertIs(r["promotion_verified"], False)

    def test_blocked(self):
        self.assertEqual(F(record_provenance_valid=False)["status"], "DECLARED_RECORD_BLOCKED")

    def test_unknown(self):
        self.assertEqual(F(declared_outcome="NOT_PROMOTED")["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"declared_outcome": "PASS"}, {"declared_outcome": True},
                     {"record_provenance_valid": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for k in ("permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
