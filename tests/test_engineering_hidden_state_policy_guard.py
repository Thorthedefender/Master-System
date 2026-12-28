"""CAP-475: synthetic non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_hidden_state_policy_guard as F


class ContractTests(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(F(policy_declared=True, hidden_inference_prohibited=True, unobserved_as_fact=False)["status"], "HIDDEN_STATE_POLICY_DECLARED_NOT_VERIFIED")
        self.assertFalse(F(policy_declared=True, hidden_inference_prohibited=True, unobserved_as_fact=False)["hidden_state_inferred"])

    def test_blocked(self):
        self.assertEqual(F(unobserved_as_fact=True)["status"], "HIDDEN_STATE_POLICY_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(policy_declared=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(policy_declared=1)

    def test_no_authority(self):
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred", "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(F()[key], False)
