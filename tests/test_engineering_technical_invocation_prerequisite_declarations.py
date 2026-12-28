"""CAP-441: non-personal technical declaration regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_invocation_prerequisite_declarations as F


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.valid = {"request_declared": True, "dependencies_resolved": True, "seed_declared": True, "sample_count_declared": True, "input_horizon_frozen": True, "calibration_declared": True, "sandbox_isolated": True, "mode_declared": True, "diagnostics_declared": True, "source_immutable": True}

    def test_positive(self):
        self.assertEqual(F(**self.valid)["status"], "INVOCATION_PREREQUISITES_DECLARED_NOT_VERIFIED")

    def test_each_blocker(self):
        for field in self.valid:
            with self.subTest(field=field):
                r = F(**{**self.valid, field: False})
                self.assertEqual(r["status"], "INVOCATION_DECLARATION_BLOCKED")
                self.assertEqual(r["failed"], (field,))

    def test_each_missing(self):
        for field in self.valid:
            with self.subTest(field=field):
                r = F(**{**self.valid, field: None})
                self.assertEqual(r["status"], "UNKNOWN_NO_DATA")
                self.assertEqual(r["missing"], (field,))

    def test_failure_precedes_unknown(self):
        self.assertEqual(F(request_declared=False)["status"], "INVOCATION_DECLARATION_BLOCKED")

    def test_invalid(self):
        for field in self.valid:
            with self.assertRaises(ValueError):
                F(**{field: 1})

    def test_no_authority(self):
        for k in ("command_registered", "command_invoked", "test_executed", "permission_granted", "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(F(**self.valid)[k], False)
