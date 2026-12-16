"""CAP-298: synthetic declared personal flow-depth exclusion."""
import unittest
from unittest.mock import Mock

from services.ingest.msc_source_tier import (
    FLOW_DEPTH_FRONTIER_ERROR, flow_depth_frontier_provenance,
    require_offline_ui_telemetry,
)
from services.relational.msc_inspectable_depth import InspectableDepthEngine
from services.relational.msc_frontier_model import FrontierModelEngine
from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, merge_channel_events,
)


class FlowDepthFrontierExclusionTests(unittest.TestCase):
    def test_declared_labels(self):
        for label in ("D_flow", "D_flow depth frontier", "personal flow depth frontier"):
            self.assertTrue(flow_depth_frontier_provenance(label))
            with self.assertRaisesRegex(ValueError, FLOW_DEPTH_FRONTIER_ERROR):
                require_offline_ui_telemetry(label)

    def test_nested_fields_and_schema(self):
        for row in ({"metadata": {"D_flow": None}},
                    {"coverage": {"schema": "MSC-PERSONAL-FLOW-DEPTH-FRONTIER-1.0"}}):
            with self.assertRaisesRegex(ValueError, FLOW_DEPTH_FRONTIER_ERROR):
                require_offline_ui_telemetry(provenance=row)

    def test_decoder_paths(self):
        for fn in (decode_packet, decode_interaction_observation,
                   lambda row: merge_channel_events([row])):
            with self.assertRaisesRegex(ValueError, FLOW_DEPTH_FRONTIER_ERROR):
                fn({"depth_basis": "D_flow"})

    def test_generic_live_flow_and_text_unaffected(self):
        row = {"text": "D_flow", "depth_class": "LIVE_FLOW",
               "frontier_lane": "fixture", "domain_key": "fixture"}
        self.assertFalse(flow_depth_frontier_provenance(provenance=row))
        require_offline_ui_telemetry(provenance=row)

    def test_depth_entry_rejects_before_store_access(self):
        engine = object.__new__(InspectableDepthEngine)
        engine.store = Mock()
        for horizon in ("current", "historical"):
            for domain, events in (("D_flow", []),
                                   ("fixture", [{"metadata": {"D_flow": 1}}])):
                with self.assertRaisesRegex(ValueError, FLOW_DEPTH_FRONTIER_ERROR):
                    engine.evaluate(relation_id="fixture", domain_key=domain,
                                    horizon_kind=horizon, domain_events=events)
        self.assertEqual(engine.store.mock_calls, [])

    def test_frontier_entry_rejects_before_store_access(self):
        engine = object.__new__(FrontierModelEngine)
        engine.store = Mock()
        for lane, records in (("D_flow", []),
                              ("fixture", [{"frontier_lane": "D_flow"}])):
            with self.assertRaisesRegex(ValueError, FLOW_DEPTH_FRONTIER_ERROR):
                engine.evaluate(relation_id="fixture", domain_key="R",
                                frontier_lane=lane, frontier_records=records)
        self.assertEqual(engine.store.mock_calls, [])

    def test_cycles_and_adjacent_frontiers(self):
        row = {"frontier_kind": "D_selectable"}
        row["metadata"] = row
        self.assertFalse(flow_depth_frontier_provenance(provenance=row))


if __name__ == "__main__":
    unittest.main()
