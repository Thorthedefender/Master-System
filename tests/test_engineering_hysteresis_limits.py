"""CAP-376: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_hysteresis_limits as F


class ContractTests(unittest.TestCase):
    def test_distinct(self):
        r = F(startup=8, maintenance=4, restart=7, higher_load=12, matching_unit_and_config=True)
        self.assertEqual(r["status"], "SEPARATE_LIMITS_DECLARED_NOT_VERIFIED")
        self.assertEqual(r["limits"], {"startup": 8, "maintenance": 4, "restart": 7, "higher_load": 12})

    def test_no_fill(self):
        r = F(startup=8, matching_unit_and_config=True)
        self.assertIsNone(r["limits"]["maintenance"])
        self.assertEqual(r["status"], "UNKNOWN_NO_DATA")

    def test_scope(self):
        self.assertEqual(F(matching_unit_and_config=False)["status"], "DECLARED_INCOMPARABLE_SCOPE")

    def test_invalid(self):
        for value in (-1, True, "8"):
            with self.assertRaises(ValueError):
                F(startup=value)

    def test_no_authority(self):
        r = F()
        for k in ("limits_derived", "ratchet_updated", "calibration_performed",
                  "permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation"):
            self.assertIs(r[k], False)
