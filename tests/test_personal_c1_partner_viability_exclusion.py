"""CAP-315: synthetic declared personal C1 viability authority exclusion."""
import unittest
from services.ingest.msc_source_tier import (
    PERSONAL_C1_PARTNER_VIABILITY_ERROR, personal_c1_partner_viability_provenance, require_offline_ui_telemetry,
    PERSONAL_C_TO_D_STAGE_ERROR,
)
from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, merge_channel_events,
)
from services.relational.msc_relational_calibration_overlay import RelationalCalibrationOverlay
from services.relational.msc_selection_orthogonality import SelectionOrthogonalityEngine


class PersonalC1ViabilityTests(unittest.TestCase):
    def test_declared_label(self):
        for label in ("C1 active partner-viability evaluation", "PartnerViabilityEvaluation", "personal_c1_partner_viability"):
            with self.assertRaisesRegex(ValueError, PERSONAL_C1_PARTNER_VIABILITY_ERROR):
                require_offline_ui_telemetry(label)

    def test_nested_schema_and_key(self):
        for row in ({"schema": "MSC-PERSONAL-C1-PARTNER-VIABILITY-1.0"}, {"PartnerViabilityEvaluation": None}):
            with self.assertRaisesRegex(ValueError, PERSONAL_C1_PARTNER_VIABILITY_ERROR):
                require_offline_ui_telemetry(provenance={"metadata": row})

    def test_decoder_paths(self):
        for fn in (decode_packet, decode_interaction_observation, lambda row: merge_channel_events([row])):
            with self.assertRaisesRegex(ValueError, PERSONAL_C1_PARTNER_VIABILITY_ERROR):
                fn({"viability_basis": "personal_c1_partner_viability"})

    def test_overlay_before_store(self):
        engine = object.__new__(RelationalCalibrationOverlay)
        with self.assertRaisesRegex(ValueError, PERSONAL_C1_PARTNER_VIABILITY_ERROR):
            engine.set_overlay(relation_id="synthetic", node_key="REL",
                coordinate_key="PartnerViabilityEvaluation",
                operational_center=0, calibration_center=0, calibration_tolerance=0,
                sensor_status="CALIBRATED", measurement_architecture="manual",
                source_kind="document", source_ref="synthetic")

    def test_selection_domain_before_store(self):
        engine = object.__new__(SelectionOrthogonalityEngine)
        with self.assertRaisesRegex(ValueError, PERSONAL_C1_PARTNER_VIABILITY_ERROR):
            engine.evaluate(relation_id="synthetic", domain_key="personal_c1_partner_viability",
                horizon_kind="current")

    def test_selection_evidence_before_store(self):
        engine = object.__new__(SelectionOrthogonalityEngine)
        with self.assertRaisesRegex(ValueError, PERSONAL_C1_PARTNER_VIABILITY_ERROR):
            engine.evaluate(relation_id="synthetic", domain_key="REL",
                horizon_kind="historical", selection_evidence=[{"viability_basis": "personal_c1_partner_viability"}])

    def test_generic_and_cycle(self):
        row = {"stage": "C1", "classification": "workflow", "gate_effect": "blocked"}
        row["metadata"] = row
        self.assertFalse(personal_c1_partner_viability_provenance("C1", provenance=row))
        require_offline_ui_telemetry(provenance=row)

    def test_prior_guard_distinct(self):
        self.assertFalse(personal_c1_partner_viability_provenance("personal_c_to_d_stage"))
        with self.assertRaisesRegex(ValueError, PERSONAL_C_TO_D_STAGE_ERROR):
            require_offline_ui_telemetry("personal_c_to_d_stage")


if __name__ == "__main__":
    unittest.main()
