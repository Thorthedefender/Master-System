"""CAP-478: synthetic non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_sparse_log_coverage_guard as F


class ContractTests(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(F(logged_records=2, coverage_complete=False, volume_claim_from_log=False)["status"], "PARTIAL_LOG_COVERAGE")
        r = F(logged_records=0, coverage_complete=False, volume_claim_from_log=False)
        self.assertIsNone(r["actual_event_count"])
        self.assertFalse(r["event_volume_inferred"])

    def test_blocked(self):
        self.assertEqual(F(logged_records=0, coverage_complete=False, volume_claim_from_log=True)["status"], "LOG_VOLUME_CLAIM_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(logged_records=0)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(logged_records=True)

    def test_no_authority(self):
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred", "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(F()[key], False)
