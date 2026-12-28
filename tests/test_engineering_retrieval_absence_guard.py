"""CAP-476: synthetic non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_retrieval_absence_guard as F


class ContractTests(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(F(record_retrieved=True, absence_claim_from_retrieval=False)["status"], "RETRIEVAL_DECLARED_NOT_VERIFIED")
        r = F(record_retrieved=False, absence_claim_from_retrieval=False)
        self.assertEqual(r["status"], "PENDING_NO_SOURCE")
        self.assertEqual(r["event_occurrence"], "UNKNOWN_NO_DATA")

    def test_blocked(self):
        self.assertEqual(F(record_retrieved=False, absence_claim_from_retrieval=True)["status"], "RETRIEVAL_ABSENCE_CLAIM_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(absence_claim_from_retrieval=False)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(record_retrieved="yes")

    def test_no_authority(self):
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred", "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(F()[key], False)
