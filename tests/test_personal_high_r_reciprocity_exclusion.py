"""CAP-312: synthetic declared personal high-R reciprocity authority exclusion."""
import unittest
from services.ingest.msc_source_tier import (
    PERSONAL_HIGH_R_RECIPROCITY_ERROR, personal_high_r_reciprocity_provenance, require_offline_ui_telemetry,
    PERSONAL_RC_ESCALATION_ERROR,
)
from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, merge_channel_events,
)
from services.relational.msc_relational_calibration_overlay import RelationalCalibrationOverlay
from services.relational.msc_relational_calibration_store import RelationalCalibrationStore


class PersonalHighRReciprocityTests(unittest.TestCase):
    def test_declared_label(self):
        for label in ("Els_HighR_SameCodeReciprocity = NOT ESTABLISHED", "personal_high_r_reciprocity"):
            with self.assertRaisesRegex(ValueError, PERSONAL_HIGH_R_RECIPROCITY_ERROR):
                require_offline_ui_telemetry(label)

    def test_nested_schema(self):
        with self.assertRaisesRegex(ValueError, PERSONAL_HIGH_R_RECIPROCITY_ERROR):
            require_offline_ui_telemetry(provenance={"metadata": {"schema": "MSC-PERSONAL-HIGH-R-RECIPROCITY-1.0"}})

    def test_decoder_paths(self):
        for fn in (decode_packet, decode_interaction_observation, lambda row: merge_channel_events([row])):
            with self.assertRaisesRegex(ValueError, PERSONAL_HIGH_R_RECIPROCITY_ERROR):
                fn({"reciprocity_basis": "personal_high_r_reciprocity"})

    def test_overlay_before_store(self):
        engine = object.__new__(RelationalCalibrationOverlay)
        with self.assertRaisesRegex(ValueError, PERSONAL_HIGH_R_RECIPROCITY_ERROR):
            engine.set_overlay(relation_id="synthetic", node_key="R", coordinate_key="reciprocity",
                operational_center=0, calibration_center=0, calibration_tolerance=0,
                sensor_status="CALIBRATED", measurement_architecture="manual",
                source_kind="personal_high_r_reciprocity", source_ref="synthetic")

    def test_reciprocity_before_store(self):
        store = object.__new__(RelationalCalibrationStore)
        with self.assertRaisesRegex(ValueError, PERSONAL_HIGH_R_RECIPROCITY_ERROR):
            store.classify_reciprocity(relation_id="synthetic", probe_event_id="probe",
                response_semantics={"reciprocity_basis": "personal_high_r_reciprocity"})

    def test_receive_reciprocity_before_store(self):
        store = object.__new__(RelationalCalibrationStore)
        with self.assertRaisesRegex(ValueError, PERSONAL_HIGH_R_RECIPROCITY_ERROR):
            store.classify_receive_reciprocity(relation_id="synthetic",
                reciprocity_classification_id="synthetic",
                receive_semantics={"reciprocity_basis": "personal_high_r_reciprocity"})

    def test_generic_uncertainty_and_cycle(self):
        row = {"metric_key": "reciprocity", "status": "not established", "gate_effect": "blocked"}
        row["metadata"] = row
        self.assertFalse(personal_high_r_reciprocity_provenance("same_code_reciprocity", provenance=row))
        require_offline_ui_telemetry(provenance=row)

    def test_escalation_guard_distinct(self):
        self.assertFalse(personal_high_r_reciprocity_provenance("personal_rc_escalation"))
        with self.assertRaisesRegex(ValueError, PERSONAL_RC_ESCALATION_ERROR):
            require_offline_ui_telemetry("personal_rc_escalation")


if __name__ == "__main__":
    unittest.main()
