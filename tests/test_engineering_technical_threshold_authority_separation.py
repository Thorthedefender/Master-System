"""CAP-391: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_threshold_authority_separation as F


class ContractTests(unittest.TestCase):
    def test_threshold_not_permission(self):
        r = F(threshold_met=True)
        self.assertEqual(r["status"], "AUTHORIZATION_UNRESOLVED")
        self.assertIs(r["threshold_establishes_consent"], False)

    def test_denied(self):
        self.assertEqual(F(threshold_met=True, explicit_authorization_declared=False)["status"],
                         "AUTHORIZATION_BLOCKED_AS_DECLARED")

    def test_scope_mismatch(self):
        self.assertEqual(F(explicit_authorization_declared=True, scope_match_declared=False)["status"],
                         "AUTHORIZATION_BLOCKED_AS_DECLARED")

    def test_positive_declaration_no_grant(self):
        r = F(explicit_authorization_declared=True, scope_match_declared=True)
        self.assertEqual(r["status"], "AUTHORIZATION_DECLARED_NOT_GRANTED")
        self.assertEqual(r["consent_status"], "NOT_EVALUATED")
        self.assertIs(r["permission_granted"], False)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(threshold_met=1)

    def test_no_authority(self):
        r = F()
        for k in ("permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
