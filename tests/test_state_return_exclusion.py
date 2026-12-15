"""CAP-304: synthetic declared personal state-return exclusion."""
import unittest

from services.ingest.msc_source_tier import (
    STATE_RETURN_ERROR, state_return_provenance, require_offline_ui_telemetry,
)
from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, merge_channel_events,
)


class StateReturnExclusionTests(unittest.TestCase):
    def test_declared_labels(self):
        for label in ("StateReturn", "state return", "StateReturn classification"):
            self.assertTrue(state_return_provenance(label))
            with self.assertRaisesRegex(ValueError, STATE_RETURN_ERROR):
                require_offline_ui_telemetry(label)

    def test_nested_field_and_schema(self):
        for row in ({"metadata": {"StateReturn": None}},
                    {"coverage": {"schema": "MSC-PERSONAL-STATE-RETURN-1.0"}}):
            with self.assertRaisesRegex(ValueError, STATE_RETURN_ERROR):
                require_offline_ui_telemetry(provenance=row)

    def test_decoder_paths(self):
        for fn in (decode_packet, decode_interaction_observation,
                   lambda row: merge_channel_events([row])):
            with self.assertRaisesRegex(ValueError, STATE_RETURN_ERROR):
                fn({"return_class": "StateReturn"})

    def test_ordinary_text_not_authority(self):
        row = {"text": "StateReturn", "source_kind": "message", "response_occurred": True}
        self.assertFalse(state_return_provenance(provenance=row))
        require_offline_ui_telemetry(provenance=row)

    def test_constraint_return_is_separate(self):
        self.assertFalse(state_return_provenance(provenance={"return_class": "ConstraintReturn"}))

    def test_cyclic_metadata_bounded(self):
        row = {}
        row["metadata"] = row
        self.assertFalse(state_return_provenance(provenance=row))


if __name__ == "__main__":
    unittest.main()
