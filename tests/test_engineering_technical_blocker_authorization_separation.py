"""CAP-428: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_blocker_authorization_separation as F


class ContractTests(unittest.TestCase):
    def test_positive(self):
        r = F(interlock_cleared=True, authorization_declared=True, scope_matches=True)
        self.assertEqual(r["status"], "SEPARATE_AUTHORIZATION_DECLARED_NOT_VERIFIED")
        self.assertIs(r["permission_granted"], False)

    def test_blocked(self):
        for args in ({"interlock_cleared": False, "authorization_declared": True}, {"authorization_declared": False, "interlock_cleared": True}, {"scope_matches": False}):
            self.assertEqual(F(**args)["status"], "TECHNICAL_AUTHORIZATION_BLOCKED")

    def test_unknown(self):
        self.assertEqual(F(interlock_cleared=True, scope_matches=True)["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(F(authorization_declared=True, scope_matches=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"interlock_cleared": 1}, {"authorization_declared": "yes"}, {"scope_matches": 0}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_independence(self):
        r = F(interlock_cleared=True)
        self.assertEqual(r["declarations"]["authorization_declared"], "UNKNOWN_NO_DATA")
        self.assertIs(r["authorization_inferred"], False)

    def test_no_authority(self):
        r = F()
        for k in ("authorization_inferred", "interlock_changed", "operation_executed", "permission_granted", "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
