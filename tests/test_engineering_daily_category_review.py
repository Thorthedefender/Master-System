"""CAP-378: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_daily_category_review as F


class ContractTests(unittest.TestCase):
    def test_complete_declarations(self):
        r = F(original_category="old", proposed_category="new", same_day=True,
              run_schema_validated=True, mapping_supported=True)
        self.assertEqual(r["status"], "DECLARED_DAILY_REVIEW_CRITERIA_MET_NOT_VERIFIED")
        self.assertEqual((r["original_category"], r["proposed_category"]), ("old", "new"))

    def test_each_block(self):
        for key in ("same_day", "run_schema_validated", "mapping_supported"):
            self.assertEqual(F(**{key: False})["status"], "DECLARED_REVIEW_BLOCKED")

    def test_no_fabricated_label(self):
        r = F(original_category="old", same_day=True, run_schema_validated=True, mapping_supported=True)
        self.assertEqual(r["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(r["proposed_category"])

    def test_invalid(self):
        for value in ("", " ", False):
            with self.assertRaises(ValueError):
                F(proposed_category=value)

    def test_no_authority(self):
        r = F()
        for k in ("category_applied", "source_rewritten", "calibration_performed",
                  "permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation"):
            self.assertIs(r[k], False)
