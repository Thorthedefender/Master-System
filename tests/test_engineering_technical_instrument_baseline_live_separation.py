"""CAP-448: non-personal technical declaration regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_instrument_baseline_live_separation as F


class ContractTests(unittest.TestCase):
    def test_independent_motion(self):
        r = F(baseline_samples=(("2026-01-01", 10), ("2026-01-02", 10)),
              live_samples=(("2026-01-01", 12), ("2026-01-02", 15)))
        self.assertEqual(r["baseline_rows"][1]["velocity"], 0)
        self.assertEqual(r["live_rows"][1]["velocity"], 3)
        self.assertEqual(r["excursions"][1], ("2026-01-02", 5))

    def test_missing_baseline_day(self):
        r = F(baseline_samples=(("2026-01-01", 10),), live_samples=(("2026-01-02", 15),))
        self.assertEqual(r["excursions"], (("2026-01-02", None),))

    def test_missing_value(self):
        r = F(baseline_samples=(("2026-01-01", None),), live_samples=(("2026-01-01", 15),))
        self.assertIsNone(r["excursions"][0][1])

    def test_missing_series(self):
        r = F(live_samples=(("2026-01-01", 15),))
        self.assertEqual(r["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(r["baseline_rows"], ())

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(baseline_samples=(("2026-01-01", True),))

    def test_no_authority(self):
        for k in ("baseline_inferred", "forecast_generated", "state_mutation", "source_evidence", "personal_state_inferred"):
            self.assertIs(F()[k], False)
