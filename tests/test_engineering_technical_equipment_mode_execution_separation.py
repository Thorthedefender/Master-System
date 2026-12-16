"""CAP-416: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_equipment_mode_execution_separation as F


class ContractTests(unittest.TestCase):
    def test_selected_not_executed(self):
        r = F(mode_selected=True, mode_execution_reported=False, matching_test_scope=True)
        self.assertEqual(r["status"], "EXECUTION_DECLARATIONS_NOT_VERIFIED")
        self.assertEqual(r["declarations"]["mode_execution_reported"], "DECLARED_ABSENT")

    def test_execution_does_not_infer_selection(self):
        r = F(mode_execution_reported=True, matching_test_scope=True)
        self.assertEqual(r["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(r["declarations"]["mode_selected"], "UNKNOWN_NO_DATA")
        self.assertIs(r["selection_inferred"], False)

    def test_blocked(self):
        self.assertEqual(F(matching_test_scope=False)["status"], "EXECUTION_SCOPE_BLOCKED")

    def test_no_command(self):
        r = F(mode_selected=True, mode_execution_reported=True, matching_test_scope=True)
        self.assertIs(r["execution_inferred"], False)
        self.assertIs(r["command_issued"], False)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(mode_execution_reported=1)

    def test_no_authority(self):
        r = F()
        for key in ("permission_granted", "personal_state_inferred", "consent_inferred",
                    "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[key], False)
