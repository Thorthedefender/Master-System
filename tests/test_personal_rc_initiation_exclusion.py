"""CAP-310: synthetic declared personal initiation calibration exclusion."""
import unittest
from services.ingest.msc_source_tier import (
    PERSONAL_RC_INITIATION_ERROR, personal_rc_initiation_provenance, require_offline_ui_telemetry,
)
from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, merge_channel_events,
)
from services.relational.msc_relational_calibration_overlay import RelationalCalibrationOverlay
from services.relational.msc_relational_calibration_store import RelationalCalibrationStore


class PersonalRCInitiationTests(unittest.TestCase):
    def test_declared_label(self):
        for label in ("RC Initiation = 4 / INSTALLED", "personal_rc_initiation"):
            with self.assertRaisesRegex(ValueError, PERSONAL_RC_INITIATION_ERROR):
                require_offline_ui_telemetry(label)

    def test_nested_schema(self):
        with self.assertRaisesRegex(ValueError, PERSONAL_RC_INITIATION_ERROR):
            require_offline_ui_telemetry(provenance={"metadata": {"schema": "MSC-PERSONAL-RC-INITIATION-1.0"}})

    def test_decoder_paths(self):
        for fn in (decode_packet, decode_interaction_observation, lambda row: merge_channel_events([row])):
            with self.assertRaisesRegex(ValueError, PERSONAL_RC_INITIATION_ERROR):
                fn({"initiation_basis": "personal_rc_initiation"})

    def test_overlay_before_store(self):
        engine = object.__new__(RelationalCalibrationOverlay)
        with self.assertRaisesRegex(ValueError, PERSONAL_RC_INITIATION_ERROR):
            engine.set_overlay(relation_id="synthetic", node_key="RC", coordinate_key="initiation",
                operational_center=0, calibration_center=0, calibration_tolerance=0,
                sensor_status="CALIBRATED", measurement_architecture="manual",
                source_kind="personal_rc_initiation", source_ref="synthetic")

    def test_initiator_before_store(self):
        store = object.__new__(RelationalCalibrationStore)
        with self.assertRaisesRegex(ValueError, PERSONAL_RC_INITIATION_ERROR):
            store.classify_initiator(relation_id="synthetic", actor_sequence=[],
                source_controlled={"initiation_basis": "personal_rc_initiation"})

    def test_reinitiation_before_store(self):
        store = object.__new__(RelationalCalibrationStore)
        with self.assertRaisesRegex(ValueError, PERSONAL_RC_INITIATION_ERROR):
            store.classify_reinitiation(relation_id="synthetic", prior_episode_event_ids=[],
                return_episode_event_ids=[], separation_semantics={"initiation_basis": "personal_rc_initiation"})

    def test_generic_and_cycle(self):
        row = {"metric_key": "initiation", "gate_effect": "blocked"}
        row["metadata"] = row
        self.assertFalse(personal_rc_initiation_provenance("RC Initiation", provenance=row))
        require_offline_ui_telemetry(provenance=row)


if __name__ == "__main__":
    unittest.main()
