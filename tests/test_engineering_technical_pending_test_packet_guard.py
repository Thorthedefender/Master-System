"""CAP-405: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_pending_test_packet_guard as F


class ContractTests(unittest.TestCase):
    def test_pending(self):
        for receipt in (None, False, True):
            r = F(packet_status="PENDING", receipt_confirmed=receipt, matching_test_scope=True)
            self.assertEqual(r["status"], "PENDING_NOT_PROMOTED")
            self.assertEqual(r["packet_status"], "PENDING")
            self.assertIs(r["packet_promoted"], False)

    def test_unconfirmed(self):
        r = F(packet_status="OBSERVED", receipt_confirmed=False, matching_test_scope=True)
        self.assertEqual(r["status"], "OBSERVATION_UNCONFIRMED")
        self.assertEqual(r["declarations"]["receipt_confirmed"], "DECLARED_ABSENT")

    def test_declared(self):
        r = F(packet_status="OBSERVED", receipt_confirmed=True, matching_test_scope=True)
        self.assertEqual(r["status"], "PACKET_DECLARED_NOT_VERIFIED")
        self.assertIs(r["receipt_inferred"], False)

    def test_blocked_or_missing(self):
        self.assertEqual(F(matching_test_scope=False)["status"], "PACKET_SCOPE_BLOCKED")
        self.assertEqual(F(packet_status="PENDING")["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(F(packet_status="UNRESOLVED", matching_test_scope=True)["status"], "UNRESOLVED")

    def test_invalid(self):
        for args in ({"packet_status": "RECEIVED"}, {"receipt_confirmed": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for key in ("permission_granted", "personal_state_inferred", "consent_inferred",
                    "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[key], False)
