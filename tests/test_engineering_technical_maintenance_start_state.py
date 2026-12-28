"""CAP-455: non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_maintenance_start_state as F


class ContractTests(unittest.TestCase):
    def test_boundaries(self):
        args = dict(prep_start="2030-01-10", maintenance_day="2030-01-20")
        for day, status in (("2030-01-09", "BEFORE_PREPARATION"),
                            ("2030-01-10", "PREPARATION_WINDOW"),
                            ("2030-01-19", "PREPARATION_WINDOW"),
                            ("2030-01-20", "MAINTENANCE_DATE_REACHED")):
            self.assertEqual(F(inspection_day=day, **args)["status"], status)

    def test_missing(self):
        self.assertEqual(F(prep_start="2030-01-10")["status"], "UNKNOWN_NO_DATA")

    def test_invalid_order(self):
        with self.assertRaises(ValueError):
            F(prep_start="2030-01-20", maintenance_day="2030-01-10")

    def test_invalid_date(self):
        for value in ("20300110", "2030-02-30", True):
            with self.assertRaises(ValueError):
                F(inspection_day=value)

    def test_no_authority(self):
        r = F()
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred",
                    "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(r[key], False)
