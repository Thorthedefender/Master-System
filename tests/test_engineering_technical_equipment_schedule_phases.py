"""CAP-457: non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_equipment_schedule_phases as F


class ContractTests(unittest.TestCase):
    def test_phases(self):
        args = dict(preparation_start="2030-01-10", testing_start="2030-01-15", maintenance_start="2030-01-20")
        for day, expected in (("2030-01-09", "BEFORE_PREPARATION"),
                              ("2030-01-10", "SCHEDULED_PREPARATION"),
                              ("2030-01-15", "SCHEDULED_TESTING"),
                              ("2030-01-20", "MAINTENANCE_DATE_REACHED")):
            self.assertEqual(F(inspection_day=day, **args)["status"], expected)

    def test_missing(self):
        self.assertEqual(F(inspection_day="2030-01-01")["status"], "UNKNOWN_NO_DATA")

    def test_reversed(self):
        with self.assertRaises(ValueError):
            F(preparation_start="2030-01-20", maintenance_start="2030-01-10")

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            F(preparation_start="2030-01-10", testing_start="2030-01-10")

    def test_no_authority(self):
        r = F()
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred",
                    "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(r[key], False)
