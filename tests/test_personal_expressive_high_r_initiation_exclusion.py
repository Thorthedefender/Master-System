"""CAP-313: synthetic declared expressive initiation authority exclusion."""
import unittest
from services.ingest.msc_source_tier import (
    PERSONAL_EXPRESSIVE_HIGH_R_INITIATION_ERROR, personal_expressive_high_r_initiation_provenance, require_offline_ui_telemetry,
    PERSONAL_HIGH_R_RECIPROCITY_ERROR,
)
from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, merge_channel_events,
)
from services.relational.msc_relational_calibration_overlay import RelationalCalibrationOverlay
from services.relational.msc_relational_calibration_store import RelationalCalibrationStore


class PersonalExpressiveHighRInitiationTests(unittest.TestCase):
    def test_declared_label(self):
        for label in ("Els_ExpressiveHighRInitiation = NOT ESTABLISHED", "personal_expressive_high_r_initiation"):
            with self.assertRaisesRegex(ValueError, PERSONAL_EXPRESSIVE_HIGH_R_INITIATION_ERROR):
                require_offline_ui_telemetry(label)

    def test_nested_schema(self):
        with self.assertRaisesRegex(ValueError, PERSONAL_EXPRESSIVE_HIGH_R_INITIATION_ERROR):
            require_offline_ui_telemetry(provenance={"metadata": {"schema": "MSC-PERSONAL-EXPRESSIVE-HIGH-R-INITIATION-1.0"}})

    def test_decoder_paths(self):
        for fn in (decode_packet, decode_interaction_observation, lambda row: merge_channel_events([row])):
            with self.assertRaisesRegex(ValueError, PERSONAL_EXPRESSIVE_HIGH_R_INITIATION_ERROR):
                fn({"initiation_basis": "personal_expressive_high_r_initiation"})

    def test_overlay_before_store(self):
        engine = object.__new__(RelationalCalibrationOverlay)
        with self.assertRaisesRegex(ValueError, PERSONAL_EXPRESSIVE_HIGH_R_INITIATION_ERROR):
            engine.set_overlay(relation_id="synthetic", node_key="R", coordinate_key="initiation",
                operational_center=0, calibration_center=0, calibration_tolerance=0,
                sensor_status="CALIBRATED", measurement_architecture="manual",
                source_kind="personal_expressive_high_r_initiation", source_ref="synthetic")

    def test_initiator_before_store(self):
        store = object.__new__(RelationalCalibrationStore)
        with self.assertRaisesRegex(ValueError, PERSONAL_EXPRESSIVE_HIGH_R_INITIATION_ERROR):
            store.classify_initiator(relation_id="synthetic", actor_sequence=[],
                source_controlled={"initiation_basis": "personal_expressive_high_r_initiation"})

    def test_reinitiation_before_store(self):
        store = object.__new__(RelationalCalibrationStore)
        with self.assertRaisesRegex(ValueError, PERSONAL_EXPRESSIVE_HIGH_R_INITIATION_ERROR):
            store.classify_reinitiation(relation_id="synthetic", prior_episode_event_ids=[],
                return_episode_event_ids=[], separation_semantics={"initiation_basis": "personal_expressive_high_r_initiation"})

    def test_generic_uncertainty_and_cycle(self):
        row = {"metric_key": "initiation", "status": "not established", "gate_effect": "blocked"}
        row["metadata"] = row
        self.assertFalse(personal_expressive_high_r_initiation_provenance("expressive_initiation", provenance=row))
        require_offline_ui_telemetry(provenance=row)

    def test_reciprocity_guard_distinct(self):
        self.assertFalse(personal_expressive_high_r_initiation_provenance("personal_high_r_reciprocity"))
        with self.assertRaisesRegex(ValueError, PERSONAL_HIGH_R_RECIPROCITY_ERROR):
            require_offline_ui_telemetry("personal_high_r_reciprocity")


if __name__ == "__main__":
    unittest.main()
