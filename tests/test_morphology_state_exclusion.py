"""CAP-282: synthetic tests for declared morphology-only authority exclusion."""
import unittest
from unittest.mock import MagicMock

from services.ingest.msc_source_tier import (
    MORPHOLOGY_STATE_ERROR, PERSONAL_MORPHOLOGY_PRIOR_ERROR,
    morphology_only_provenance, require_nonrelational_morphology,
)
from services.relational.msc_interaction_decoder import decode_packet, decode_interaction_observation
from services.relational.msc_relational_calibration_store import RelationalCalibrationStore


class MorphologyStateExclusionTests(unittest.TestCase):
    def test_exact_provenance_rejected(self):
        for label in ("message_morphology_only", "morphology_only", "message_shape_only"):
            self.assertTrue(morphology_only_provenance(label))
            with self.assertRaisesRegex(ValueError, MORPHOLOGY_STATE_ERROR):
                require_nonrelational_morphology(label)
        with self.assertRaisesRegex(ValueError, PERSONAL_MORPHOLOGY_PRIOR_ERROR):
            require_nonrelational_morphology("personal_message_morphology_prior")

    def test_nested_schema_and_decoders_rejected(self):
        with self.assertRaisesRegex(ValueError, MORPHOLOGY_STATE_ERROR):
            require_nonrelational_morphology(provenance={"metadata": {
                "schema": "MSC-MESSAGE-MORPHOLOGY-ONLY-1.0"}})
        for fn in (decode_packet, decode_interaction_observation):
            with self.assertRaisesRegex(ValueError, MORPHOLOGY_STATE_ERROR):
                fn({"message_morphology_only": {}})

    def test_unrelated_descriptive_data_not_matched(self):
        for payload in ({"text": "message morphology only"},
                        {"telemetry_kind": "historical_wall_morphology"},
                        {"metadata": {"message_length": 12}}):
            self.assertFalse(morphology_only_provenance(provenance=payload))
            require_nonrelational_morphology(provenance=payload)

    def test_linked_legacy_event_rejected(self):
        conn = MagicMock()
        conn.execute.return_value.fetchone.return_value = {
            "source_kind": "message", "modality": "text",
            "metadata_json": '{"telemetry_kind":"message_morphology_only"}',
            "coverage_json": "{}", "source_cursor_json": "{}",
        }
        with self.assertRaisesRegex(ValueError, MORPHOLOGY_STATE_ERROR):
            RelationalCalibrationStore._require_morphology_safe_source_event(
                conn, "fixture-relation", "fixture-event")
        conn.execute.assert_called_once()

    def test_linked_event_missing_or_ordinary(self):
        conn = MagicMock()
        conn.execute.return_value.fetchone.return_value = None
        with self.assertRaises(KeyError):
            RelationalCalibrationStore._require_morphology_safe_source_event(
                conn, "fixture-relation", "fixture-event", required=True)
        conn.execute.return_value.fetchone.return_value = {
            "source_kind": "message", "modality": "text",
            "metadata_json": "{}", "coverage_json": "{}", "source_cursor_json": "{}",
        }
        RelationalCalibrationStore._require_morphology_safe_source_event(
            conn, "fixture-relation", "fixture-event", required=True)

    def test_context_and_telemetry_and_text_rejected_before_storage(self):
        store = MagicMock()
        with self.assertRaisesRegex(ValueError, MORPHOLOGY_STATE_ERROR):
            RelationalCalibrationStore.add_context(store, relation_id="fixture",
                context_key="message_morphology_only", value={}, source_tier="tier1",
                confidence=1.0, source_kind="message", source_ref="fixture")
        with self.assertRaisesRegex(ValueError, MORPHOLOGY_STATE_ERROR):
            RelationalCalibrationStore.record_actor_telemetry(store, relation_id="fixture",
                person_id="synthetic", metric_key="message_shape_only", value={},
                source_tier="tier1", confidence=1.0, source_kind="message",
                source_ref="fixture", observed_at="2026-01-01T00:00:00Z")
        with self.assertRaisesRegex(ValueError, MORPHOLOGY_STATE_ERROR):
            RelationalCalibrationStore.record_text_evidence(store, relation_id="fixture",
                event_id="fixture-event", raw_text="synthetic",
                content_origin="message_morphology_only")
        store.connect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
