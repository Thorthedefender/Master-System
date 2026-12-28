"""CAP-311: synthetic declared personal escalation calibration exclusion."""
import unittest
from services.ingest.msc_source_tier import (
    PERSONAL_RC_ESCALATION_ERROR, personal_rc_escalation_provenance, require_offline_ui_telemetry,
    PERSONAL_RC_INITIATION_ERROR,
)
from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, merge_channel_events,
)
from services.relational.msc_relational_calibration_overlay import RelationalCalibrationOverlay
from services.relational.msc_relational_calibration_store import RelationalCalibrationStore


class PersonalRCEscalationTests(unittest.TestCase):
    def test_declared_label(self):
        for label in ("RC Escalation = 1 / INSTALLED", "personal_rc_escalation"):
            with self.assertRaisesRegex(ValueError, PERSONAL_RC_ESCALATION_ERROR):
                require_offline_ui_telemetry(label)

    def test_nested_schema(self):
        with self.assertRaisesRegex(ValueError, PERSONAL_RC_ESCALATION_ERROR):
            require_offline_ui_telemetry(provenance={"metadata": {"schema": "MSC-PERSONAL-RC-ESCALATION-1.0"}})

    def test_decoder_paths(self):
        for fn in (decode_packet, decode_interaction_observation, lambda row: merge_channel_events([row])):
            with self.assertRaisesRegex(ValueError, PERSONAL_RC_ESCALATION_ERROR):
                fn({"escalation_basis": "personal_rc_escalation"})

    def test_overlay_before_store(self):
        engine = object.__new__(RelationalCalibrationOverlay)
        with self.assertRaisesRegex(ValueError, PERSONAL_RC_ESCALATION_ERROR):
            engine.set_overlay(relation_id="synthetic", node_key="RC", coordinate_key="escalation",
                operational_center=0, calibration_center=0, calibration_tolerance=0,
                sensor_status="CALIBRATED", measurement_architecture="manual",
                source_kind="personal_rc_escalation", source_ref="synthetic")

    def test_native_before_store(self):
        store = object.__new__(RelationalCalibrationStore)
        with self.assertRaisesRegex(ValueError, PERSONAL_RC_ESCALATION_ERROR):
            store.classify_escalation(relation_id="synthetic", prior_assessment_id="prior",
                current_assessment_id="current",
                directionality_semantics={"escalation_basis": "personal_rc_escalation"})

    def test_generic_and_cycle(self):
        row = {"metric_key": "escalation", "gate_effect": "blocked"}
        row["metadata"] = row
        self.assertFalse(personal_rc_escalation_provenance("RC Escalation", provenance=row))
        require_offline_ui_telemetry(provenance=row)

    def test_initiation_guard_distinct(self):
        self.assertFalse(personal_rc_escalation_provenance("personal_rc_initiation"))
        with self.assertRaisesRegex(ValueError, PERSONAL_RC_INITIATION_ERROR):
            require_offline_ui_telemetry("personal_rc_initiation")


if __name__ == "__main__":
    unittest.main()
