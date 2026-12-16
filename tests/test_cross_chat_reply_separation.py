"""CAP-284 synthetic reply-provenance conflict regressions."""
import unittest

from services.relational.msc_interaction_decoder import (
    CROSS_CHAT_REPLY_CONFLICT, decode_packet, decode_interaction_observation,
    merge_channel_events,
)


class CrossChatReplySeparationTests(unittest.TestCase):
    def test_derived_link_without_reply_remains_unresolved(self):
        row = {"cross_chat_link": "DERIVED REFERENT / CROSS-CHAT LINK",
               "candidate_cross_chat_antecedent": "fixture-a", "source_tier": "tier3"}
        for result in (decode_packet(row), decode_interaction_observation(row),
                       merge_channel_events([row])[0]):
            self.assertFalse(result["reply_target"]["established"])
            self.assertFalse(result["cross_chat_inference_is_formal_reply"])
            self.assertFalse(result["reply_target"]["formal_reply_is_direct_evidence"])
        self.assertEqual(decode_packet(row)["source_tier"], "tier3")

    def test_derived_target_cannot_become_formal_alias(self):
        for fn in (decode_packet, decode_interaction_observation,
                   lambda row: merge_channel_events([row])):
            for claim in ({"formal_reply_target": "fixture-a"},
                          {"reply_to": "fixture-a"},
                          {"formal_reply": True},
                          {"explicit_reply_metadata": True},
                          {"response_mode": "formal_reply"},
                          {"reply_target": {"established": True}}):
                with self.subTest(fn=fn, claim=claim):
                    with self.assertRaisesRegex(ValueError, CROSS_CHAT_REPLY_CONFLICT):
                        fn(dict(claim, cross_chat_link="strong derived cross-chat link"))

    def test_declared_basis_rejected_even_with_explicit_flag(self):
        with self.assertRaisesRegex(ValueError, CROSS_CHAT_REPLY_CONFLICT):
            decode_packet({"reply_target_basis": "cross_chat_inference",
                           "formal_reply_target": "fixture-a",
                           "explicit_reply_metadata": True})

    def test_candidate_does_not_authorize_legacy_reply_alias(self):
        with self.assertRaisesRegex(ValueError, CROSS_CHAT_REPLY_CONFLICT):
            decode_interaction_observation({
                "candidate_cross_chat_antecedent": "fixture-a",
                "reply_to": "fixture-a", "response_mode": "formal_reply"})

    def test_independent_formal_reply_is_unchanged(self):
        row = {"formal_reply": True, "formal_reply_target": "fixture-b",
               "explicit_reply_metadata": True, "source_tier": "tier1"}
        result = decode_packet(row)
        self.assertTrue(result["reply_target"]["established"])
        self.assertFalse(result["cross_chat_inference_is_formal_reply"])
        self.assertEqual(result["source_tier"], "tier1")
        result = decode_interaction_observation({
            "reply_to": "fixture-b", "response_mode": "formal_reply"})
        self.assertTrue(result["reply_target"]["established"])

    def test_no_message_text_matching_or_mutation(self):
        row = {"text": "strong derived cross-chat link",
               "formal_reply_target": "fixture-b"}
        before = dict(row)
        self.assertTrue(decode_packet(row)["reply_target"]["established"])
        self.assertEqual(row, before)


if __name__ == "__main__":
    unittest.main()
