"""CAP-379: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_estimate_provenance as F


class ContractTests(unittest.TestCase):
    def test_separate_fields(self):
        r = F(estimate=12, confidence_label="LOW", provenance_id="test-fixture",
              provenance_valid=True)
        self.assertEqual(r["status"], "ESTIMATE_AND_CONFIDENCE_DECLARED_NOT_VERIFIED")
        self.assertEqual((r["estimate"], r["confidence_label"]), (12, "LOW"))

    def test_missing_not_inferred(self):
        r = F(estimate=12, provenance_id="test-fixture", provenance_valid=True)
        self.assertEqual(r["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(r["confidence_label"])

    def test_blocked(self):
        self.assertEqual(F(provenance_valid=False)["status"], "DECLARED_PROVENANCE_BLOCKED")

    def test_invalid(self):
        for args in ({"estimate": True}, {"estimate": -1}, {"confidence_label": "CERTAIN"},
                     {"provenance_id": " "}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for k in ("confidence_computed", "probability_inferred", "calibration_performed",
                  "persisted", "permission_granted", "personal_state_inferred",
                  "consent_inferred", "source_evidence", "state_mutation"):
            self.assertIs(r[k], False)
