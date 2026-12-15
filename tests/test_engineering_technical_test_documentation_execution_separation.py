"""CAP-407: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_test_documentation_execution_separation as F


class ContractTests(unittest.TestCase):
    def test_documentation_only(self):
        r = F(procedure_documented=True, equipment_execution_reported=False, matching_test_scope=True)
        self.assertEqual(r["status"], "SEPARATE_DECLARATIONS_NOT_VERIFIED")
        self.assertEqual(r["declarations"]["equipment_execution_reported"], "DECLARED_ABSENT")

    def test_execution_only(self):
        r = F(procedure_documented=False, equipment_execution_reported=True, matching_test_scope=True)
        self.assertEqual(r["declarations"]["procedure_documented"], "DECLARED_ABSENT")
        self.assertIs(r["documentation_inferred"], False)

    def test_unknown(self):
        r = F(procedure_documented=True, matching_test_scope=True)
        self.assertEqual(r["status"], "UNKNOWN_NO_DATA")
        self.assertIs(r["execution_inferred"], False)

    def test_blocked(self):
        self.assertEqual(F(matching_test_scope=False)["status"], "DOCUMENTATION_SCOPE_BLOCKED")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(equipment_execution_reported=1)

    def test_no_authority(self):
        r = F()
        for key in ("permission_granted", "personal_state_inferred", "consent_inferred",
                    "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[key], False)
