"""CAP-372: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_context_compatibility as F


class ContractTests(unittest.TestCase):
    def test_matching(self):
        a = ("bench", "idle", "V", "v1")
        self.assertEqual(F(left=a, right=a)["status"], "DECLARED_CONTEXT_LABELS_MATCH_NOT_VERIFIED")

    def test_mismatch(self):
        a = ("bench", "idle", "V", "v1")
        r = F(left=a, right=("bench", "load", "V", "v2"))
        self.assertEqual(r["differences"], ["operating_mode", "configuration_version"])
        self.assertEqual(r["status"], "DECLARED_CONTEXTS_DIFFER")

    def test_missing(self):
        self.assertEqual(F()["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(F(left=("bench", None, "V", "v1"),
                           right=("bench", "idle", "V", "v1"))["missing"], ["operating_mode"])

    def test_invalid(self):
        for value in (("bench",), ["bench", "idle", "V", "v1"], ("", "idle", "V", "v1")):
            with self.assertRaises(ValueError):
                F(left=value)

    def test_no_authority(self):
        r = F()
        self.assertIsNone(r["threshold_bound"])
        for k in ("pooling_performed", "calibration_performed", "permission_granted",
                  "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation"):
            self.assertIs(r[k], False)
