"""CAP-389: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_schema_stability as F


class ContractTests(unittest.TestCase):
    def test_measurement_separate(self):
        r = F(baseline_definition="schema-a", candidate_definition="schema-a",
              measurement_changed=True, repeated_conflict=False)
        self.assertEqual(r["status"], "DEFINITION_UNCHANGED_AS_DECLARED")
        self.assertIs(r["measurement_updated"], False)

    def test_definition_change(self):
        self.assertEqual(F(baseline_definition="a", candidate_definition="b")["status"],
                         "SEPARATE_SCHEMA_REVIEW_REQUIRED")

    def test_conflict(self):
        self.assertEqual(F(repeated_conflict=True)["status"], "SEPARATE_SCHEMA_REVIEW_REQUIRED")

    def test_unknown(self):
        self.assertEqual(F(baseline_definition="a")["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"baseline_definition": " "}, {"measurement_changed": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for k in ("permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
