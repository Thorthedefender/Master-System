"""CAP-295: synthetic declared personal-prior exclusion."""
import unittest
from unittest.mock import Mock

from services.ingest.msc_source_tier import (
    ATTENTION_ALLOCATION_PRIOR_ERROR, attention_allocation_prior_provenance,
    require_offline_ui_telemetry,
)
from services.relational.msc_context_manual_engine import ContextManualEngine
from services.relational.msc_dyadic_attention_priority_candidate import (
    DyadicAttentionPriorityCandidateEngine,
)
from services.relational.msc_interaction_decoder import (
    decode_packet, decode_interaction_observation, merge_channel_events,
)


class AttentionAllocationPriorExclusionTests(unittest.TestCase):
    def test_declared_labels_and_prefixed_context(self):
        for label in ("Interaction-priority / attention-allocation candidate prior",
                      "attention_allocation_prior",
                      "dyadic_attention_priority.attention_allocation_prior"):
            self.assertTrue(attention_allocation_prior_provenance(label))
            with self.assertRaisesRegex(ValueError, ATTENTION_ALLOCATION_PRIOR_ERROR):
                require_offline_ui_telemetry(label)

    def test_nested_declared_schema_and_cycle(self):
        row = {"value": {"metadata": {"schema": "MSC-ATTENTION-ALLOCATION-PRIOR-1.0"}}}
        row["value"]["coverage"] = row
        self.assertTrue(attention_allocation_prior_provenance(provenance=row))
        with self.assertRaisesRegex(ValueError, ATTENTION_ALLOCATION_PRIOR_ERROR):
            require_offline_ui_telemetry(provenance=row)

    def test_decoder_paths(self):
        for fn in (decode_packet, decode_interaction_observation,
                   lambda row: merge_channel_events([row])):
            with self.assertRaisesRegex(ValueError, ATTENTION_ALLOCATION_PRIOR_ERROR):
                fn({"prior_basis": "attention_allocation_prior"})

    def test_ordinary_text_and_unknown_context_are_untouched(self):
        row = {"text": "attention allocation prior", "context_key": "fixture"}
        self.assertFalse(attention_allocation_prior_provenance(provenance=row))
        require_offline_ui_telemetry(provenance=row)

    def test_native_declared_keys_rejected_before_store_access(self):
        for engine, key in ((ContextManualEngine, "context_key"),
                            (DyadicAttentionPriorityCandidateEngine, "candidate_key")):
            obj = object.__new__(engine)
            obj.store = Mock()
            with self.assertRaisesRegex(ValueError, ATTENTION_ALLOCATION_PRIOR_ERROR):
                obj.evaluate(relation_id="fixture", **{key: "attention_allocation_prior"})
            self.assertEqual(obj.store.mock_calls, [])

    def test_native_manifest_provenance_rejected_before_receipt_write(self):
        for engine, key, loader in (
            (ContextManualEngine, "context_key", "_load_priors"),
            (DyadicAttentionPriorityCandidateEngine, "candidate_key", "_load_evidence"),
        ):
            obj = object.__new__(engine)
            obj.store = Mock()
            setattr(obj, loader, Mock(return_value=[{"value": {
                "prior_kind": "attention_allocation_prior"}}]))
            with self.assertRaisesRegex(ValueError, ATTENTION_ALLOCATION_PRIOR_ERROR):
                obj.evaluate(relation_id="fixture", **{key: "fixture"})
            self.assertEqual(obj.store.mock_calls, [])


if __name__ == "__main__":
    unittest.main()
