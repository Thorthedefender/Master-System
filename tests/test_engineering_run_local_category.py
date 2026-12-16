"""CAP-374: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_run_local_category as F


class ContractTests(unittest.TestCase):
    def test_distinct_labels_preserved(self):
        r = F(source_schema="v1", source_category="old", run_schema="v2",
              proposed_category="new", mapping_supported=True)
        self.assertEqual(r["status"], "RUN_LOCAL_MAPPING_DECLARED_NOT_VERIFIED")
        self.assertEqual(r["labels"]["source_category"], "old")
        self.assertEqual(r["labels"]["proposed_category"], "new")

    def test_mapping_blocked(self):
        self.assertEqual(F(mapping_supported=False)["status"], "DECLARED_MAPPING_BLOCKED")

    def test_missing_mapping_or_label(self):
        self.assertEqual(F(source_schema="v1", source_category="old", run_schema="v2",
                           proposed_category="new")["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(F(mapping_supported=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for value in ("", " ", False):
            with self.assertRaises(ValueError):
                F(proposed_category=value)

    def test_no_authority(self):
        r = F()
        self.assertIsNone(r["threshold_bound"])
        for k in ("source_rewritten", "category_applied", "calibration_performed",
                  "permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation"):
            self.assertIs(r[k], False)
