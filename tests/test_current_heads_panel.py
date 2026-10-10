"""CAP-216 Current Heads source availability and canonical panel integration."""
import unittest
from pathlib import Path

from services.relational.msc_current_heads_panel import (
    HEAD_FIELDS, SCHEMA, build_current_heads_panel,
)
from services.relational.msc_canonical_dashboard import build_canonical_dashboard


class CurrentHeadsPanelTests(unittest.TestCase):
    def state(self, **overrides):
        result = {"ok": True, "relations": [{"relation_id": "relation-1"}]}
        result.update(overrides)
        return result

    def panel(self, **values):
        return build_current_heads_panel(
            relation_id="relation-1", relational_state=self.state(**values)
        )

    def test_exact_eight_source_locked_head_slots(self):
        item = self.panel()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["source_capability"], "CAP-216")
        self.assertEqual(item["slot_count"], 8)
        self.assertEqual([x["field_id"] for x in item["slots"]], list(HEAD_FIELDS))
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertEqual(item["slot_status_counts"]["UNKNOWN"], 8)

    def test_unbound_catalog_produces_no_synthetic_heads(self):
        item = build_current_heads_panel()
        self.assertIsNone(item["relation_id"])
        self.assertEqual(item["scope"], "UNBOUND_CATALOG_ONLY")
        self.assertEqual(item["status"], "NO_OP")
        self.assertEqual(item["slot_status_counts"]["NO_OP"], 8)
        self.assertFalse(any(slot["source_present"] for slot in item["slots"]))

    def test_source_presence_and_absence_are_separate(self):
        item = self.panel(current_heads={"formal_eod_head": "frozen-identifier"})
        slots = {s["field_id"]: s for s in item["slots"]}
        self.assertEqual(item["status"], "PARTIAL")
        self.assertTrue(slots["formal_eod_head"]["source_present"])
        self.assertEqual(slots["formal_eod_head"]["status"], "PARTIAL")
        self.assertIsNone(slots["formal_eod_head"]["value"])
        self.assertIsNone(slots["current_timeline_head"]["source_key"])
        self.assertEqual(slots["current_timeline_head"]["status"], "UNKNOWN")

    def test_known_empty_is_no_op_not_missing(self):
        item = self.panel(current_heads={"formal_eod_head": [], "simulator_head": {}})
        slots = {s["field_id"]: s for s in item["slots"]}
        self.assertEqual(slots["formal_eod_head"]["status"], "NO_OP")
        self.assertEqual(slots["formal_eod_head"]["record_count"], 0)
        self.assertTrue(slots["simulator_head"]["source_present"])
        self.assertEqual(slots["simulator_head"]["status"], "NO_OP")
        self.assertEqual(item["status"], "UNKNOWN")

    def test_false_and_zero_are_source_values_without_disclosure(self):
        item = self.panel(current_heads={"simulator_head": 0, "action_calibration_head": False})
        slots = {s["field_id"]: s for s in item["slots"]}
        self.assertEqual(item["slot_status_counts"]["PARTIAL"], 2)
        for key in ("simulator_head", "action_calibration_head"):
            self.assertTrue(slots[key]["source_present"])
            self.assertEqual(slots[key]["status"], "PARTIAL")
            self.assertIsNone(slots[key]["value"])

    def test_raw_secret_payloads_never_cross_panel_boundary(self):
        secret = "private-source-payload-not-for-ui"
        item = self.panel(current_heads={"current_live_wall_head": {"text": secret}})
        self.assertNotIn(secret, str(item))
        slot = item["slots"][2]
        self.assertEqual(slot["record_count"], 1)
        self.assertEqual(slot["source_tier"], "READ_ONLY_SOURCE_REFERENCE")
        self.assertEqual(slot["source_scope"], "VERIFIED_RELATION_BOUNDED_SNAPSHOT")
        self.assertFalse(slot["promoted_to_evidence"])
        self.assertFalse(slot["completeness_verified"])

    def test_cross_relation_and_multi_relation_rejected(self):
        with self.assertRaisesRegex(ValueError, "verified single-relation"):
            build_current_heads_panel(
                relation_id="relation-2", relational_state=self.state()
            )
        with self.assertRaises(ValueError):
            build_current_heads_panel(
                relation_id="relation-1",
                relational_state=self.state(relations=[
                    {"relation_id": "relation-1"}, {"relation_id": "relation-2"},
                ]),
            )

    def test_unverified_and_malformed_head_sources_fail_closed(self):
        with self.assertRaises(ValueError):
            self.panel(ok=False)
        with self.assertRaisesRegex(ValueError, "must be an object"):
            self.panel(current_heads=["not-a-head-object"])
        with self.assertRaisesRegex(ValueError, "invalid relation scope"):
            build_current_heads_panel(relation_id="x" * 301)

    def test_existing_head_payload_is_not_modified(self):
        heads = {"formal_eod_head": {"secret": "preserve"}, "simulator_head": 0}
        before = repr(heads)
        item = self.panel(current_heads=heads)
        self.assertEqual(repr(heads), before)
        self.assertFalse(item["domain_parity_verified"])
        self.assertFalse(item["full_run_passed"])
        self.assertTrue(item["authority"]["read_only"])
        self.assertFalse(item["authority"]["mutates_live_or_master_wall"])
        self.assertFalse(item["authority"]["mutates_consent_or_gates"])
        self.assertFalse(item["authority"]["fabricates_head_or_receipt"])

    def test_canonical_section_four_embeds_current_heads_with_no_raw_field_value(self):
        doc = build_canonical_dashboard(
            relation_id="relation-1",
            relational_state=self.state(current_heads={"simulator_head": "sensitive"}),
        )
        section = doc["sections"][3]
        self.assertEqual(section["section_id"], "CURRENT_HEADS")
        self.assertEqual(section["ordinal"], 4)
        self.assertEqual(section["status"], section["panel_output"]["status"])
        self.assertEqual(section["field_audit"], section["panel_output"]["slots"])
        self.assertNotIn("sensitive", str(section["panel_output"]))
        self.assertTrue(section["requires_domain_parity_validation"])

    def test_ui_has_dedicated_read_only_panel_and_guards(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "apps/master-system/web/routes/master/relational/index.html").read_text(encoding="utf-8")
        js = (root / "apps/master-system/web/assets/relational.js").read_text(encoding="utf-8")
        for name in ("current-heads-panel", "current-heads-heading",
                     "current-heads-status", "current-heads-fields", "current-heads-audit"):
            self.assertIn(f'id="{name}"', html)
        self.assertIn("function renderCurrentHeads()", js)
        self.assertIn("panel.slots.every(validSlot)", js)
        self.assertIn("renderCurrentHeads();", js)
        self.assertIn("slot.value===null", js)
        self.assertIn("panel.full_run_passed!==false", js)


if __name__ == "__main__":
    unittest.main()
