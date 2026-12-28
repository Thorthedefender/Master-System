"""CAP-375: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_limit_order as F


class ContractTests(unittest.TestCase):
    def test_order_and_equal(self):
        self.assertEqual(F(limits=(1, 1, 3), comparable_scope=True)["status"],
                         "DECLARED_NONDECREASING_NOT_VERIFIED")

    def test_inversion_preserved(self):
        r = F(limits=(3, 2, None, 1), comparable_scope=True)
        self.assertEqual(r["inversions"], [(0, 1)])
        self.assertEqual(r["limits"], (3, 2, None, 1))
        self.assertEqual(r["status"], "DECLARED_ORDER_VIOLATION")

    def test_unknown_or_incomparable(self):
        self.assertEqual(F(limits=(1, None, 3), comparable_scope=True)["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(F(limits=(3, 1), comparable_scope=False)["status"], "DECLARED_INCOMPARABLE_SCOPE")
        self.assertEqual(F(limits=(1, 2))["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for value in ([1, 2], (True, 2), (-1, 2), (1.5, 2)):
            with self.assertRaises(ValueError):
                F(limits=value)

    def test_no_authority(self):
        r = F()
        for k in ("monotonicity_correction_applied", "calibration_performed",
                  "permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation"):
            self.assertIs(r[k], False)
