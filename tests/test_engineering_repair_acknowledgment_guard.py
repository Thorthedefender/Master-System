"""CAP-483: synthetic non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_repair_acknowledgment_guard as F


class ContractTests(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(F(notice_delivered=True, response_received=False, closure_claim_from_silence=False)["status"], "DELIVERED_NO_RESPONSE_UNRESOLVED")
        r = F(notice_delivered=True, response_received=False, closure_claim_from_silence=False)
        for key in ("acceptance_inferred", "rejection_inferred", "agreement_inferred", "closure_inferred"):
            self.assertFalse(r[key])
        self.assertEqual(F(notice_delivered=True, response_received=True, closure_claim_from_silence=False)["status"], "RESPONSE_REVIEW_REQUIRED")

    def test_blocked(self):
        self.assertEqual(F(notice_delivered=True, response_received=False, closure_claim_from_silence=True)["status"], "SILENCE_CONCLUSION_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(notice_delivered=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(response_received="yes")

    def test_no_authority(self):
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred", "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(F()[key], False)
