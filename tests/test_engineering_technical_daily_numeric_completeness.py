"""CAP-444: non-personal technical declaration regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_daily_numeric_completeness as F


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.fields = ("temperature", "pressure", "daily_delta")

    def test_positive(self):
        r = F(required_fields=self.fields, numeric_values={"temperature": 0, "pressure": 2.5, "daily_delta": -1})
        self.assertEqual(r["status"], "REQUIRED_NUMERICS_PRESENT_NOT_VERIFIED")
        self.assertEqual(r["missing_fields"], ())
        self.assertEqual(r["invalid_fields"], ())

    def test_missing(self):
        r = F(required_fields=self.fields, numeric_values={"temperature": 0, "pressure": None})
        self.assertEqual(r["status"], "NUMERIC_COMPLETENESS_ERROR")
        self.assertEqual(r["missing_fields"], ("pressure", "daily_delta"))

    def test_invalid_values(self):
        for bad in (True, "2", float("nan"), float("inf"), -float("inf")):
            with self.subTest(bad=bad):
                r = F(required_fields=self.fields, numeric_values={"temperature": bad, "pressure": 1})
                self.assertEqual(r["status"], "NUMERIC_COMPLETENESS_ERROR")
                self.assertEqual(r["invalid_fields"], ("temperature",))
                self.assertEqual(r["missing_fields"], ("daily_delta",))

    def test_unknown(self):
        self.assertEqual(F(required_fields=self.fields)["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(F(numeric_values={})["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(F(required_fields=self.fields, numeric_values={})["missing_fields"], self.fields)

    def test_invalid_schema(self):
        for fields in ((), ("temperature", "temperature"), ("",), (" temperature",), ["temperature"], (1,)):
            with self.subTest(fields=fields):
                with self.assertRaises(ValueError):
                    F(required_fields=fields)
        with self.assertRaises(ValueError):
            F(numeric_values={1: 2})

    def test_no_authority(self):
        for k in ("values_invented", "categories_coerced", "estimates_generated", "rows_written",
                  "state_mutation", "source_evidence", "personal_state_inferred", "consent_inferred"):
            self.assertIs(F()[k], False)
