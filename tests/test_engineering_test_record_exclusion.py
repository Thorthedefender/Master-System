"""CAP-371: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_test_record_exclusion as F


class ContractTests(unittest.TestCase):
    def test_complete_not_verified(self):
        r = F(provenance_valid=True, directly_observed=True, matching_test_scope=True,
              test_authorized=True, safe_test_conditions=True, blocking_gate_absent=True)
        self.assertEqual(r["status"], "DECLARED_REVIEW_CRITERIA_MET_NOT_VERIFIED")

    def test_each_invalid_excluded(self):
        for key in F()["criteria"]:
            r = F(**{key: False})
            self.assertEqual(r["status"], "DECLARED_RECORD_EXCLUDED")
            self.assertEqual(r["exclusion_reasons"], [key])

    def test_missing(self):
        self.assertEqual(F(provenance_valid=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid_type(self):
        with self.assertRaises(ValueError):
            F(test_authorized="yes")

    def test_no_authority(self):
        r = F(test_authorized=True)
        for k in ("anchor_created", "calibration_performed", "permission_granted",
                  "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation"):
            self.assertIs(r[k], False)
