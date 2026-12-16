"""CAP-400: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_report_view_separation as F


class ContractTests(unittest.TestCase):
    def test_separation(self):
        r = F(installed_configuration_report=True, current_observation_report=False,
              derived_context_report=True, matching_test_scope=True)
        self.assertEqual(r["status"], "REPORT_DECLARATIONS_NOT_VERIFIED")
        self.assertEqual(r["declarations"]["current_observation_report"], "DECLARED_ABSENT")
        self.assertIs(r["views_merged"], False)

    def test_blocked(self):
        self.assertEqual(F(matching_test_scope=False)["status"], "REPORT_SCOPE_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(matching_test_scope=True)["status"], "UNKNOWN_NO_DATA")

    def test_no_derivation(self):
        r = F(derived_context_report=True)
        self.assertIs(r["context_derived"], False)
        self.assertIs(r["configuration_changed"], False)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(installed_configuration_report=1)

    def test_no_authority(self):
        for value in ("permission_granted", "personal_state_inferred", "consent_inferred",
                      "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(F()[value], False)
