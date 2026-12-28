"""CAP-481: synthetic non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_localized_configuration_scope_guard as F


class ContractTests(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(F(local_correction_declared=True, global_conclusion_requested=False, broader_evidence_declared=False)["status"], "LOCAL_CORRECTION_DECLARED_NOT_VERIFIED")
        r = F(local_correction_declared=True, global_conclusion_requested=True, broader_evidence_declared=True)
        self.assertEqual(r["status"], "BROADER_SCOPE_REVIEW_REQUIRED")
        self.assertFalse(r["global_conclusion_installed"])
        self.assertFalse(r["local_restriction_overridden"])

    def test_blocked(self):
        self.assertEqual(F(local_correction_declared=True, global_conclusion_requested=True, broader_evidence_declared=False)["status"], "GLOBAL_SCOPE_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(local_correction_declared=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(broader_evidence_declared="yes")

    def test_no_authority(self):
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred", "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(F()[key], False)
