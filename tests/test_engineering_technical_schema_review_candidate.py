"""CAP-390: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_schema_review_candidate as F


class ContractTests(unittest.TestCase):
    def test_candidate(self):
        r = F(current_version="v1", repeated_conflict=True, conflict_record_id="fixture")
        self.assertEqual(r["status"], "TECHNICAL_SCHEMA_REVIEW_CANDIDATE")
        self.assertEqual(r["current_version"], "v1")
        self.assertIs(r["schema_rewritten"], False)

    def test_missing_record(self):
        self.assertEqual(F(current_version="v1", repeated_conflict=True)["status"],
                         "REVIEW_REQUIRED_RECORD_UNRESOLVED")

    def test_no_conflict(self):
        self.assertEqual(F(current_version="v1", repeated_conflict=False)["status"],
                         "NO_REPEATED_CONFLICT_DECLARED")

    def test_unknown(self):
        self.assertEqual(F(repeated_conflict=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"current_version": " "}, {"conflict_record_id": ""}, {"repeated_conflict": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for k in ("permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
