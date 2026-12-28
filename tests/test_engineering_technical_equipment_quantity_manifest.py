"""CAP-469: non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_equipment_quantity_manifest as F


class ContractTests(unittest.TestCase):
    def test_complete(self):
        r = F(source_readings="FIXED", safety_limits="FIXED", instrument_tolerance="SAMPLED",
              test_load_uncertainty="FIXED")
        self.assertEqual(r["status"], "QUANTITY_MANIFEST_DECLARED_NOT_VERIFIED")

    def test_blocked(self):
        r = F(source_readings="SAMPLED", safety_limits="SAMPLED")
        self.assertEqual(r["status"], "QUANTITY_MANIFEST_BLOCKED")
        self.assertEqual(r["blocked"], ("source_readings", "safety_limits"))

    def test_missing(self):
        self.assertEqual(F(source_readings="FIXED")["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(instrument_tolerance="random")

    def test_no_authority(self):
        r = F()
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred",
                    "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(r[key], False)
