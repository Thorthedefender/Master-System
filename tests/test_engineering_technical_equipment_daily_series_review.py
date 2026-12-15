"""CAP-467: non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_equipment_daily_series_review as F


class ContractTests(unittest.TestCase):
    def test_complete(self):
        days = ("2030-01-01", "2030-01-02", "2030-01-03")
        r = F(start_day=days[0], end_day=days[-1], observed_days=days, estimated_days=days)
        self.assertEqual(r["status"], "CALENDAR_COVERAGE_MATCH_NOT_VERIFIED")

    def test_gap(self):
        r = F(start_day="2030-01-01", end_day="2030-01-03",
              observed_days=("2030-01-01", "2030-01-03"))
        self.assertEqual(r["status"], "DAILY_SERIES_REVIEW_BLOCKED")
        self.assertIn("observed_DISCONTINUITY", r["issues"])

    def test_duplicate_and_missing(self):
        self.assertIn("estimated_DUPLICATE", F(estimated_days=("2030-01-01", "2030-01-01"))["issues"])
        self.assertEqual(F()["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(start_day="2030-01-02", end_day="2030-01-01")
        with self.assertRaises(ValueError):
            F(observed_days=(None,))

    def test_no_authority(self):
        r = F()
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred",
                    "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(r[key], False)
