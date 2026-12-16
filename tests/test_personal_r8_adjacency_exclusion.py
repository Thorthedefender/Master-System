"""CAP-308: synthetic declared personal adjacency exclusion."""
import unittest

from services.ingest.msc_source_tier import (
    PERSONAL_R8_ADJACENCY_ERROR, personal_r8_adjacency_provenance,
    PERSONAL_RECEIVE_FRONTIER_ERROR, require_offline_ui_telemetry,
)
from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, merge_channel_events,
)
from services.relational.msc_relational_calibration_overlay import RelationalCalibrationOverlay
from services.relational.msc_relational_calibration_store import RelationalCalibrationStore


class PersonalR8AdjacencyTests(unittest.TestCase):
    def test_declared_label(self):
        for label in ("R8_receive", "R8_receive = INSPECTABLE / ADJACENT / NOT FORMALLY INSTALLED"):
            with self.assertRaisesRegex(ValueError, PERSONAL_R8_ADJACENCY_ERROR):
                require_offline_ui_telemetry(label)

    def test_nested_schema(self):
        with self.assertRaisesRegex(ValueError, PERSONAL_R8_ADJACENCY_ERROR):
            require_offline_ui_telemetry(provenance={"metadata": {
                "schema": "MSC-PERSONAL-R8-ADJACENCY-1.0"}})

    def test_decoder_paths(self):
        for fn in (decode_packet, decode_interaction_observation,
                   lambda row: merge_channel_events([row])):
            with self.assertRaisesRegex(ValueError, PERSONAL_R8_ADJACENCY_ERROR):
                fn({"frontier_basis": "personal_r8_receive_adjacency"})

    def test_overlay_before_store(self):
        engine = object.__new__(RelationalCalibrationOverlay)
        with self.assertRaisesRegex(ValueError, PERSONAL_R8_ADJACENCY_ERROR):
            engine.set_overlay(relation_id="synthetic", node_key="R",
                coordinate_key="R8_receive", operational_center=0,
                calibration_center=0, calibration_tolerance=0,
                sensor_status="CALIBRATED", measurement_architecture="manual",
                source_kind="document", source_ref="synthetic")

    def test_native_before_store(self):
        store = object.__new__(RelationalCalibrationStore)
        with self.assertRaisesRegex(ValueError, PERSONAL_R8_ADJACENCY_ERROR):
            store.classify_receive_frontier(relation_id="synthetic",
                action_history=[{"metadata": {"frontier_basis": "R8_receive"}}])

    def test_generic_adjacency_and_cycle(self):
        row = {"frontier_kind": "adjacent", "status": "not installed", "gate_effect": "blocked"}
        row["metadata"] = row
        self.assertFalse(personal_r8_adjacency_provenance(provenance=row))
        require_offline_ui_telemetry(provenance=row)

    def test_prior_guard_distinct(self):
        self.assertFalse(personal_r8_adjacency_provenance("personal_receive_frontier"))
        with self.assertRaisesRegex(ValueError, PERSONAL_RECEIVE_FRONTIER_ERROR):
            require_offline_ui_telemetry("personal_receive_frontier")


if __name__ == "__main__":
    unittest.main()
