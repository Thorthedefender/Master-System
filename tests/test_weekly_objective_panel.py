"""CAP-226 weekly objective projection: scope, historical isolation, no activation."""
import unittest
from pathlib import Path

from services.relational.msc_weekly_objective_panel import (
    SCHEMA, SOURCE_FIELD, build_weekly_objective_panel,
)
from services.relational.msc_canonical_dashboard import build_canonical_dashboard


class WeeklyObjectivePanelTests(unittest.TestCase):
    def state(self, **overrides):
        state = {"ok": True, "relations": [{"relation_id": "relation-1"}]}
        state.update(overrides)
        return state

    def panel(self, **overrides):
        return build_weekly_objective_panel(
            relation_id="relation-1", relational_state=self.state(**overrides)
        )

    def test_capability_identity_and_single_slot(self):
        item = self.panel()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["source_capability"], "CAP-226")
        self.assertEqual(item["audit_unit"], "LT-AUDIT-MIG-226")
        self.assertEqual(item["slot_count"], 1)
        self.assertEqual(item["slots"][0]["field_id"], SOURCE_FIELD)

    def test_unbound_catalog_never_activates_objective(self):
        item = build_weekly_objective_panel()
        self.assertEqual(item["status"], "NO_OP")
        self.assertEqual(item["scope"], "UNBOUND_CATALOG_ONLY")
        self.assertFalse(item["weekly_objective_source_found"])
        self.assertFalse(item["live_active_verified"])

    def test_missing_source_is_unknown_not_a_completed_week(self):
        item = self.panel()
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertEqual(item["slot_status_counts"]["UNKNOWN"], 1)
        self.assertIsNone(item["slots"][0]["record_count"])

    def test_empty_source_no_op_slot_but_unknown_parent(self):
        item = self.panel(weekly_growth_objective={})
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertEqual(item["slots"][0]["status"], "NO_OP")
        self.assertEqual(item["slots"][0]["record_count"], 0)
        self.assertFalse(item["week_window_verified"])

    def test_historical_w38_cannot_become_live_objective(self):
        item = self.panel(weekly_growth_objective={
            "week_key": "2026-W38", "status": "ACTIVE",
            "theme": "BAND CONSOLIDATION",
        })
        self.assertEqual(item["status"], "PARTIAL")
        self.assertFalse(item["current_week_verified"])
        self.assertFalse(item["live_active_verified"])
        self.assertFalse(item["same_week_carry_verified"])
        self.assertFalse(item["owner_selection_verified"])
        self.assertFalse(item["full_run_passed"])

    def test_source_key_count_is_not_objective_count(self):
        item = self.panel(weekly_growth_objective={"goal": "source", "progress": 1})
        self.assertEqual(item["slots"][0]["record_count"], 2)
        self.assertEqual(item["slots"][0]["record_count_kind"], "TOP_LEVEL_SOURCE_KEYS")
        self.assertFalse(item["growth_progress_verified"])

    def test_matching_source_relation_does_not_certify_goal(self):
        item = self.panel(weekly_growth_objective={"relation_id": "relation-1"})
        self.assertTrue(item["source_relation_id_verified"])
        self.assertFalse(item["objective_identity_verified"])
        self.assertFalse(item["domain_parity_verified"])

    def test_unidentified_source_cannot_certify_relation_lineage(self):
        item = self.panel(weekly_growth_objective={"week_key": "legacy"})
        self.assertFalse(item["source_relation_id_verified"])
        self.assertTrue(item["weekly_objective_source_found"])

    def test_raw_goal_and_counterpart_details_never_disclosed(self):
        secret = "private-weekly-plan-and-counterpart-details"
        item = self.panel(weekly_growth_objective={"private": secret})
        self.assertNotIn(secret, str(item))
        slot = item["slots"][0]
        self.assertIsNone(slot["value"])
        self.assertEqual(slot["source_tier"], "READ_ONLY_SOURCE_REFERENCE")
        self.assertEqual(slot["source_scope"], "VERIFIED_RELATION_BOUNDED_SNAPSHOT")
        self.assertFalse(slot["promoted_to_evidence"])
        self.assertFalse(slot["completeness_verified"])

    def test_invalid_source_types_are_rejected(self):
        for bad in ("goal", ["goal"], True, 0, 1.0):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "must be an object"):
                self.panel(weekly_growth_objective=bad)

    def test_explicit_cross_relation_source_is_rejected(self):
        for bad in ("relation-2", "", None):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "cross-relation"):
                self.panel(weekly_growth_objective={"relation_id": bad})

    def test_unverified_relation_is_rejected(self):
        with self.assertRaises(ValueError):
            build_weekly_objective_panel(relation_id="relation-2", relational_state=self.state())
        with self.assertRaises(ValueError):
            self.panel(ok=False)
        with self.assertRaises(ValueError):
            self.panel(relations=[{"relation_id": "relation-1"}, {"relation_id": "relation-2"}])
        with self.assertRaises(ValueError):
            build_weekly_objective_panel(relation_id="x" * 301)
        with self.assertRaises(ValueError):
            build_weekly_objective_panel(relation_id="r", relational_state="invalid")

    def test_read_only_source_not_mutated_and_no_growth_writeback(self):
        source = {"week_key": "2026-W38", "status": "ACTIVE"}
        before = repr(source)
        item = self.panel(weekly_growth_objective=source)
        self.assertEqual(before, repr(source))
        self.assertTrue(item["authority"]["read_only"])
        self.assertFalse(item["authority"]["mutates_weekly_objective_or_growth_state"])
        self.assertFalse(item["authority"]["runs_weekly_objective_or_band_engine"])
        self.assertFalse(item["authority"]["selects_or_activates_objective"])
        self.assertFalse(item["authority"]["mutates_calibration_consent_or_gates"])

    def test_section_twenty_uses_only_redacted_source_slot(self):
        secret = "hidden-weekly-objective"
        doc = build_canonical_dashboard(
            relation_id="relation-1",
            relational_state=self.state(weekly_growth_objective={"private": secret}),
        )
        section = doc["sections"][19]
        self.assertEqual(section["ordinal"], 20)
        self.assertEqual(section["section_id"], "WEEKLY_GROWTH_OBJECTIVE")
        self.assertEqual(section["status"], "PARTIAL")
        self.assertEqual(section["field_audit"], section["panel_output"]["slots"])
        self.assertNotIn(secret, str(section))
        self.assertFalse(section["model_output_is_evidence"])

    def test_ui_source_gates_and_historical_nonactivation_present(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "apps/master-system/web/routes/master/relational/index.html").read_text(encoding="utf-8")
        js = (root / "apps/master-system/web/assets/relational.js").read_text(encoding="utf-8")
        for name in ("weekly-objective-panel", "weekly-objective-heading",
                     "weekly-objective-status", "weekly-objective-fields",
                     "weekly-objective-audit"):
            self.assertIn('id="' + name + '"', html)
        self.assertIn("function renderWeeklyObjective()", js)
        self.assertIn("sections[19]", js)
        self.assertIn("panel.current_week_verified!==false", js)
        self.assertIn("panel.same_week_carry_verified!==false", js)
        self.assertIn("panel.live_active_verified!==false", js)
        self.assertIn("slot.value===null", js)
        self.assertIn("renderWeeklyObjective();", js)


if __name__ == "__main__":
    unittest.main()
