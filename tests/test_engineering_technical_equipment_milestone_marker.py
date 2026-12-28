"""CAP-458: non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_equipment_milestone_marker as F


class ContractTests(unittest.TestCase):
    def test_match(self):
        r = F(inspection_day="2030-04-10", scheduled_milestone="2030-04-10")
        self.assertIs(r["calendar_match"], True)
        self.assertIsNone(r["actual_completion"])

    def test_mismatch(self):
        self.assertEqual(F(inspection_day="2030-04-11", scheduled_milestone="2030-04-10")["status"],
                         "MILESTONE_DATE_NOT_MATCHED")

    def test_missing(self):
        self.assertEqual(F()["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(F()["calendar_match"])

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(scheduled_milestone="2030-04-31")

    def test_no_authority(self):
        r = F()
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred",
                    "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(r[key], False)
