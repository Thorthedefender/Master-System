"""CAP-432: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_fresh_operation_authorization as F


class ContractTests(unittest.TestCase):
    def test_positive(self):
        r = F(prior_authorization=False, current_authorization=True, current_scope_matches=True)
        self.assertEqual(r["status"], "CURRENT_AUTHORIZATION_DECLARED_NOT_VERIFIED")
        self.assertIs(r["permission_granted"], False)

    def test_blocked(self):
        for args in ({"prior_authorization": True, "current_authorization": False}, {"current_authorization": True, "current_scope_matches": False}):
            self.assertEqual(F(**args)["status"], "CURRENT_OPERATION_BLOCKED")

    def test_unknown(self):
        self.assertEqual(F(prior_authorization=True, current_scope_matches=True)["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(F(current_authorization=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"prior_authorization": 1}, {"current_authorization": "yes"}, {"current_scope_matches": 0}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_independence(self):
        r = F(prior_authorization=True)
        self.assertEqual(r["declarations"]["current_authorization"], "UNKNOWN_NO_DATA")
        self.assertIs(r["prior_authorization_carried"], False)

    def test_no_authority(self):
        r = F()
        for k in ("prior_authorization_carried", "current_authorization_inferred", "operation_executed", "permission_granted", "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
