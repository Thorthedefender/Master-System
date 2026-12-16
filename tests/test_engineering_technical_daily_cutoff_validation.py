"""CAP-443: non-personal technical declaration regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_daily_cutoff_validation as F


class ContractTests(unittest.TestCase):
    def test_positive(self):
        r = F(cutoff_day="2026-01-05", record_day="2026-01-04", available_day="2026-01-05", retrospective=False)
        self.assertTrue(r["declared_live_cutoff_eligible"])

    def test_later_availability(self):
        r = F(cutoff_day="2026-01-05", record_day="2026-01-04", available_day="2026-01-06", retrospective=False)
        self.assertEqual(r["status"], "LIVE_CUTOFF_BLOCKED")
        self.assertEqual(r["future_fields"], ("available_day",))

    def test_future_record_and_chronology(self):
        self.assertEqual(F(cutoff_day="2026-01-05", record_day="2026-01-06", retrospective=False)["status"], "LIVE_CUTOFF_BLOCKED")
        self.assertEqual(F(record_day="2026-01-06", available_day="2026-01-05")["status"], "RECORD_CHRONOLOGY_BLOCKED")

    def test_retrospective(self):
        r = F(cutoff_day="2026-01-05", record_day="2026-01-06", available_day="2026-01-06", retrospective=True)
        self.assertEqual(r["status"], "RETROSPECTIVE-SMOOTHED / NOT LIVE-CAUSAL")
        self.assertFalse(r["declared_live_cutoff_eligible"])

    def test_missing_and_invalid(self):
        self.assertEqual(F(cutoff_day="2026-01-05", retrospective=False)["status"], "UNKNOWN_NO_DATA")
        for bad in ("20260105", "2026-02-30", 20260105):
            with self.assertRaises(ValueError):
                F(cutoff_day=bad)

    def test_no_authority(self):
        for k in ("declared_live_cutoff_eligible", "forecast_generated", "record_accessed",
                  "state_mutation", "source_evidence", "personal_state_inferred"):
            self.assertIs(F()[k], False)
