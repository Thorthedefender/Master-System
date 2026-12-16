"""CAP-360: packet delivery is not authorization."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_packet_delivery


class PacketAuthorizationTests(unittest.TestCase):
    def test_delivery_without_authorization(self):
        r = describe_packet_delivery(delivery_declared=True, endpoint_response_declared=True)
        self.assertEqual(r["declarations"]["authorization"], "UNKNOWN_NO_DATA")
        self.assertEqual(r["declarations"]["enactment"], "UNKNOWN_NO_DATA")

    def test_denial_preserved(self):
        r = describe_packet_delivery(delivery_declared=True, authorization_declared=False)
        self.assertEqual(r["declarations"]["delivery"], "DECLARED_PRESENT")
        self.assertEqual(r["declarations"]["authorization"], "DECLARED_ABSENT")

    def test_authorization_not_enactment(self):
        r = describe_packet_delivery(authorization_declared=True)
        self.assertEqual(r["declarations"]["enactment"], "UNKNOWN_NO_DATA")
        self.assertFalse(r["authorization_verified"])

    def test_unknown_and_invalid(self):
        self.assertTrue(all(v == "UNKNOWN_NO_DATA" for v in describe_packet_delivery()["declarations"].values()))
        with self.assertRaises(ValueError):
            describe_packet_delivery(delivery_declared=1)

    def test_no_authority(self):
        r = describe_packet_delivery(delivery_declared=True, authorization_declared=True, enactment_declared=True)
        for key in ("delivery_implies_authorization", "authorization_implies_enactment",
                    "authorization_verified", "enactment_verified", "permission_granted",
                    "source_evidence", "state_mutation", "consent_inferred", "personal_state_inferred"):
            self.assertIs(r[key], False)
