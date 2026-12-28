"""CAP-414: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_equipment_mode_installation_separation as F


class ContractTests(unittest.TestCase):
    def test_temporary_only(self):
        r = F(temporary_test_mode_selected=True, permanent_configuration_reported=False,
              matching_test_scope=True)
        self.assertEqual(r["status"], "INSTALLATION_DECLARATIONS_NOT_VERIFIED")
        self.assertEqual(r["declarations"]["permanent_configuration_reported"], "DECLARED_ABSENT")
        self.assertIs(r["installation_inferred"], False)

    def test_permanent_only(self):
        r = F(temporary_test_mode_selected=False, permanent_configuration_reported=True,
              matching_test_scope=True)
        self.assertEqual(r["status"], "INSTALLATION_DECLARATIONS_NOT_VERIFIED")
        self.assertIs(r["configuration_changed"], False)

    def test_blocked(self):
        self.assertEqual(F(matching_test_scope=False)["status"], "INSTALLATION_SCOPE_BLOCKED")

    def test_missing(self):
        r = F(temporary_test_mode_selected=True, matching_test_scope=True)
        self.assertEqual(r["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(r["declarations"]["permanent_configuration_reported"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(permanent_configuration_reported=1)

    def test_no_authority(self):
        r = F()
        for key in ("permission_granted", "personal_state_inferred", "consent_inferred",
                    "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[key], False)
