"""CAP-442: non-personal technical declaration regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_daily_series_separation as F


class ContractTests(unittest.TestCase):
    def test_positive(self):
        r = F(observed_status="NO_NEW_PACKET", estimated_status="FILTERED_CARRY",
              estimated_provenance=True, estimated_confidence=True, estimate_promoted=False)
        self.assertEqual(r["status"], "SEPARATE_DAILY_SERIES_DECLARED_NOT_VERIFIED")
        self.assertEqual(r["observed_status"], "NO_NEW_PACKET")

    def test_promotion_blocked(self):
        self.assertEqual(F(estimate_promoted=True)["status"], "DAILY_SERIES_DECLARATION_BLOCKED")

    def test_provenance_required(self):
        self.assertEqual(F(observed_status="DIRECT_OBSERVED", observed_provenance=False)["status"],
                         "DAILY_SERIES_DECLARATION_BLOCKED")
        self.assertEqual(F(estimated_status="MODEL_ESTIMATED", estimated_confidence=False)["status"],
                         "DAILY_SERIES_DECLARATION_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(estimated_status="MODEL_ESTIMATED")["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(F(observed_status="UNRESOLVED", estimated_status="UNRESOLVED",
                           estimate_promoted=False)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"observed_status": "MODEL_ESTIMATED"}, {"estimated_status": "NO_NEW_PACKET"},
                     {"estimated_confidence": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        for k in ("estimate_promoted", "estimate_generated", "rows_written", "source_evidence",
                  "state_mutation", "personal_state_inferred", "consent_inferred"):
            self.assertIs(F()[k], False)
