"""CAP-388: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_independent_backcheck as F


class ContractTests(unittest.TestCase):
    def test_declared(self):
        r = F(output_id="output", validation_id="review", independent_record=True,
              review_passed=True)
        self.assertEqual(r["status"], "BACKCHECK_DECLARED_NOT_VERIFIED")
        self.assertIs(r["validation_performed"], False)

    def test_self_check(self):
        self.assertEqual(F(output_id="same", validation_id="same")["status"],
                         "BACKCHECK_BLOCKED")

    def test_blocked(self):
        for args in ({"independent_record": False}, {"review_passed": False}):
            self.assertEqual(F(**args)["status"], "BACKCHECK_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(output_id="out", review_passed=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"validation_id": " "}, {"independent_record": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for k in ("permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
