"""CAP-477: synthetic non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_literal_source_guard as F


class ContractTests(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(F(literal_source_available=True, interpretation_separate=True, interpretation_substituted=False)["status"], "LITERAL_SOURCE_DECLARED_NOT_VERIFIED")
        self.assertEqual(F(literal_source_available=False, interpretation_separate=True, interpretation_substituted=False)["status"], "PENDING_NO_SOURCE")

    def test_blocked(self):
        self.assertEqual(F(interpretation_substituted=True)["status"], "LITERAL_SOURCE_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(interpretation_separate=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(literal_source_available=1)

    def test_no_authority(self):
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred", "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(F()[key], False)
