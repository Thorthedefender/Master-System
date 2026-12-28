"""CAP-363: AggregateCoherenceCheck."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_aggregate_test_declarations


class AggregateTestDeclarationTests(unittest.TestCase):
    def test_all_declared_not_validation(self):
        r = describe_aggregate_test_declarations(repeated_observations=True, cross_day_coverage=True,
            cross_context_coverage=True, independent_measurements=True, robust_under_load=True,
            alternative_explanations_excluded=True)
        self.assertEqual(r["status"], "ALL_CRITERIA_DECLARED_NOT_VALIDATED")
        self.assertIs(r["aggregate_verified"], False)

    def test_failed_criterion_not_overridden(self):
        r = describe_aggregate_test_declarations(repeated_observations=True, independent_measurements=False)
        self.assertEqual(r["status"], "DECLARED_CRITERION_UNMET")
        self.assertEqual(r["criteria"]["cross_day_coverage"], "UNKNOWN_NO_DATA")

    def test_missing(self):
        self.assertEqual(describe_aggregate_test_declarations()["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(describe_aggregate_test_declarations(repeated_observations=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            describe_aggregate_test_declarations(independent_measurements=1)

    def test_no_authority(self):
        r = describe_aggregate_test_declarations()
        for k in ("aggregate_verified", "promotion_performed", "personal_aggregate_computed",
                  "permission_granted", "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation"):
            self.assertIs(r[k], False)
