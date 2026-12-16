"""CAP-288: synthetic delivery and elapsed-time exclusion regressions."""
import unittest

from services.relational.msc_interaction_decoder import (
    decode_delivery_state, decode_packet, decode_interaction_observation,
)


class UnseenElapsedExclusionTests(unittest.TestCase):
    def test_unseen_delivery_cannot_authorize_nonresponse(self):
        result = decode_delivery_state(checkmarks=1)
        self.assertTrue(result["unseen_at_capture"])
        for key in ("no_response_inference_allowed",
                    "no_response_inference_allowed_at_capture",
                    "unseen_elapsed_is_response_latency",
                    "delivery_establishes_nonresponse"):
            self.assertFalse(result[key])

    def test_unknown_capture_is_not_confirmed_unseen(self):
        result = decode_delivery_state()
        self.assertTrue(result["capture_exposure_unresolved"])
        self.assertFalse(result["unseen_at_capture"])
        self.assertFalse(result["no_response_inference_allowed"])

    def test_unseen_with_presence_has_no_response_interval(self):
        packet = {"sent_at": "2026-01-01T10:00:00Z", "checkmarks": 1,
                  "online": True, "source_tier": "tier2"}
        for result in (decode_packet(packet),
                       decode_interaction_observation(dict(packet,
                           event_time=packet["sent_at"]))):
            self.assertIsNone(result["timing"]["post_view_latency_seconds"])
            self.assertTrue(result["timing"]["unresolved_view_excludes_post_view_interval"])
            self.assertFalse(result["timing"]["unseen_elapsed_is_response_latency"])
            self.assertFalse(result["delivery"]["no_response_inference_allowed"])

    def test_later_reply_does_not_rewrite_capture(self):
        result = decode_packet({"checkmarks": 1,
                                "sent_at": "2026-01-01T10:00:00Z",
                                "reply_at": "2026-01-01T12:00:00Z"})
        self.assertTrue(result["delivery"]["unseen_at_capture"])
        self.assertEqual(result["timing"]["send_to_reply_seconds"], 7200)
        self.assertIsNone(result["timing"]["post_view_latency_seconds"])
        self.assertFalse(result["delivery"]["no_response_inference_allowed_at_capture"])

    def test_later_exact_receipt_preserves_capture_and_interval(self):
        result = decode_packet({"checkmarks": 1,
                                "sent_at": "2026-01-01T10:00:00Z",
                                "seen_at": "2026-01-01T12:00:00Z",
                                "reply_at": "2026-01-01T12:00:20Z"})
        self.assertTrue(result["delivery"]["unseen_at_capture"])
        self.assertTrue(result["delivery"]["eventual_seen_established"])
        self.assertEqual(result["timing"]["post_view_latency_seconds"], 20)
        self.assertFalse(result["timing"]["unseen_elapsed_is_response_latency"])

    def test_two_checkmarks_not_an_exact_view_timestamp(self):
        result = decode_packet({"checkmarks": 2,
                                "sent_at": "2026-01-01T10:00:00Z",
                                "reply_at": "2026-01-01T12:00:00Z"})
        self.assertTrue(result["delivery"]["seen_at_capture"])
        self.assertIsNone(result["timing"]["post_view_latency_seconds"])
        self.assertFalse(result["delivery"]["delivery_establishes_nonresponse"])


if __name__ == "__main__":
    unittest.main()
