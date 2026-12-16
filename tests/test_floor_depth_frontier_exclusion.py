"""CAP-302: synthetic declared personal floor-depth exclusion."""
import unittest
from unittest.mock import Mock

from services.ingest.msc_source_tier import (
    FLOOR_DEPTH_FRONTIER_ERROR, floor_depth_frontier_provenance,
    require_offline_ui_telemetry,
)
from services.relational.msc_inspectable_depth import InspectableDepthEngine
from services.relational.msc_frontier_model import FrontierModelEngine
from services.relational.msc_structural_floor_level import StructuralFloorLevelEngine
from services.relational.msc_floor_confidence import FloorConfidenceEngine
from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, merge_channel_events,
)


class FloorDepthFrontierExclusionTests(unittest.TestCase):
    def test_declared_labels(self):
        for label in ("D_floor", "D_floor depth frontier",
                      "personal floor depth frontier"):
            self.assertTrue(floor_depth_frontier_provenance(label))
            with self.assertRaisesRegex(ValueError, FLOOR_DEPTH_FRONTIER_ERROR):
                require_offline_ui_telemetry(label)

    def test_nested_fields_and_schema(self):
        for row in ({"metadata": {"D_floor": None}},
                    {"coverage": {"schema": "MSC-PERSONAL-FLOOR-DEPTH-FRONTIER-1.0"}}):
            with self.assertRaisesRegex(ValueError, FLOOR_DEPTH_FRONTIER_ERROR):
                require_offline_ui_telemetry(provenance=row)

    def test_decoder_paths(self):
        for fn in (decode_packet, decode_interaction_observation,
                   lambda row: merge_channel_events([row])):
            with self.assertRaisesRegex(ValueError, FLOOR_DEPTH_FRONTIER_ERROR):
                fn({"depth_basis": "D_floor"})

    def test_generic_records_and_text_unaffected(self):
        row = {"text": "D_floor", "depth_class": "FLOOR",
               "frontier_lane": "fixture", "domain_key": "fixture"}
        self.assertFalse(floor_depth_frontier_provenance(provenance=row))
        require_offline_ui_telemetry(provenance=row)

    def test_depth_entry_rejects_before_store_access(self):
        engine = object.__new__(InspectableDepthEngine)
        engine.store = Mock()
        for horizon in ("current", "historical"):
            for domain, events in (("D_floor", []),
                                   ("fixture", [{"metadata": {"D_floor": 1}}])):
                with self.assertRaisesRegex(ValueError, FLOOR_DEPTH_FRONTIER_ERROR):
                    engine.evaluate(relation_id="fixture", domain_key=domain,
                                    horizon_kind=horizon, domain_events=events)
        self.assertEqual(engine.store.mock_calls, [])

    def test_frontier_entry_rejects_before_store_access(self):
        engine = object.__new__(FrontierModelEngine)
        engine.store = Mock()
        for lane, records in (("D_floor", []),
                              ("fixture", [{"frontier_lane": "D_floor"}])):
            with self.assertRaisesRegex(ValueError, FLOOR_DEPTH_FRONTIER_ERROR):
                engine.evaluate(relation_id="fixture", domain_key="R",
                                frontier_lane=lane, frontier_records=records)
        self.assertEqual(engine.store.mock_calls, [])

    def test_floor_entries_reject_before_store_access(self):
        for cls in (StructuralFloorLevelEngine, FloorConfidenceEngine):
            engine = object.__new__(cls)
            engine.store = Mock()
            for node, coordinate in (("D_floor", "fixture"), ("R", "D_floor")):
                with self.assertRaisesRegex(ValueError, FLOOR_DEPTH_FRONTIER_ERROR):
                    engine.evaluate(relation_id="fixture", node_key=node,
                                    coordinate_key=coordinate)
            self.assertEqual(engine.store.mock_calls, [])

    def test_cycles_and_adjacent_frontiers(self):
        for label in ("D_enacted", "D_construction", "D_observable"):
            row = {"frontier_kind": label}
            row["metadata"] = row
            self.assertFalse(floor_depth_frontier_provenance(provenance=row))


if __name__ == "__main__":
    unittest.main()
