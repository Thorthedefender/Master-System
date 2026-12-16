"""CAP-465: non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_equipment_calibration_log_review as F


class ContractTests(unittest.TestCase):
    def test_complete(self):
        r = F(run_version_recorded=True, cutoff_recorded=True, original_record_retained=True,
              later_evaluation_separate=True)
        self.assertEqual(r["status"], "CALIBRATION_LOG_DECLARED_NOT_VERIFIED")
        self.assertFalse(r["record_persisted"])

    def test_incomplete(self):
        self.assertEqual(F(original_record_retained=False)["status"], "CALIBRATION_LOG_REVIEW_INCOMPLETE")

    def test_missing(self):
        self.assertEqual(F(cutoff_recorded=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(later_evaluation_separate=1)

    def test_no_authority(self):
        r = F()
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred",
                    "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(r[key], False)
