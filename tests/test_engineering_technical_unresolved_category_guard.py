"""CAP-399: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_unresolved_category_guard as F


class ContractTests(unittest.TestCase):
    def test_descriptive_preserved(self):
        r = F(descriptive_category="fixture-a", comparison_label="fixture-b")
        self.assertEqual(r["status"], "UNRESOLVED_PENDING_CALIBRATION")
        self.assertEqual(r["comparison_label"], "fixture-b")
        self.assertIsNone(r["canonical_category"])

    def test_blocked(self):
        self.assertEqual(F(mapping_reviewed=False)["status"], "MAPPING_REVIEW_BLOCKED")

    def test_review_not_application(self):
        r = F(descriptive_category="a", proposed_mapping="b", mapping_reviewed=True)
        self.assertEqual(r["status"], "MAPPING_DECLARED_NOT_APPLIED")
        self.assertIs(r["mapping_applied"], False)
        self.assertIsNone(r["canonical_category"])

    def test_missing(self):
        self.assertEqual(F(mapping_reviewed=True)["status"], "UNRESOLVED_PENDING_CALIBRATION")

    def test_invalid(self):
        for args in ({"comparison_label": " "}, {"mapping_reviewed": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for k in ("permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
