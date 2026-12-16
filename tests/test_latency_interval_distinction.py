"""CAP-287: synthetic regression for distinct descriptive time intervals."""
import unittest

from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, decode_response_timing,
)


class LatencyDistinctionTests(unittest.TestCase):
    def timing(self, **kwargs):
        args = dict(sent_at="2026-01-01T10:00:00Z",
                    seen_at="2026-01-01T12:00:00Z",
                    reply_at="2026-01-01T12:00:20Z")
        args.update(kwargs)
        return decode_response_timing(**args)

    def test_intervals_use_different_start_points(self):
        result = self.timing()
        self.assertEqual(result["send_to_reply_seconds"], 7220)
        self.assertEqual(result["post_view_latency_seconds"], 20)
        self.assertEqual(result["send_to_reply_scope"], "total_send_to_reply_elapsed")
        self.assertEqual(result["post_view_latency_scope"], "seen_to_reply_elapsed")
        self.assertEqual(result["preferred_latency_scope"], "seen_to_reply_elapsed")

    def test_total_elapsed_is_not_a_post_view_fallback(self):
        result = self.timing(seen_at=None)
        self.assertEqual(result["send_to_reply_seconds"], 7220)
        self.assertEqual(result["send_to_reply_status"], "exact_interval")
        self.assertIsNone(result["post_view_latency_seconds"])
        self.assertEqual(result["post_view_latency_status"], "unresolved")
        self.assertEqual(result["preferred_latency"], "send_to_reply")
        self.assertEqual(result["preferred_latency_scope"], "total_send_to_reply_elapsed")
        self.assertTrue(result["preferred_latency_display_only"])
        self.assertFalse(result["send_to_reply_substitutes_for_post_view"])

    def test_post_view_remains_available_without_send_clock(self):
        result = self.timing(sent_at=None)
        self.assertIsNone(result["send_to_reply_seconds"])
        self.assertEqual(result["send_to_reply_status"], "unresolved")
        self.assertEqual(result["post_view_latency_seconds"], 20)

    def test_zero_post_view_is_not_missing(self):
        result = self.timing(reply_at="2026-01-01T12:00:00Z")
        self.assertEqual(result["post_view_latency_seconds"], 0)
        self.assertEqual(result["preferred_latency_scope"], "seen_to_reply_elapsed")

    def test_conflict_has_no_preferred_scope(self):
        result = self.timing(reply_at="2026-01-01T11:00:00Z")
        self.assertEqual(result["send_to_reply_status"], "chronology_conflict")
        self.assertEqual(result["post_view_latency_status"], "chronology_conflict")
        self.assertIsNone(result["preferred_latency_scope"])

    def test_decoder_paths_keep_scope_and_no_authority(self):
        packet = {"sent_at": "2026-01-01T10:00:00Z",
                  "seen_at": "2026-01-01T12:00:00Z",
                  "reply_at": "2026-01-01T12:00:20Z",
                  "source_tier": "tier2"}
        observation = dict(packet, event_time=packet["sent_at"])
        for result in (decode_packet(packet), decode_interaction_observation(observation)):
            timing = result["timing"]
            self.assertEqual(timing["send_to_reply_seconds"], 7220)
            self.assertEqual(timing["post_view_latency_seconds"], 20)
            self.assertTrue(timing["preferred_latency_display_only"])
            for key in ("send_to_reply_substitutes_for_post_view",
                        "latency_establishes_relational_state", "intent_inferred"):
                self.assertFalse(timing[key])


if __name__ == "__main__":
    unittest.main()
