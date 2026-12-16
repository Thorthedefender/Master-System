"""CAP-286 synthetic timestamp interval regression fixtures."""
import unittest

from services.relational.msc_interaction_decoder import (
    decode_packet, decode_response_timing,
)


class PostViewIntervalTests(unittest.TestCase):
    def timing(self, **overrides):
        args = dict(sent_at="2026-01-01T12:00:00Z",
                    seen_at="2026-01-01T12:10:00Z",
                    reply_at="2026-01-01T12:10:20Z")
        args.update(overrides)
        return decode_response_timing(**args)

    def test_exact_offsets_and_zero_interval(self):
        result = self.timing(seen_at="2026-01-01T07:10:00-05:00")
        self.assertEqual(result["post_view_latency_seconds"], 20)
        self.assertEqual(result["post_view_latency_status"], "exact_interval")
        self.assertEqual(self.timing(reply_at="2026-01-01T12:10:00Z")
                         ["post_view_latency_seconds"], 0)

    def test_unresolved_or_invalid_clocks_do_not_create_interval(self):
        for timestamp in (None, "2026-01-01T12:10:00", "invalid"):
            result = self.timing(seen_at=timestamp)
            self.assertIsNone(result["post_view_latency_seconds"])
            self.assertEqual(result["post_view_latency_status"], "unresolved")
        self.assertIsNone(self.timing(reply_at="2026-01-01T12:10:20")
                          ["post_view_latency_seconds"])

    def test_chronology_conflicts_do_not_return_negative_metric(self):
        for args in ({"seen_at": "2026-01-01T11:59:00Z"},
                     {"reply_at": "2026-01-01T12:09:00Z"},
                     {"reply_at": "2026-01-01T11:00:00Z"}):
            result = self.timing(**args)
            self.assertEqual(result["classification"], "chronology_conflict")
            self.assertIsNone(result["post_view_latency_seconds"])
            self.assertIsNone(result["preferred_latency"])

    def test_no_reply_no_interval(self):
        result = self.timing(reply_at=None)
        self.assertIsNone(result["post_view_latency_seconds"])
        self.assertEqual(result["classification"], "no_reply_observed")
        self.assertIsNone(result["preferred_latency"])

    def test_multiple_receipts_preserved_not_used_as_single_view(self):
        packet = dict(sent_at="2026-01-01T12:00:00Z",
                      reply_at="2026-01-01T12:20:00Z",
                      seen_receipts=[
                          {"seen_at": "2026-01-01T12:10:00Z", "seen_by": "fixture-a"},
                          {"seen_at": "2026-01-01T12:15:00Z", "seen_by": "fixture-b"}])
        result = decode_packet(packet)
        self.assertEqual(result["read_receipts"]["receipt_count"], 2)
        self.assertIsNone(result["timing"]["post_view_latency_seconds"])

    def test_single_receipt_descriptive_only(self):
        result = decode_packet(dict(sent_at="2026-01-01T12:00:00Z",
                                    seen_at="2026-01-01T12:10:00Z",
                                    reply_at="2026-01-01T12:10:20Z",
                                    source_tier="tier2"))
        self.assertEqual(result["timing"]["post_view_latency_seconds"], 20)
        self.assertEqual(result["source_tier"], "tier2")
        for key in ("intent_inferred", "consent_inferred", "relational_state_mutated"):
            self.assertFalse(result["timing"][key])


if __name__ == "__main__":
    unittest.main()
