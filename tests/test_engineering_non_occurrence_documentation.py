"""CAP-369: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_non_occurrence_documentation


class ContractTests(unittest.TestCase):
    def test_all_declared_not_calibration(self):
        r = describe_engineering_non_occurrence_documentation(non_occurrence_observed=True,
            provenance_valid=True, clean_test_opportunity=True, relevant_scope=True,
            test_input_observed=True, sufficient_window=True, blocking_condition_absent=True,
            equipment_available=True, outcome_observable=True, safe_test_conditions=True)
        self.assertEqual(r["status"], "DECLARED_NON_OCCURRENCE_REVIEW_CRITERIA_MET_NOT_VERIFIED")
        self.assertEqual(len(r["criteria"]), 10)
        self.assertIsNone(r["threshold_bound"])

    def test_explicit_block_each_criterion(self):
        for key in describe_engineering_non_occurrence_documentation()["criteria"]:
            self.assertEqual(describe_engineering_non_occurrence_documentation(**{key: False})["status"],
                             "DECLARED_NON_OCCURRENCE_REVIEW_BLOCKED")

    def test_silence_or_missing_not_non_occurrence(self):
        r = describe_engineering_non_occurrence_documentation(clean_test_opportunity=True)
        self.assertEqual(r["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(r["criteria"]["non_occurrence_observed"], "UNKNOWN_NO_DATA")
        self.assertIs(r["absence_inferred_from_silence"], False)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            describe_engineering_non_occurrence_documentation(sufficient_window="yes")

    def test_no_authority(self):
        r = describe_engineering_non_occurrence_documentation()
        for k in ("anchor_created", "calibration_performed", "absence_inferred_from_silence",
                  "permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation"):
            self.assertIs(r[k], False)
