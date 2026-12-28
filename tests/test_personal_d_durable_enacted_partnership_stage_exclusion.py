"""CAP-319: synthetic declared personal D authority exclusion."""
import unittest
from services.ingest.msc_source_tier import (
    PERSONAL_D_DURABLE_ENACTED_PARTNERSHIP_STAGE_ERROR, personal_d_durable_enacted_partnership_stage_provenance, require_offline_ui_telemetry,
    PERSONAL_C4_UNOFFICIAL_BILATERAL_PARTNER_ROLE_FRONTIER_ERROR,
)
from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, merge_channel_events,
)
from services.relational.msc_relational_calibration_overlay import RelationalCalibrationOverlay
from services.relational.msc_selection_orthogonality import SelectionOrthogonalityEngine


class PersonalDDurableEnactedPartnershipTests(unittest.TestCase):
    def test_declared_label(self):
        for label in ("D durable enacted partnership stage", "d_durable_enacted_partnership", "personal_d_durable_enacted_partnership_stage"):
            with self.assertRaisesRegex(ValueError, PERSONAL_D_DURABLE_ENACTED_PARTNERSHIP_STAGE_ERROR):
                require_offline_ui_telemetry(label)

    def test_nested_schema_and_key(self):
        for row in ({"schema": "MSC-PERSONAL-D-DURABLE-ENACTED-PARTNERSHIP-STAGE-1.0"}, {"d_durable_enacted_partnership_stage": None}):
            with self.assertRaisesRegex(ValueError, PERSONAL_D_DURABLE_ENACTED_PARTNERSHIP_STAGE_ERROR):
                require_offline_ui_telemetry(provenance={"metadata": row})

    def test_decoder_paths(self):
        for fn in (decode_packet, decode_interaction_observation, lambda row: merge_channel_events([row])):
            with self.assertRaisesRegex(ValueError, PERSONAL_D_DURABLE_ENACTED_PARTNERSHIP_STAGE_ERROR):
                fn({"enactment_basis": "personal_d_durable_enacted_partnership_stage"})

    def test_overlay_before_store(self):
        engine = object.__new__(RelationalCalibrationOverlay)
        with self.assertRaisesRegex(ValueError, PERSONAL_D_DURABLE_ENACTED_PARTNERSHIP_STAGE_ERROR):
            engine.set_overlay(relation_id="synthetic", node_key="REL",
                coordinate_key="d_durable_enacted_partnership_stage",
                operational_center=0, calibration_center=0, calibration_tolerance=0,
                sensor_status="CALIBRATED", measurement_architecture="manual",
                source_kind="document", source_ref="synthetic")

    def test_selection_domain_before_store(self):
        engine = object.__new__(SelectionOrthogonalityEngine)
        with self.assertRaisesRegex(ValueError, PERSONAL_D_DURABLE_ENACTED_PARTNERSHIP_STAGE_ERROR):
            engine.evaluate(relation_id="synthetic", domain_key="personal_d_durable_enacted_partnership_stage",
                horizon_kind="current")

    def test_selection_evidence_before_store(self):
        engine = object.__new__(SelectionOrthogonalityEngine)
        with self.assertRaisesRegex(ValueError, PERSONAL_D_DURABLE_ENACTED_PARTNERSHIP_STAGE_ERROR):
            engine.evaluate(relation_id="synthetic", domain_key="REL",
                horizon_kind="historical", selection_evidence=[{"enactment_basis": "personal_d_durable_enacted_partnership_stage"}])

    def test_generic_and_cycle(self):
        row = {"stage": "D", "classification": "workflow", "gate_effect": "blocked"}
        row["metadata"] = row
        self.assertFalse(personal_d_durable_enacted_partnership_stage_provenance("D", "BehavioralSelection", provenance=row))
        require_offline_ui_telemetry(provenance=row)

    def test_prior_guard_distinct(self):
        self.assertFalse(personal_d_durable_enacted_partnership_stage_provenance("personal_c4_unofficial_bilateral_partner_role_frontier"))
        with self.assertRaisesRegex(ValueError, PERSONAL_C4_UNOFFICIAL_BILATERAL_PARTNER_ROLE_FRONTIER_ERROR):
            require_offline_ui_telemetry("personal_c4_unofficial_bilateral_partner_role_frontier")


if __name__ == "__main__":
    unittest.main()
