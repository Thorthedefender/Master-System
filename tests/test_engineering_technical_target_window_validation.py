"""CAP-449: non-personal technical declaration regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_target_window_validation as F


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.valid = dict(cutoff_day="2026-01-01", target_start="2026-01-04",
                          target_end="2026-01-06", anchor_day="2026-01-03",
                          horizon_valid=True, ensemble_declared=True)

    def test_positive(self):
        r = F(**self.valid)
        self.assertEqual(r["status"], "TARGET_WINDOW_DECLARED_NOT_VERIFIED")
        self.assertEqual(r["calendar_offsets"], dict(start_days=3, end_days=5,
                                                    inclusive_window_days=3, anchor_days=2))

    def test_invalid_window_order(self):
        for field, value in (("target_end", "2026-01-02"),
                             ("cutoff_day", "2026-01-05"), ("anchor_day", "2026-01-05")):
            r = F(**{**self.valid, field: value})
            self.assertEqual(r["status"], "TARGET_WINDOW_DECLARATION_BLOCKED")
            self.assertIsNone(r["calendar_offsets"])

    def test_missing(self):
        for field in ("cutoff_day", "target_start", "target_end", "horizon_valid", "ensemble_declared"):
            self.assertEqual(F(**{**self.valid, field: None})["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(F(**{**self.valid, "anchor_day": None})["calendar_offsets"]["anchor_days"])

    def test_failed_declarations(self):
        for field in ("horizon_valid", "ensemble_declared"):
            r = F(**{**self.valid, field: False})
            self.assertIn(field, r["issues"])
            self.assertIsNone(r["calendar_offsets"])

    def test_invalid_inputs(self):
        for args in ({"target_start": "20260104"}, {"target_end": "2026-02-30"}, {"horizon_valid": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F(**self.valid)
        for k in ("forecast_generated", "model_fitted", "event_dates_assumed",
                  "source_evidence", "state_mutation", "personal_state_inferred", "consent_inferred"):
            self.assertIs(r[k], False)
