"""CAP-474: synthetic non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_equipment_calibration_history_mode as F


class ContractTests(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(F(write_mode="APPEND", prior_receipts_preserved=True, new_receipt_unique=True)["status"], "HISTORY_MODE_DECLARED_NOT_VERIFIED")
        self.assertFalse(F(write_mode="APPEND", prior_receipts_preserved=True, new_receipt_unique=True)["write_executed"])

    def test_blocked(self):
        self.assertEqual(F(write_mode="REPLACE")["status"], "HISTORY_MODE_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(write_mode="APPEND")["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(write_mode="EDIT")

    def test_no_authority(self):
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred", "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(F()[key], False)
