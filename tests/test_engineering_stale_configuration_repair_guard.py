"""CAP-480: synthetic non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_stale_configuration_repair_guard as F


class ContractTests(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(F(stale_premise_detected=True, current_configuration_checked=True, stale_operation_interrupted=True, recurrence_eliminated_claimed=False)["status"], "CONFIGURATION_REPAIR_DECLARED_NOT_VERIFIED")
        self.assertFalse(F(stale_premise_detected=True, current_configuration_checked=True, stale_operation_interrupted=True, recurrence_eliminated_claimed=False)["recurrence_eliminated"])
        self.assertEqual(F(recurrence_eliminated_claimed=True)["status"], "CONFIGURATION_REPAIR_BLOCKED")

    def test_blocked(self):
        self.assertEqual(F(stale_premise_detected=True, stale_operation_interrupted=False)["status"], "CONFIGURATION_REPAIR_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(stale_premise_detected=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(stale_premise_detected=1)

    def test_no_authority(self):
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred", "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(F()[key], False)
