"""CAP-415: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_equipment_mode_authorization_separation as F


class ContractTests(unittest.TestCase):
    def test_selection_only(self):
        r = F(mode_selected=True, matching_test_scope=True)
        self.assertEqual(r["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(r["declarations"]["test_authorization_reported"], "UNKNOWN_NO_DATA")
        self.assertIs(r["authorization_inferred"], False)

    def test_denied(self):
        r = F(mode_selected=True, test_authorization_reported=False, matching_test_scope=True)
        self.assertEqual(r["status"], "AUTHORIZATION_SCOPE_BLOCKED")

    def test_declared(self):
        r = F(mode_selected=False, test_authorization_reported=True, matching_test_scope=True)
        self.assertEqual(r["status"], "AUTHORIZATION_DECLARATIONS_NOT_VERIFIED")
        self.assertIs(r["authorization_issued"], False)

    def test_scope(self):
        self.assertEqual(F(matching_test_scope=False)["status"], "AUTHORIZATION_SCOPE_BLOCKED")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(test_authorization_reported=1)

    def test_no_authority(self):
        r = F()
        for key in ("permission_granted", "personal_state_inferred", "consent_inferred",
                    "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[key], False)
