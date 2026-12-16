"""CAP-446: non-personal technical declaration regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_daily_continuity_assertions as F


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.valid = dict(start_day="2026-01-01", end_day="2026-01-03",
                          row_days=("2026-01-01", "2026-01-02", "2026-01-03"),
                          numeric_complete=True, provenance_complete=True, cutoff_valid=True)

    def test_positive(self):
        r = F(**self.valid)
        self.assertEqual(r["status"], "DAILY_CONTINUITY_DECLARED_NOT_VERIFIED")
        self.assertEqual(r["expected_rows"], 3)

    def test_missing_duplicate_order(self):
        for rows in (("2026-01-01", "2026-01-03"), ("2026-01-01", "2026-01-01", "2026-01-03"),
                     ("2026-01-03", "2026-01-02", "2026-01-01")):
            self.assertEqual(F(**{**self.valid, "row_days": rows})["status"], "DAILY_LEDGER_ERROR")

    def test_assertion_failure(self):
        for k in ("numeric_complete", "provenance_complete", "cutoff_valid"):
            self.assertIn(k, F(**{**self.valid, k: False})["issues"])

    def test_missing(self):
        self.assertEqual(F()["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(F(**{**self.valid, "cutoff_valid": None})["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"start_day": "20260101"}, {"row_days": ["2026-01-01"]}, {"end_day": "2026-02-30"}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F(**self.valid)
        for k in ("forecast_generated", "rows_written", "source_evidence", "state_mutation"):
            self.assertIs(r[k], False)
