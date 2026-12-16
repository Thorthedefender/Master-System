"""CAP-306: synthetic declared personal recalibration exclusion."""
import unittest

from services.ingest.msc_source_tier import (
    PERSONAL_RECALIBRATION_ERROR, personal_recalibration_provenance,
    require_offline_ui_telemetry,
)
from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, merge_channel_events,
)
from services.relational.msc_relational_calibration_overlay import RelationalCalibrationOverlay


class PersonalRecalibrationTests(unittest.TestCase):
    def test_declared_source(self):
        for label in ("Sept. 29 high-receive/agency recalibration",
                      "GE_Official_Live_Calibration_2026-09-29.md"):
            with self.assertRaisesRegex(ValueError, PERSONAL_RECALIBRATION_ERROR):
                require_offline_ui_telemetry(label)

    def test_nested_source(self):
        with self.assertRaisesRegex(ValueError, PERSONAL_RECALIBRATION_ERROR):
            require_offline_ui_telemetry(provenance={"metadata": {
                "schema": "MSC-PERSONAL-RECALIBRATION-1.0"}})

    def test_decoder_paths(self):
        for fn in (decode_packet, decode_interaction_observation,
                   lambda row: merge_channel_events([row])):
            with self.assertRaisesRegex(ValueError, PERSONAL_RECALIBRATION_ERROR):
                fn({"source_kind": "personal_high_receive_agency_recalibration"})

    def test_overlay_before_store(self):
        engine = object.__new__(RelationalCalibrationOverlay)
        with self.assertRaisesRegex(ValueError, PERSONAL_RECALIBRATION_ERROR):
            engine.set_overlay(relation_id="synthetic", node_key="R",
                coordinate_key="traffic", operational_center=1,
                calibration_center=1, calibration_tolerance=0,
                sensor_status="CALIBRATED", measurement_architecture="manual",
                source_kind="document", source_ref="GE_Official_Live_Calibration_2026-09-29.md")

    def test_generic_calibration_unchanged(self):
        row = {"source_kind": "manual", "calibration_basis": "instrument",
               "gate_effect": "blocked"}
        self.assertFalse(personal_recalibration_provenance(provenance=row))

    def test_cycle(self):
        row = {}
        row["metadata"] = row
        self.assertFalse(personal_recalibration_provenance(provenance=row))


if __name__ == "__main__":
    unittest.main()
