"""CAP-456: non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_equipment_schedule_fraction as F


class ContractTests(unittest.TestCase):
    def test_fraction(self):
        args = dict(prep_start="2030-01-10", maintenance_day="2030-01-20", enabled=True)
        for day, fraction in (("2030-01-09", 0.0), ("2030-01-15", 0.5), ("2030-01-21", 1.0)):
            r = F(inspection_day=day, **args)
            self.assertEqual(r["calendar_fraction"], fraction)
            self.assertIsNone(r["actual_completion"])

    def test_disabled(self):
        self.assertEqual(F(enabled=False)["status"], "SCHEDULE_FRACTION_DISABLED")
        self.assertIsNone(F(enabled=False)["calendar_fraction"])

    def test_missing(self):
        self.assertEqual(F(enabled=True)["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(F()["calendar_fraction"])

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(enabled=1)
        with self.assertRaises(ValueError):
            F(prep_start="2030-01-10", maintenance_day="2030-01-10")

    def test_no_authority(self):
        r = F()
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred",
                    "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(r[key], False)
