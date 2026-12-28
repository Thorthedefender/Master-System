"""CAP-447: non-personal technical declaration regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_instrument_daily_derivatives as F


class ContractTests(unittest.TestCase):
    def test_motion(self):
        rows = F(samples=(("2026-01-01", 10), ("2026-01-02", 12), ("2026-01-03", 15)))["rows"]
        self.assertEqual(rows[0]["reference_delta"], 0)
        self.assertIsNone(rows[0]["velocity"])
        self.assertIsNone(rows[1]["acceleration"])
        self.assertEqual(rows[2]["reference_delta"], 5)
        self.assertEqual(rows[2]["velocity"], 3)
        self.assertEqual(rows[2]["acceleration"], 1)

    def test_gap(self):
        rows = F(samples=(("2026-01-01", 10), ("2026-01-03", 15), ("2026-01-04", 16)))["rows"]
        self.assertIsNone(rows[1]["daily_delta"])
        self.assertIsNone(rows[2]["acceleration"])

    def test_missing(self):
        rows = F(samples=(("2026-01-01", 10), ("2026-01-02", None), ("2026-01-03", 12)))["rows"]
        self.assertIsNone(rows[2]["velocity"])
        self.assertEqual(F()["status"], "UNKNOWN_NO_DATA")

    def test_zero(self):
        rows = F(samples=(("2026-01-01", 0), ("2026-01-02", 0)))["rows"]
        self.assertEqual(rows[1]["velocity"], 0)

    def test_invalid(self):
        for samples in ((("2026-01-01", True),), (("2026-01-01", float("inf")),),
                        (("2026-01-02", 1), ("2026-01-01", 2))):
            with self.assertRaises(ValueError):
                F(samples=samples)

    def test_no_authority(self):
        for k in ("forecast_generated", "source_evidence", "state_mutation", "personal_state_inferred"):
            self.assertIs(F()[k], False)
