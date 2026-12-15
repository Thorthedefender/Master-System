"""CAP-398: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_process_dependency_declarations as F


class ContractTests(unittest.TestCase):
    def test_separate(self):
        r = F(process_active=True, external_input_present=True, independent_operation=False,
              matching_test_scope=True, unresolved_test_id="fixture")
        self.assertEqual(r["status"], "PROCESS_DECLARATIONS_NOT_VERIFIED")
        self.assertEqual(r["declarations"]["independent_operation"], "DECLARED_ABSENT")

    def test_no_inference(self):
        r = F(external_input_present=False)
        self.assertEqual(r["declarations"]["independent_operation"], "UNKNOWN_NO_DATA")
        self.assertIs(r["causality_inferred"], False)

    def test_blocked(self):
        self.assertEqual(F(matching_test_scope=False)["status"], "PROCESS_SCOPE_BLOCKED")

    def test_unknown(self):
        self.assertEqual(F(process_active=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"unresolved_test_id": " "}, {"independent_operation": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for k in ("permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
