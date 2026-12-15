"""CAP-412: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_equipment_transient_setpoint_separation as F


class ContractTests(unittest.TestCase):
    def test_divergent(self):
        r = F(transient_reading=90, configured_setpoint=10,
              matching_units=True, matching_test_scope=True)
        self.assertEqual(r["status"], "READINGS_DECLARED_NOT_VERIFIED")
        self.assertEqual(r["transient_reading"], 90)
        self.assertEqual(r["configured_setpoint"], 10)
        self.assertIs(r["setpoint_changed"], False)

    def test_zero(self):
        r = F(transient_reading=0, configured_setpoint=0, matching_units=True, matching_test_scope=True)
        self.assertEqual(r["status"], "READINGS_DECLARED_NOT_VERIFIED")
        self.assertIs(r["safety_clearance_granted"], False)

    def test_blocked(self):
        for args in ({"matching_units": False}, {"matching_test_scope": False}):
            self.assertEqual(F(**args)["status"], "READING_SCOPE_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(transient_reading=5, matching_test_scope=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"transient_reading": True}, {"configured_setpoint": -1}, {"matching_units": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for key in ("permission_granted", "personal_state_inferred", "consent_inferred",
                    "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[key], False)
