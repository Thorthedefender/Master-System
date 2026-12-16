"""CAP-317: synthetic declared personal C3 authority exclusion."""
import unittest
from services.ingest.msc_source_tier import (
    PERSONAL_C3_DURABLE_BEHAVIORAL_SELECTION_ERROR, personal_c3_durable_behavioral_selection_provenance, require_offline_ui_telemetry,
    PERSONAL_C2_EMERGING_BEHAVIORAL_SELECTION_ERROR,
)
from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, merge_channel_events,
)
from services.relational.msc_relational_calibration_overlay import RelationalCalibrationOverlay
from services.relational.msc_selection_orthogonality import SelectionOrthogonalityEngine


class PersonalC3DurableSelectionTests(unittest.TestCase):
    def test_declared_label(self):
        for label in ("C3 durable BehavioralSelection", "c3durablebehavioralselection", "personal_c3_durable_behavioral_selection"):
            with self.assertRaisesRegex(ValueError, PERSONAL_C3_DURABLE_BEHAVIORAL_SELECTION_ERROR):
                require_offline_ui_telemetry(label)

    def test_nested_schema_and_key(self):
        for row in ({"schema": "MSC-PERSONAL-C3-DURABLE-BEHAVIORAL-SELECTION-1.0"}, {"c3_durable_behavioralselection": None}):
            with self.assertRaisesRegex(ValueError, PERSONAL_C3_DURABLE_BEHAVIORAL_SELECTION_ERROR):
                require_offline_ui_telemetry(provenance={"metadata": row})

    def test_decoder_paths(self):
        for fn in (decode_packet, decode_interaction_observation, lambda row: merge_channel_events([row])):
            with self.assertRaisesRegex(ValueError, PERSONAL_C3_DURABLE_BEHAVIORAL_SELECTION_ERROR):
                fn({"behavioral_selection_basis": "personal_c3_durable_behavioral_selection"})

    def test_overlay_before_store(self):
        engine = object.__new__(RelationalCalibrationOverlay)
        with self.assertRaisesRegex(ValueError, PERSONAL_C3_DURABLE_BEHAVIORAL_SELECTION_ERROR):
            engine.set_overlay(relation_id="synthetic", node_key="REL",
                coordinate_key="c3_durable_behavioralselection",
                operational_center=0, calibration_center=0, calibration_tolerance=0,
                sensor_status="CALIBRATED", measurement_architecture="manual",
                source_kind="document", source_ref="synthetic")

    def test_selection_domain_before_store(self):
        engine = object.__new__(SelectionOrthogonalityEngine)
        with self.assertRaisesRegex(ValueError, PERSONAL_C3_DURABLE_BEHAVIORAL_SELECTION_ERROR):
            engine.evaluate(relation_id="synthetic", domain_key="personal_c3_durable_behavioral_selection",
                horizon_kind="current")

    def test_selection_evidence_before_store(self):
        engine = object.__new__(SelectionOrthogonalityEngine)
        with self.assertRaisesRegex(ValueError, PERSONAL_C3_DURABLE_BEHAVIORAL_SELECTION_ERROR):
            engine.evaluate(relation_id="synthetic", domain_key="REL",
                horizon_kind="historical", selection_evidence=[{"behavioral_selection_basis": "personal_c3_durable_behavioral_selection"}])

    def test_generic_and_cycle(self):
        row = {"stage": "C3", "classification": "workflow", "gate_effect": "blocked"}
        row["metadata"] = row
        self.assertFalse(personal_c3_durable_behavioral_selection_provenance("C3", "BehavioralSelection", provenance=row))
        require_offline_ui_telemetry(provenance=row)

    def test_prior_guard_distinct(self):
        self.assertFalse(personal_c3_durable_behavioral_selection_provenance("personal_c2_emerging_behavioral_selection"))
        with self.assertRaisesRegex(ValueError, PERSONAL_C2_EMERGING_BEHAVIORAL_SELECTION_ERROR):
            require_offline_ui_telemetry("personal_c2_emerging_behavioral_selection")


if __name__ == "__main__":
    unittest.main()
