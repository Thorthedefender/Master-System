"""CAP-305: synthetic declared personal constraint-return exclusion."""
import unittest

from services.ingest.msc_source_tier import (
    CONSTRAINT_RETURN_ERROR, constraint_return_provenance,
    STATE_RETURN_ERROR, state_return_provenance, require_offline_ui_telemetry,
)
from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, merge_channel_events,
    decode_domain_response,
)


class ConstraintReturnExclusionTests(unittest.TestCase):
    def test_declared_labels(self):
        for label in ("ConstraintReturn", "constraint return", "ConstraintReturn classification"):
            self.assertTrue(constraint_return_provenance(label))
            with self.assertRaisesRegex(ValueError, CONSTRAINT_RETURN_ERROR):
                require_offline_ui_telemetry(label)

    def test_nested_field_and_schema(self):
        for row in ({"metadata": {"ConstraintReturn": None}},
                    {"coverage": {"schema": "MSC-PERSONAL-CONSTRAINT-RETURN-1.0"}}):
            with self.assertRaisesRegex(ValueError, CONSTRAINT_RETURN_ERROR):
                require_offline_ui_telemetry(provenance=row)

    def test_decoder_paths(self):
        for fn in (decode_packet, decode_interaction_observation,
                   lambda row: merge_channel_events([row])):
            with self.assertRaisesRegex(ValueError, CONSTRAINT_RETURN_ERROR):
                fn({"return_class": "ConstraintReturn"})

    def test_ordinary_boundary_not_classified_as_authority(self):
        row = {"text": "No, I do not agree.", "source_kind": "message",
               "gate_effect": "blocked"}
        self.assertFalse(constraint_return_provenance(provenance=row))
        require_offline_ui_telemetry(provenance=row)

    def test_explicit_gate_effect_preserved_without_inference(self):
        decoded = decode_domain_response(
            response_occurred=True, semantic_valence=None, content_intensity=None,
            dyadic_intensity=None, directedness=None, reciprocity_level=None,
            target_class=None, gate_effect="blocked",
        )
        self.assertEqual(decoded["gate_effect"], "blocked")
        self.assertIsNone(decoded["semantic_valence"])
        self.assertFalse(decoded["consent_inferred"])
        self.assertFalse(decoded["partner_selection_inferred"])
        self.assertFalse(decoded["enactment_inferred"])

    def test_state_return_remains_distinct(self):
        state = {"return_class": "StateReturn"}
        constraint = {"return_class": "ConstraintReturn"}
        self.assertFalse(constraint_return_provenance(provenance=state))
        self.assertFalse(state_return_provenance(provenance=constraint))
        with self.assertRaisesRegex(ValueError, STATE_RETURN_ERROR):
            require_offline_ui_telemetry(provenance=state)

    def test_cyclic_metadata_bounded(self):
        row = {}
        row["metadata"] = row
        self.assertFalse(constraint_return_provenance(provenance=row))


if __name__ == "__main__":
    unittest.main()
