"""CAP-429: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_conditional_restriction_separation as F


class ContractTests(unittest.TestCase):
    def test_positive(self):
        r = F(restricted_condition_present=False, conditional_prohibition_declared=True,
              authorization_declared=True, scope_matches=True)
        self.assertEqual(r["status"], "AUTHORIZATION_DECLARED_NOT_VERIFIED")
        self.assertIs(r["permission_granted"], False)

    def test_blocked(self):
        for args in ({"restricted_condition_present": True, "conditional_prohibition_declared": True, "authorization_declared": True}, {"authorization_declared": False}, {"scope_matches": False}):
            self.assertEqual(F(**args)["status"], "CONDITIONAL_RESTRICTION_BLOCKED")

    def test_unknown(self):
        self.assertEqual(F(restricted_condition_present=False, conditional_prohibition_declared=True, scope_matches=True)["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(F(conditional_prohibition_declared=True, authorization_declared=True, scope_matches=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"restricted_condition_present": 1}, {"conditional_prohibition_declared": "yes"}, {"authorization_declared": 0}, {"scope_matches": []}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_independence(self):
        r = F(restricted_condition_present=False, conditional_prohibition_declared=True)
        self.assertEqual(r["declarations"]["authorization_declared"], "UNKNOWN_NO_DATA")
        self.assertIs(r["inverse_permission_inferred"], False)

    def test_no_authority(self):
        r = F()
        for k in ("inverse_permission_inferred", "restriction_changed", "operation_executed", "permission_granted", "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
