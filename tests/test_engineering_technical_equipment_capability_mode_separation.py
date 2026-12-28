"""CAP-413: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_equipment_capability_mode_separation as F


class ContractTests(unittest.TestCase):
    def test_supported_not_selected(self):
        r = F(mode_supported=True, mode_selected=False, matching_test_scope=True)
        self.assertEqual(r["status"], "MODE_DECLARATIONS_NOT_VERIFIED")
        self.assertEqual(r["declarations"]["mode_selected"], "DECLARED_ABSENT")
        self.assertIs(r["mode_activated"], False)

    def test_inconsistent(self):
        r = F(mode_supported=False, mode_selected=True, matching_test_scope=True)
        self.assertEqual(r["status"], "MODE_DECLARATIONS_INCONSISTENT")
        self.assertIs(r["mode_selection_inferred"], False)

    def test_blocked(self):
        self.assertEqual(F(matching_test_scope=False)["status"], "MODE_SCOPE_BLOCKED")

    def test_missing(self):
        r = F(mode_supported=True, matching_test_scope=True)
        self.assertEqual(r["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(r["declarations"]["mode_selected"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(mode_selected=1)

    def test_no_authority(self):
        r = F()
        for key in ("permission_granted", "personal_state_inferred", "consent_inferred",
                    "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[key], False)
