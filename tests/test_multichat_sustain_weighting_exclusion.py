"""CAP-293: synthetic exclusion of concurrency-derived personal weighting."""
import unittest

from services.ingest.msc_source_tier import (
    MULTICHAT_SUSTAIN_WEIGHTING_ERROR, multichat_sustain_weighting_provenance,
    require_offline_ui_telemetry,
)
from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, merge_channel_events,
)


class MultichatSustainWeightingExclusionTests(unittest.TestCase):
    def test_labels_are_excluded(self):
        for label in ("Multi-chat sustain weighting", "multichat_sustain_weighting",
                      "multi_chat_sustain_confidence_boost"):
            self.assertTrue(multichat_sustain_weighting_provenance(label))
            with self.assertRaisesRegex(ValueError, MULTICHAT_SUSTAIN_WEIGHTING_ERROR):
                require_offline_ui_telemetry(label)

    def test_nested_declared_weighting_is_excluded(self):
        row = {"metadata": {"coverage": {
            "schema": "MSC-MULTICHAT-SUSTAIN-WEIGHTING-1.0"}}}
        with self.assertRaisesRegex(ValueError, MULTICHAT_SUSTAIN_WEIGHTING_ERROR):
            require_offline_ui_telemetry(provenance=row)

    def test_inspected_decoder_paths_reject_declared_weighting(self):
        for fn in (decode_packet, decode_interaction_observation,
                   lambda row: merge_channel_events([row])):
            with self.assertRaisesRegex(ValueError, MULTICHAT_SUSTAIN_WEIGHTING_ERROR):
                fn({"sustain_basis": "multi_chat_sustain_weighting"})

    def test_ordinary_text_and_channel_metadata_are_not_weighting(self):
        row = {"text": "multi-chat sustain weighting",
               "channel": "fixture", "source_kind": "message"}
        self.assertFalse(multichat_sustain_weighting_provenance(provenance=row))
        require_offline_ui_telemetry(provenance=row)

    def test_missing_sustain_remains_unresolved(self):
        result = decode_interaction_observation({"channel": "fixture",
                                                  "source_tier": "tier2"})
        self.assertIsNone(result["sustain"])
        self.assertFalse(multichat_sustain_weighting_provenance(provenance=result))

    def test_cyclic_provenance_is_bounded(self):
        row = {}
        row["metadata"] = row
        self.assertFalse(multichat_sustain_weighting_provenance(provenance=row))


if __name__ == "__main__":
    unittest.main()
