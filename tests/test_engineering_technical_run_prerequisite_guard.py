"""CAP-393: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_run_prerequisite_guard as F


class ContractTests(unittest.TestCase):
    def test_positive_declarations(self):
        r = F(calibration_complete=True, minimum_confidence_met=True, minimum_provenance_met=True)
        self.assertEqual(r["status"], "PREREQUISITES_DECLARED_NOT_VERIFIED")
        self.assertIs(r["run_authorized"], False)
        self.assertIs(r["run_validated"], False)

    def test_each_failure(self):
        for field in ("calibration_complete", "minimum_confidence_met", "minimum_provenance_met"):
            self.assertEqual(F(**{field: False})["status"], "RUN_PREREQUISITE_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(calibration_complete=True, minimum_confidence_met=True)["status"],
                         "UNKNOWN_NO_DATA")

    def test_failure_precedence(self):
        self.assertEqual(F(minimum_provenance_met=False)["status"], "RUN_PREREQUISITE_BLOCKED")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(minimum_confidence_met=1)

    def test_no_authority(self):
        r = F()
        for k in ("permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
