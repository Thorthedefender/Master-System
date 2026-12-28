"""CAP-307: synthetic declared personal receive-frontier exclusion."""
import unittest

from services.ingest.msc_source_tier import (
    PERSONAL_RECEIVE_FRONTIER_ERROR, personal_receive_frontier_provenance,
    require_offline_ui_telemetry,
)
from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, merge_channel_events,
)
from services.relational.msc_relational_calibration_overlay import RelationalCalibrationOverlay
from services.relational.msc_relational_calibration_store import RelationalCalibrationStore


class PersonalReceiveFrontierTests(unittest.TestCase):
    def test_declared_authority(self):
        for label in ("personal_receive_frontier", "personal_receive_frontier_authority"):
            with self.assertRaisesRegex(ValueError, PERSONAL_RECEIVE_FRONTIER_ERROR):
                require_offline_ui_telemetry(label)

    def test_nested_schema(self):
        with self.assertRaisesRegex(ValueError, PERSONAL_RECEIVE_FRONTIER_ERROR):
            require_offline_ui_telemetry(provenance={"metadata": {
                "schema": "MSC-PERSONAL-RECEIVE-FRONTIER-1.0"}})

    def test_decoder_paths(self):
        for fn in (decode_packet, decode_interaction_observation,
                   lambda row: merge_channel_events([row])):
            with self.assertRaisesRegex(ValueError, PERSONAL_RECEIVE_FRONTIER_ERROR):
                fn({"frontier_basis": "personal_receive_frontier"})

    def test_overlay_before_store(self):
        engine = object.__new__(RelationalCalibrationOverlay)
        with self.assertRaisesRegex(ValueError, PERSONAL_RECEIVE_FRONTIER_ERROR):
            engine.set_overlay(relation_id="synthetic", node_key="R",
                coordinate_key="personal_receive_frontier", operational_center=1,
                calibration_center=1, calibration_tolerance=0,
                sensor_status="CALIBRATED", measurement_architecture="manual",
                source_kind="document", source_ref="synthetic")

    def test_native_frontier_before_store(self):
        store = object.__new__(RelationalCalibrationStore)
        with self.assertRaisesRegex(ValueError, PERSONAL_RECEIVE_FRONTIER_ERROR):
            store.classify_receive_frontier(relation_id="synthetic",
                action_history=[{"metadata": {"frontier_basis": "personal_receive_frontier"}}])

    def test_generic_receive_and_cyclic_metadata(self):
        row = {"frontier_kind": "receive_frontier", "gate_effect": "blocked"}
        row["metadata"] = row
        self.assertFalse(personal_receive_frontier_provenance(provenance=row))


if __name__ == "__main__":
    unittest.main()
