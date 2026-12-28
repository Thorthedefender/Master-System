"""CAP-301: synthetic declared personal enacted-depth exclusion."""
import unittest
from unittest.mock import Mock

from services.ingest.msc_source_tier import (
    ENACTED_DEPTH_FRONTIER_ERROR, enacted_depth_frontier_provenance,
    require_offline_ui_telemetry,
)
from services.relational.msc_inspectable_depth import InspectableDepthEngine
from services.relational.msc_frontier_model import FrontierModelEngine
from services.relational.msc_enactment_orthogonality import EnactmentOrthogonalityEngine
from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, merge_channel_events,
)


class EnactedDepthFrontierExclusionTests(unittest.TestCase):
    def test_declared_labels(self):
        for label in ("D_enacted", "D_enacted depth frontier",
                      "personal enacted depth frontier"):
            self.assertTrue(enacted_depth_frontier_provenance(label))
            with self.assertRaisesRegex(ValueError, ENACTED_DEPTH_FRONTIER_ERROR):
                require_offline_ui_telemetry(label)

    def test_nested_fields_and_schema(self):
        for row in ({"metadata": {"D_enacted": None}},
                    {"coverage": {"schema": "MSC-PERSONAL-ENACTED-DEPTH-FRONTIER-1.0"}}):
            with self.assertRaisesRegex(ValueError, ENACTED_DEPTH_FRONTIER_ERROR):
                require_offline_ui_telemetry(provenance=row)

    def test_decoder_paths(self):
        for fn in (decode_packet, decode_interaction_observation,
                   lambda row: merge_channel_events([row])):
            with self.assertRaisesRegex(ValueError, ENACTED_DEPTH_FRONTIER_ERROR):
                fn({"depth_basis": "D_enacted"})

    def test_generic_records_and_text_unaffected(self):
        row = {"text": "D_enacted", "depth_class": "LIVE_FLOW",
               "frontier_lane": "fixture", "domain_key": "fixture"}
        self.assertFalse(enacted_depth_frontier_provenance(provenance=row))
        require_offline_ui_telemetry(provenance=row)

    def test_depth_entry_rejects_before_store_access(self):
        engine = object.__new__(InspectableDepthEngine)
        engine.store = Mock()
        for horizon in ("current", "historical"):
            for domain, events in (("D_enacted", []),
                                   ("fixture", [{"metadata": {"D_enacted": 1}}])):
                with self.assertRaisesRegex(ValueError, ENACTED_DEPTH_FRONTIER_ERROR):
                    engine.evaluate(relation_id="fixture", domain_key=domain,
                                    horizon_kind=horizon, domain_events=events)
        self.assertEqual(engine.store.mock_calls, [])

    def test_frontier_entry_rejects_before_store_access(self):
        engine = object.__new__(FrontierModelEngine)
        engine.store = Mock()
        for lane, records in (("D_enacted", []),
                              ("fixture", [{"frontier_lane": "D_enacted"}])):
            with self.assertRaisesRegex(ValueError, ENACTED_DEPTH_FRONTIER_ERROR):
                engine.evaluate(relation_id="fixture", domain_key="R",
                                frontier_lane=lane, frontier_records=records)
        self.assertEqual(engine.store.mock_calls, [])

    def test_enactment_entry_rejects_before_store_access(self):
        engine = object.__new__(EnactmentOrthogonalityEngine)
        engine.store = Mock()
        for horizon in ("current", "historical"):
            for domain, records in (("D_enacted", []),
                                    ("fixture", [{"metadata": {"D_enacted": 1}}])):
                with self.assertRaisesRegex(ValueError, ENACTED_DEPTH_FRONTIER_ERROR):
                    engine.evaluate(relation_id="fixture", domain_key=domain,
                                    horizon_kind=horizon, enactment_evidence=records)
        self.assertEqual(engine.store.mock_calls, [])

    def test_cycles_and_adjacent_frontiers(self):
        for label in ("D_selectable", "D_selected", "D_observable"):
            row = {"frontier_kind": label}
            row["metadata"] = row
            self.assertFalse(enacted_depth_frontier_provenance(provenance=row))


if __name__ == "__main__":
    unittest.main()
