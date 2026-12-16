"""CAP-435: non-personal technical declaration regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_run_invalidation_matrix as F


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.valid = {"baseline_valid": True, "timeline_valid": True, "schema_valid": True, "calibration_valid": True, "gates_valid": True, "provenance_valid": True, "sample_count_valid": True, "source_immutable": True}

    def test_positive(self):
        self.assertEqual(F(**self.valid)["status"], "RUN_PREREQUISITES_DECLARED_NOT_VERIFIED")

    def test_each_blocker(self):
        for field in self.valid:
            with self.subTest(field=field):
                self.assertEqual(F(**{**self.valid, field: False})["status"], "RUN_DECLARATION_INVALID")

    def test_each_missing(self):
        for field in self.valid:
            with self.subTest(field=field):
                self.assertEqual(F(**{**self.valid, field: None})["status"], "UNKNOWN_NO_DATA")

    def test_failure_precedes_unknown(self):
        self.assertEqual(F(baseline_valid=False)["status"], "RUN_DECLARATION_INVALID")

    def test_invalid(self):
        for field in self.valid:
            with self.assertRaises(ValueError):
                F(**{field: 1})

    def test_no_authority(self):
        for k in ("test_executed", "permission_granted", "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(F(**self.valid)[k], False)
