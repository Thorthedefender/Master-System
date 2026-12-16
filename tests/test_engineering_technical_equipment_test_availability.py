"""CAP-459: non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_equipment_test_availability as F


class ContractTests(unittest.TestCase):
    def test_available(self):
        r = F(equipment_available=True, test_bench_available=True)
        self.assertEqual(r["status"], "TEST_RESOURCES_DECLARED_NOT_VERIFIED")
        self.assertFalse(r["test_authorized"])

    def test_unavailable(self):
        r = F(equipment_available=False)
        self.assertEqual(r["status"], "TEST_RESOURCE_UNAVAILABLE")
        self.assertIsNone(r["test_result"])
        self.assertFalse(r["test_failure_inferred"])

    def test_missing(self):
        self.assertEqual(F(equipment_available=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(test_bench_available=1)

    def test_no_authority(self):
        r = F()
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred",
                    "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(r[key], False)
