"""CAP-309: synthetic declared personal choice-topic authority exclusion."""
import unittest

from services.ingest.msc_source_tier import (
    PERSONAL_R9_CHOICE_TOPIC_ERROR, personal_r9_choice_topic_provenance,
    PERSONAL_R8_ADJACENCY_ERROR, require_offline_ui_telemetry,
)
from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, merge_channel_events,
)
from services.relational.msc_relational_calibration_overlay import RelationalCalibrationOverlay
from services.relational.msc_relational_calibration_store import RelationalCalibrationStore


class PersonalR9ChoiceTopicTests(unittest.TestCase):
    def test_declared_label(self):
        for label in ("R9_DC_choice_topic_receive", "R9_DC_choice_topic_receive = CONFIRMED / OPEN"):
            with self.assertRaisesRegex(ValueError, PERSONAL_R9_CHOICE_TOPIC_ERROR):
                require_offline_ui_telemetry(label)

    def test_nested_schema(self):
        with self.assertRaisesRegex(ValueError, PERSONAL_R9_CHOICE_TOPIC_ERROR):
            require_offline_ui_telemetry(provenance={"metadata": {
                "schema": "MSC-PERSONAL-R9-CHOICE-TOPIC-1.0"}})

    def test_decoder_paths(self):
        for fn in (decode_packet, decode_interaction_observation,
                   lambda row: merge_channel_events([row])):
            with self.assertRaisesRegex(ValueError, PERSONAL_R9_CHOICE_TOPIC_ERROR):
                fn({"frontier_basis": "personal_r9_choice_topic_receive"})

    def test_overlay_before_store(self):
        engine = object.__new__(RelationalCalibrationOverlay)
        with self.assertRaisesRegex(ValueError, PERSONAL_R9_CHOICE_TOPIC_ERROR):
            engine.set_overlay(relation_id="synthetic", node_key="DC",
                coordinate_key="R9_DC_choice_topic_receive", operational_center=0,
                calibration_center=0, calibration_tolerance=0,
                sensor_status="CALIBRATED", measurement_architecture="manual",
                source_kind="document", source_ref="synthetic")

    def test_native_before_store(self):
        store = object.__new__(RelationalCalibrationStore)
        with self.assertRaisesRegex(ValueError, PERSONAL_R9_CHOICE_TOPIC_ERROR):
            store.classify_receive_frontier(relation_id="synthetic",
                action_history=[{"metadata": {"frontier_basis": "R9_DC_choice_topic_receive"}}])

    def test_generic_topic_and_cycle(self):
        row = {"frontier_kind": "choice_topic", "status": "open", "gate_effect": "blocked"}
        row["metadata"] = row
        self.assertFalse(personal_r9_choice_topic_provenance(provenance=row))
        require_offline_ui_telemetry(provenance=row)

    def test_prior_guard_distinct(self):
        self.assertFalse(personal_r9_choice_topic_provenance("R8_receive"))
        with self.assertRaisesRegex(ValueError, PERSONAL_R8_ADJACENCY_ERROR):
            require_offline_ui_telemetry("R8_receive")


if __name__ == "__main__":
    unittest.main()
