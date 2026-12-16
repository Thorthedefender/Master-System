"""CAP-289: synthetic tests for unresolved reply observation coverage."""
import unittest

from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, describe_reply_observation,
)


class ReplyObservationCoverageTests(unittest.TestCase):
    def coverage(self, packet):
        return decode_packet(packet)["reply_observation_coverage"]

    def assert_unresolved(self, result):
        self.assertEqual(result["intent"], "unresolved")
        self.assertEqual(result["cause"], "unresolved")
        self.assertEqual(result["scope"], "supplied_record_only")
        for key in ("absence_of_reply_established", "nonresponse_inference_allowed",
                    "relational_state_mutation_allowed"):
            self.assertFalse(result[key])

    def test_seen_without_reply_timestamp_is_not_proof_of_absence(self):
        for packet in ({"checkmarks": 2},
                       {"seen_at": "2026-01-01T12:00:00Z"}):
            result = self.coverage(packet)
            self.assertEqual(result["status"], "seen_no_reply_timestamp_supplied")
            self.assert_unresolved(result)

    def test_unseen_and_unknown_are_distinct(self):
        self.assertEqual(self.coverage({"checkmarks": 1})["status"],
                         "unseen_at_capture_reply_unresolved")
        self.assertEqual(self.coverage({})["status"],
                         "exposure_and_reply_unresolved")

    def test_no_elapsed_threshold_or_presence_inference(self):
        result = self.coverage({"checkmarks": 2,
                                "sent_at": "2026-01-01T10:00:00Z",
                                "online": True})
        self.assertEqual(result["status"], "seen_no_reply_timestamp_supplied")
        self.assert_unresolved(result)

    def test_supplied_reply_timestamp_does_not_resolve_intent(self):
        result = self.coverage({"seen_at": "2026-01-01T12:00:00Z",
                                "reply_at": "2026-01-01T12:00:20Z"})
        self.assertEqual(result["status"], "reply_timestamp_supplied")
        self.assert_unresolved(result)

    def test_invalid_reply_timestamp_and_chronology_remain_unresolved(self):
        result = describe_reply_observation(delivery={}, timing={}, reply_at="invalid")
        self.assertEqual(result["status"], "reply_time_unresolved")
        self.assert_unresolved(result)
        result = describe_reply_observation(
            delivery={}, timing={"classification": "chronology_conflict"},
            reply_at="2026-01-01T12:00:00Z")
        self.assertEqual(result["status"], "chronology_conflict")
        self.assert_unresolved(result)

    def test_interaction_decoder_preserves_coverage_and_explicit_fields(self):
        result = decode_interaction_observation({"checkmarks": 2, "source_tier": "tier2"})
        self.assertEqual(result["reply_observation_coverage"]["status"],
                         "seen_no_reply_timestamp_supplied")
        self.assertIsNone(result["response"]["response_occurred"])
        self.assert_unresolved(result["reply_observation_coverage"])


if __name__ == "__main__":
    unittest.main()
