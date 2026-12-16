"""CAP-368: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_occurrence_documentation


class ContractTests(unittest.TestCase):
    def test_complete_declarations_not_calibration(self):
        r = describe_engineering_occurrence_documentation(occurrence_observed=True,
            provenance_valid=True, pre_event_context_valid=True, matching_test_scope=True,
            blocking_condition_absent=True)
        self.assertEqual(r["status"], "DECLARED_OCCURRENCE_REVIEW_CRITERIA_MET_NOT_VERIFIED")
        self.assertIsNone(r["threshold_bound"])

    def test_explicit_block(self):
        for key in ("occurrence_observed", "provenance_valid", "pre_event_context_valid",
                    "matching_test_scope", "blocking_condition_absent"):
            self.assertEqual(describe_engineering_occurrence_documentation(**{key: False})["status"],
                             "DECLARED_OCCURRENCE_REVIEW_BLOCKED")

    def test_unknown_not_promoted(self):
        self.assertEqual(describe_engineering_occurrence_documentation(occurrence_observed=True)["status"],
                         "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            describe_engineering_occurrence_documentation(provenance_valid=1)

    def test_no_authority(self):
        r = describe_engineering_occurrence_documentation()
        for k in ("anchor_created", "calibration_performed", "permission_granted",
                  "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation"):
            self.assertIs(r[k], False)
