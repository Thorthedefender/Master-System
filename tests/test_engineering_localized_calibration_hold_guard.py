"""CAP-482: synthetic non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_localized_calibration_hold_guard as F


class ContractTests(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(F(local_correction_declared=True, aggregate_decrease_requested=False, broader_evidence_declared=False)["status"], "CALIBRATION_HOLD_DECLARED")
        r = F(local_correction_declared=True, aggregate_decrease_requested=True, broader_evidence_declared=True)
        self.assertEqual(r["status"], "INDEPENDENT_CALIBRATION_REVIEW_REQUIRED")
        self.assertFalse(r["calibration_changed"])
        self.assertFalse(r["local_restriction_overridden"])

    def test_blocked(self):
        self.assertEqual(F(local_correction_declared=True, aggregate_decrease_requested=True, broader_evidence_declared=False)["status"], "AGGREGATE_CHANGE_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(local_correction_declared=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(aggregate_decrease_requested=1)

    def test_no_authority(self):
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred", "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(F()[key], False)
