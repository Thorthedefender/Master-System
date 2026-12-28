"""CAP-297: synthetic declared personal depth-frontier exclusion."""
import unittest
from unittest.mock import Mock

from services.ingest.msc_source_tier import (
    OBSERVABLE_DEPTH_FRONTIER_ERROR, observable_depth_frontier_provenance,
    require_offline_ui_telemetry,
)
from services.relational.msc_inspectable_depth import InspectableDepthEngine
from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, merge_channel_events,
)


class ObservableDepthFrontierExclusionTests(unittest.TestCase):
    def test_declared_labels(self):
        for label in ("D_observable", "D_inspection", "D_observable depth frontier"):
            self.assertTrue(observable_depth_frontier_provenance(label))
            with self.assertRaisesRegex(ValueError, OBSERVABLE_DEPTH_FRONTIER_ERROR):
                require_offline_ui_telemetry(label)

    def test_nested_declared_fields_and_schema(self):
        for row in ({"metadata": {"D_observable": None}},
                    {"coverage": {"schema": "MSC-PERSONAL-OBSERVABLE-DEPTH-FRONTIER-1.0"}}):
            with self.assertRaisesRegex(ValueError, OBSERVABLE_DEPTH_FRONTIER_ERROR):
                require_offline_ui_telemetry(provenance=row)

    def test_decoder_paths(self):
        for fn in (decode_packet, decode_interaction_observation,
                   lambda row: merge_channel_events([row])):
            with self.assertRaisesRegex(ValueError, OBSERVABLE_DEPTH_FRONTIER_ERROR):
                fn({"depth_basis": "D_observable"})

    def test_generic_inspectable_depth_and_plain_text_unaffected(self):
        row = {"text": "D_observable", "depth_class": "TRACE_DIAGNOSTIC",
               "inspectable_depth": "fixture", "domain_key": "fixture"}
        self.assertFalse(observable_depth_frontier_provenance(provenance=row))
        require_offline_ui_telemetry(provenance=row)

    def test_native_exclusion_before_store_access(self):
        engine = object.__new__(InspectableDepthEngine)
        engine.store = Mock()
        for horizon in ("current", "historical"):
            for domain, events in (("D_observable", []),
                                   ("fixture", [{"metadata": {"D_inspection": 1}}])):
                with self.assertRaisesRegex(ValueError, OBSERVABLE_DEPTH_FRONTIER_ERROR):
                    engine.evaluate(relation_id="fixture", domain_key=domain,
                                    horizon_kind=horizon, domain_events=events)
        self.assertEqual(engine.store.mock_calls, [])

    def test_cycles_bounded_and_other_frontiers_not_classified(self):
        row = {"frontier_kind": "D_flow"}
        row["metadata"] = row
        self.assertFalse(observable_depth_frontier_provenance(provenance=row))


if __name__ == "__main__":
    unittest.main()
