"""CAP-318: synthetic declared personal C4 authority exclusion."""
import unittest
from services.ingest.msc_source_tier import (
    PERSONAL_C4_UNOFFICIAL_BILATERAL_PARTNER_ROLE_FRONTIER_ERROR, personal_c4_unofficial_bilateral_partner_role_frontier_provenance, require_offline_ui_telemetry,
    PERSONAL_C3_DURABLE_BEHAVIORAL_SELECTION_ERROR,
)
from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, merge_channel_events,
)
from services.relational.msc_relational_calibration_overlay import RelationalCalibrationOverlay
from services.relational.msc_selection_orthogonality import SelectionOrthogonalityEngine


class PersonalC4PartnerRoleFrontierTests(unittest.TestCase):
    def test_declared_label(self):
        for label in ("C4 unofficial bilateral partner-role frontier", "c4unofficialbilateralpartnerrolefrontier", "personal_c4_unofficial_bilateral_partner_role_frontier"):
            with self.assertRaisesRegex(ValueError, PERSONAL_C4_UNOFFICIAL_BILATERAL_PARTNER_ROLE_FRONTIER_ERROR):
                require_offline_ui_telemetry(label)

    def test_nested_schema_and_key(self):
        for row in ({"schema": "MSC-PERSONAL-C4-UNOFFICIAL-BILATERAL-PARTNER-ROLE-FRONTIER-1.0"}, {"c4_unofficial_bilateral_partner_role_frontier": None}):
            with self.assertRaisesRegex(ValueError, PERSONAL_C4_UNOFFICIAL_BILATERAL_PARTNER_ROLE_FRONTIER_ERROR):
                require_offline_ui_telemetry(provenance={"metadata": row})

    def test_decoder_paths(self):
        for fn in (decode_packet, decode_interaction_observation, lambda row: merge_channel_events([row])):
            with self.assertRaisesRegex(ValueError, PERSONAL_C4_UNOFFICIAL_BILATERAL_PARTNER_ROLE_FRONTIER_ERROR):
                fn({"partner_role_basis": "personal_c4_unofficial_bilateral_partner_role_frontier"})

    def test_overlay_before_store(self):
        engine = object.__new__(RelationalCalibrationOverlay)
        with self.assertRaisesRegex(ValueError, PERSONAL_C4_UNOFFICIAL_BILATERAL_PARTNER_ROLE_FRONTIER_ERROR):
            engine.set_overlay(relation_id="synthetic", node_key="REL",
                coordinate_key="c4_unofficial_bilateral_partner_role_frontier",
                operational_center=0, calibration_center=0, calibration_tolerance=0,
                sensor_status="CALIBRATED", measurement_architecture="manual",
                source_kind="document", source_ref="synthetic")

    def test_selection_domain_before_store(self):
        engine = object.__new__(SelectionOrthogonalityEngine)
        with self.assertRaisesRegex(ValueError, PERSONAL_C4_UNOFFICIAL_BILATERAL_PARTNER_ROLE_FRONTIER_ERROR):
            engine.evaluate(relation_id="synthetic", domain_key="personal_c4_unofficial_bilateral_partner_role_frontier",
                horizon_kind="current")

    def test_selection_evidence_before_store(self):
        engine = object.__new__(SelectionOrthogonalityEngine)
        with self.assertRaisesRegex(ValueError, PERSONAL_C4_UNOFFICIAL_BILATERAL_PARTNER_ROLE_FRONTIER_ERROR):
            engine.evaluate(relation_id="synthetic", domain_key="REL",
                horizon_kind="historical", selection_evidence=[{"partner_role_basis": "personal_c4_unofficial_bilateral_partner_role_frontier"}])

    def test_generic_and_cycle(self):
        row = {"stage": "C4", "classification": "workflow", "gate_effect": "blocked"}
        row["metadata"] = row
        self.assertFalse(personal_c4_unofficial_bilateral_partner_role_frontier_provenance("C4", "BehavioralSelection", provenance=row))
        require_offline_ui_telemetry(provenance=row)

    def test_prior_guard_distinct(self):
        self.assertFalse(personal_c4_unofficial_bilateral_partner_role_frontier_provenance("personal_c3_durable_behavioral_selection"))
        with self.assertRaisesRegex(ValueError, PERSONAL_C3_DURABLE_BEHAVIORAL_SELECTION_ERROR):
            require_offline_ui_telemetry("personal_c3_durable_behavioral_selection")


if __name__ == "__main__":
    unittest.main()
