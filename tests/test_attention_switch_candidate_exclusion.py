"""CAP-290: synthetic exclusion tests; no candidate generation."""
import unittest

from services.ingest.msc_source_tier import (
    ATTENTION_SWITCH_CANDIDATE_ERROR, attention_switch_candidate_provenance,
    require_offline_ui_telemetry,
)
from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, merge_channel_events,
)


class AttentionSwitchCandidateExclusionTests(unittest.TestCase):
    def test_declared_labels(self):
        for label in ("chat_switch_candidate", "attention_switch_candidate",
                      "CHAT-SWITCH / ATTENTION-SWITCH CANDIDATE"):
            self.assertTrue(attention_switch_candidate_provenance(label))
            with self.assertRaisesRegex(ValueError, ATTENTION_SWITCH_CANDIDATE_ERROR):
                require_offline_ui_telemetry(label)

    def test_nested_declaration_is_rejected(self):
        payload = {"metadata": {"coverage": {
            "schema": "MSC-ATTENTION-SWITCH-CANDIDATE-1.0"}}}
        with self.assertRaisesRegex(ValueError, ATTENTION_SWITCH_CANDIDATE_ERROR):
            require_offline_ui_telemetry(provenance=payload)

    def test_all_inspected_decoder_paths_reject_candidate(self):
        for fn in (decode_packet, decode_interaction_observation,
                   lambda row: merge_channel_events([row])):
            with self.assertRaisesRegex(ValueError, ATTENTION_SWITCH_CANDIDATE_ERROR):
                fn({"candidate_kind": "attention_switch_candidate"})

    def test_ordinary_text_is_not_a_provenance_label(self):
        row = {"text": "chat-switch / attention-switch candidate",
               "source_kind": "message"}
        self.assertFalse(attention_switch_candidate_provenance(provenance=row))
        require_offline_ui_telemetry(provenance=row)

    def test_ordinary_timing_does_not_generate_candidate(self):
        result = decode_packet({"sent_at": "2026-01-01T10:00:00Z",
                                "seen_at": "2026-01-01T10:01:00Z",
                                "reply_at": "2026-01-01T10:04:00Z"})
        self.assertEqual(result["timing"]["post_view_latency_seconds"], 180)
        self.assertEqual(result["reply_observation_coverage"]["intent"], "unresolved")
        self.assertFalse(attention_switch_candidate_provenance(provenance=result))

    def test_cyclic_provenance_is_bounded(self):
        row = {}
        row["metadata"] = row
        self.assertFalse(attention_switch_candidate_provenance(provenance=row))


if __name__ == "__main__":
    unittest.main()
