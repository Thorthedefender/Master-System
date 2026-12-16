"""CAP-294: declared icon-only calibration exclusion; synthetic inputs only."""
import unittest
from unittest.mock import Mock

from services.ingest.msc_source_tier import (
    HALO_ICON_ONLY_ERROR, halo_icon_only_provenance, require_offline_ui_telemetry,
)
from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, merge_channel_events,
)
from services.relational.msc_relational_calibration_overlay import RelationalCalibrationOverlay


class HaloIconOnlyExclusionTests(unittest.TestCase):
    def test_declared_labels(self):
        for label in ("Halo icon only", "halo_only_reciprocity", "halo_sticker_specificity"):
            self.assertTrue(halo_icon_only_provenance(label))
            with self.assertRaisesRegex(ValueError, HALO_ICON_ONLY_ERROR):
                require_offline_ui_telemetry(label)

    def test_nested_declared_schema_and_cycle(self):
        row = {"metadata": {"coverage": {"schema": "MSC-HALO-ICON-ONLY-1.0"}}}
        row["metadata"]["decoder"] = row
        self.assertTrue(halo_icon_only_provenance(provenance=row))
        with self.assertRaisesRegex(ValueError, HALO_ICON_ONLY_ERROR):
            require_offline_ui_telemetry(provenance=row)

    def test_decoder_paths(self):
        for fn in (decode_packet, decode_interaction_observation,
                   lambda row: merge_channel_events([row])):
            with self.assertRaisesRegex(ValueError, HALO_ICON_ONLY_ERROR):
                fn({"reciprocity_basis": "halo_icon_only"})

    def test_plain_sticker_and_text_not_classified(self):
        row = {"text": "halo icon only", "source_kind": "message", "sticker": "halo"}
        self.assertFalse(halo_icon_only_provenance(provenance=row))
        require_offline_ui_telemetry(provenance=row)

    def test_overlay_rejection_precedes_store_access(self):
        overlay = object.__new__(RelationalCalibrationOverlay)
        overlay.store = Mock()
        with self.assertRaisesRegex(ValueError, HALO_ICON_ONLY_ERROR):
            overlay.set_overlay(relation_id="fixture", node_key="R", coordinate_key="fixture",
                                operational_center=0, calibration_center=0,
                                calibration_tolerance=0, sensor_status="TAPED",
                                measurement_architecture="fixture",
                                source_kind="halo_icon_only", source_ref="fixture")
        self.assertEqual(overlay.store.mock_calls, [])


if __name__ == "__main__":
    unittest.main()
