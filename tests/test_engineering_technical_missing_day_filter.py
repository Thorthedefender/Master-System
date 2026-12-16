"""CAP-445: non-personal technical declaration regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_missing_day_filter as F


class ContractTests(unittest.TestCase):
    def test_present(self):
        self.assertEqual(F(packet_present=True)["status"], "PACKET_PRESENT_NOT_VERIFIED")

    def test_filtered_carry(self):
        r = F(packet_present=False, prior_row_available=True, causal_filter_declared=True,
              estimate_labeled=True, zero_assumed=False)
        self.assertEqual(r["status"], "FILTERED_CARRY_DECLARED_NOT_VERIFIED")

    def test_missing_not_zero(self):
        self.assertEqual(F(packet_present=False, zero_assumed=True)["status"], "MISSING_DAY_DECLARATION_BLOCKED")
        self.assertEqual(F(packet_present=False, estimate_labeled=False)["status"], "MISSING_DAY_DECLARATION_BLOCKED")

    def test_unresolved(self):
        self.assertEqual(F(packet_present=False)["status"], "MISSING_DAY_UNRESOLVED")
        self.assertEqual(F()["status"], "UNKNOWN_NO_DATA")
        self.assertTrue(F(packet_present=False)["row_required"])

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(packet_present=1)

    def test_no_authority(self):
        for k in ("zero_imputed", "estimate_generated", "rows_written", "source_evidence", "state_mutation"):
            self.assertIs(F()[k], False)
