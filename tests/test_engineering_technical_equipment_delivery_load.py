"""CAP-461: non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_equipment_delivery_load as F


class ContractTests(unittest.TestCase):
    def test_declared(self):
        r = F(transport_load=True, installation_load=False, commissioning_load=True)
        self.assertEqual(r["status"], "DELIVERY_LOAD_DECLARED_NOT_VERIFIED")
        self.assertEqual(r["declarations"]["installation_load"], "DECLARED_ABSENT")
        self.assertIsNone(r["operating_reliability"])

    def test_absent(self):
        r = F(transport_load=False, installation_load=False, commissioning_load=False)
        self.assertIsNone(r["ready_for_operation"])

    def test_missing(self):
        self.assertEqual(F(transport_load=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(transport_load="high")

    def test_no_authority(self):
        r = F()
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred",
                    "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(r[key], False)
