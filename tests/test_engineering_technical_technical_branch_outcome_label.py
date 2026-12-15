"""CAP-418: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_branch_outcome_label as F


class ContractTests(unittest.TestCase):
    def test_declared(self):
        for label in ("REJECTED", "REDIRECTED", "ACKNOWLEDGED", "CONTINUED", "RESTARTED", "STOPPED"):
            r = F(outcome_label=label, matching_test_scope=True)
            self.assertEqual(r["status"], "OUTCOME_LABEL_NOT_VERIFIED")
            self.assertEqual(r["outcome_label"], label)

    def test_execution_requires_declaration(self):
        r = F(outcome_label="EXECUTION_REPORTED", matching_test_scope=True)
        self.assertEqual(r["status"], "OUTCOME_AUTHORIZATION_UNRESOLVED")
        r = F(outcome_label="EXECUTION_REPORTED", matching_test_scope=True, test_authorization_reported=True)
        self.assertEqual(r["status"], "OUTCOME_LABEL_NOT_VERIFIED")
        self.assertIs(r["branch_executed"], False)
        self.assertIs(r["branch_simulated"], False)

    def test_blocked(self):
        self.assertEqual(F(test_authorization_reported=False)["status"], "OUTCOME_SCOPE_BLOCKED")
        self.assertEqual(F(matching_test_scope=False)["status"], "OUTCOME_SCOPE_BLOCKED")

    def test_unknown(self):
        self.assertEqual(F()["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(F(outcome_label="UNRESOLVED", matching_test_scope=True)["status"], "OUTCOME_UNRESOLVED")

    def test_invalid(self):
        for args in ({"outcome_label": "EXECUTE"}, {"test_authorization_reported": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for key in ("permission_granted", "personal_state_inferred", "consent_inferred",
                    "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[key], False)
