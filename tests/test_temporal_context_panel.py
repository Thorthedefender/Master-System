"""CAP-223 Temporal Context: relation, redaction, temporal noninference tests."""
import unittest
from pathlib import Path

from services.relational.msc_temporal_context_panel import (
    SCHEMA, SOURCE_FIELD, build_temporal_context_panel,
)
from services.relational.msc_canonical_dashboard import build_canonical_dashboard


class TemporalContextPanelTests(unittest.TestCase):
    def state(self, **overrides):
        state = {"ok": True, "relations": [{"relation_id": "relation-1"}]}
        state.update(overrides)
        return state

    def panel(self, **overrides):
        return build_temporal_context_panel(
            relation_id="relation-1", relational_state=self.state(**overrides)
        )

    def test_one_slot_and_authoritative_capability_identity(self):
        item = self.panel()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["source_capability"], "CAP-223")
        self.assertEqual(item["audit_unit"], "LT-AUDIT-MIG-223")
        self.assertEqual(item["slot_count"], 1)
        self.assertEqual(item["slots"][0]["field_id"], SOURCE_FIELD)

    def test_unbound_catalog_is_no_op_not_a_time_claim(self):
        item = build_temporal_context_panel()
        self.assertEqual(item["status"], "NO_OP")
        self.assertEqual(item["scope"], "UNBOUND_CATALOG_ONLY")
        self.assertFalse(item["temporal_source_found"])

    def test_missing_source_is_unknown(self):
        item = self.panel()
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertEqual(item["slot_status_counts"]["UNKNOWN"], 1)
        self.assertIsNone(item["slots"][0]["record_count"])

    def test_explicit_empty_source_is_no_op_slot_not_validated_window(self):
        item = self.panel(temporal_context_and_windows={})
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertEqual(item["slots"][0]["status"], "NO_OP")
        self.assertEqual(item["slots"][0]["record_count"], 0)
        self.assertFalse(item["availability_windows_verified"])

    def test_populated_opaque_source_partial_not_fresh(self):
        item = self.panel(temporal_context_and_windows={"window": "2026-10-11", "horizon": "claimed"})
        self.assertEqual(item["status"], "PARTIAL")
        self.assertEqual(item["slots"][0]["record_count"], 2)
        self.assertEqual(item["slots"][0]["record_count_kind"], "TOP_LEVEL_SOURCE_KEYS")
        self.assertFalse(item["live_recency_verified"])
        self.assertFalse(item["source_timestamps_verified"])
        self.assertFalse(item["full_run_passed"])

    def test_explicit_relation_binding_does_not_certify_time(self):
        item = self.panel(temporal_context_and_windows={"relation_id": "relation-1"})
        self.assertTrue(item["source_relation_id_verified"])
        self.assertFalse(item["timezone_alignment_verified"])
        self.assertFalse(item["domain_parity_verified"])

    def test_unbound_source_identity_remains_unverified(self):
        item = self.panel(temporal_context_and_windows={"window": "opaque"})
        self.assertFalse(item["source_relation_id_verified"])
        self.assertEqual(item["status"], "PARTIAL")

    def test_raw_timestamp_and_private_context_never_disclosed(self):
        secret = "confidential-calendar-and-private-message"
        item = self.panel(temporal_context_and_windows={"private": secret})
        self.assertNotIn(secret, str(item))
        slot = item["slots"][0]
        self.assertIsNone(slot["value"])
        self.assertEqual(slot["source_scope"], "VERIFIED_RELATION_BOUNDED_SNAPSHOT")
        self.assertEqual(slot["source_tier"], "READ_ONLY_SOURCE_REFERENCE")
        self.assertFalse(slot["promoted_to_evidence"])
        self.assertFalse(slot["completeness_verified"])

    def test_wrong_source_shapes_fail_closed(self):
        for bad in ("window", ["timestamps"], True, 1, 0):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "must be an object"):
                self.panel(temporal_context_and_windows=bad)

    def test_explicit_cross_relation_source_is_rejected(self):
        for bad in ("relation-2", None, ""):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "cross-relation"):
                self.panel(temporal_context_and_windows={"relation_id": bad})

    def test_unverified_parent_relation_fails_closed(self):
        with self.assertRaises(ValueError):
            build_temporal_context_panel(relation_id="relation-2", relational_state=self.state())
        with self.assertRaises(ValueError):
            self.panel(ok=False)
        with self.assertRaises(ValueError):
            self.panel(relations=[{"relation_id": "relation-1"}, {"relation_id": "relation-2"}])
        with self.assertRaises(ValueError):
            build_temporal_context_panel(relation_id="x" * 301)

    def test_source_not_mutated_and_temporal_authority_not_promoted(self):
        source = {"observation_time": "claimed", "window": "opaque"}
        before = repr(source)
        item = self.panel(temporal_context_and_windows=source)
        self.assertEqual(repr(source), before)
        self.assertTrue(item["authority"]["read_only"])
        self.assertFalse(item["authority"]["runs_temporal_engine_or_censoring"])
        self.assertFalse(item["authority"]["mutates_evidence_or_timestamps"])
        self.assertFalse(item["cross_day_censoring_verified"])

    def test_canonical_section_fourteen_embeds_only_redacted_slot(self):
        secret = "raw-chronology-must-not-leak"
        doc = build_canonical_dashboard(
            relation_id="relation-1",
            relational_state=self.state(temporal_context_and_windows={"private": secret}),
        )
        section = doc["sections"][13]
        self.assertEqual(section["ordinal"], 14)
        self.assertEqual(section["section_id"], "TEMPORAL_CONTEXT_AND_WINDOWS")
        self.assertEqual(section["status"], "PARTIAL")
        self.assertEqual(section["field_audit"], section["panel_output"]["slots"])
        self.assertNotIn(secret, str(section["panel_output"]))
        self.assertFalse(section["model_output_is_evidence"])

    def test_ui_source_clock_and_nonauthority_guards_present(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "apps/master-system/web/routes/master/relational/index.html").read_text(encoding="utf-8")
        js = (root / "apps/master-system/web/assets/relational.js").read_text(encoding="utf-8")
        for name in ("temporal-context-panel", "temporal-context-heading",
                     "temporal-context-status", "temporal-context-fields",
                     "temporal-context-audit"):
            self.assertIn(f'id="{name}"', html)
        self.assertIn("function renderTemporalContext()", js)
        self.assertIn("panel.live_recency_verified!==false", js)
        self.assertIn("panel.cross_day_censoring_verified!==false", js)
        self.assertIn("slot.value===null", js)
        self.assertIn("renderTemporalContext();", js)


if __name__ == "__main__":
    unittest.main()
