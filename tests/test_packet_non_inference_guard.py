"""CAP-364: NoSinglePacketEqualsLove."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_packet_non_inference


class PacketNonInferenceTests(unittest.TestCase):
    def test_single_not_proof(self):
        r = describe_packet_non_inference(1)
        self.assertEqual(r["status"], "SINGLE_PACKET_NOT_PROOF")
        self.assertIs(r["love_established"], False)

    def test_multiple_not_proof(self):
        for count in (2, 1000000):
            r = describe_packet_non_inference(count)
            self.assertEqual(r["status"], "MULTIPLE_PACKETS_NOT_PROOF")
            self.assertIs(r["love_established"], False)

    def test_zero_distinct_from_unknown(self):
        self.assertEqual(describe_packet_non_inference(0)["status"], "NO_PACKETS_DECLARED")
        self.assertEqual(describe_packet_non_inference()["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for value in (True, -1, 1.0, "1", []):
            with self.assertRaises(ValueError):
                describe_packet_non_inference(value)

    def test_no_authority(self):
        for count in (None, 0, 1, 100):
            r = describe_packet_non_inference(count)
            for k in ("love_established", "relationship_state_promoted", "private_feelings_inferred",
                      "permission_granted", "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation"):
                self.assertIs(r[k], False)
