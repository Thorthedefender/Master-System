"""CAP-225 Calibration Overlay panel relation, redaction and nonpromotion fixtures."""
import unittest
from pathlib import Path

from services.relational.msc_calibration_overlay_panel import (
    SCHEMA, SOURCE_FIELD, build_calibration_overlay_panel,
)
from services.relational.msc_canonical_dashboard import build_canonical_dashboard


class CalibrationOverlayPanelTests(unittest.TestCase):
    def state(self, **overrides):
        state = {"ok": True, "relations": [{"relation_id": "relation-1"}]}
        state.update(overrides)
        return state

    def panel(self, **overrides):
        return build_calibration_overlay_panel(
            relation_id="relation-1", relational_state=self.state(**overrides)
        )

    def test_capability_identity_and_single_slot(self):
        item = self.panel()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["source_capability"], "CAP-225")
        self.assertEqual(item["audit_unit"], "LT-AUDIT-MIG-225")
        self.assertEqual(item["slot_count"], 1)
        self.assertEqual(item["slots"][0]["field_id"], SOURCE_FIELD)

    def test_unbound_catalog_no_op_without_calibration(self):
        item = build_calibration_overlay_panel()
        self.assertEqual(item["status"], "NO_OP")
        self.assertEqual(item["scope"], "UNBOUND_CATALOG_ONLY")
        self.assertFalse(item["calibration_source_found"])

    def test_missing_source_unknown(self):
        item = self.panel()
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertEqual(item["slot_status_counts"]["UNKNOWN"], 1)
        self.assertIsNone(item["slots"][0]["record_count"])

    def test_empty_source_is_not_a_calibration_clearance(self):
        item = self.panel(calibration_live_overlay={})
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertEqual(item["slots"][0]["status"], "NO_OP")
        self.assertEqual(item["slots"][0]["record_count"], 0)
        self.assertFalse(item["calibration_values_verified"])

    def test_populated_source_is_partial_availability_only(self):
        item = self.panel(calibration_live_overlay={"profile": "candidate", "floor": 6})
        self.assertEqual(item["status"], "PARTIAL")
        self.assertEqual(item["slots"][0]["record_count"], 2)
        self.assertEqual(item["slots"][0]["record_count_kind"], "TOP_LEVEL_SOURCE_KEYS")
        self.assertFalse(item["calibration_profile_verified"])
        self.assertFalse(item["owner_promotion_verified"])
        self.assertFalse(item["full_run_passed"])

    def test_matching_relation_does_not_install_profile(self):
        item = self.panel(calibration_live_overlay={"relation_id": "relation-1"})
        self.assertTrue(item["source_relation_id_verified"])
        self.assertFalse(item["source_lineage_verified"])
        self.assertFalse(item["domain_parity_verified"])

    def test_legacy_unscoped_object_remains_unverified(self):
        item = self.panel(calibration_live_overlay={"unknown_revision": True})
        self.assertFalse(item["source_relation_id_verified"])
        self.assertEqual(item["status"], "PARTIAL")

    def test_private_raw_profile_never_disclosed(self):
        secret = "confidential-calibration-parameters"
        item = self.panel(calibration_live_overlay={"private": secret})
        self.assertNotIn(secret, str(item))
        slot = item["slots"][0]
        self.assertIsNone(slot["value"])
        self.assertEqual(slot["source_tier"], "READ_ONLY_SOURCE_REFERENCE")
        self.assertEqual(slot["source_scope"], "VERIFIED_RELATION_BOUNDED_SNAPSHOT")
        self.assertFalse(slot["promoted_to_evidence"])
        self.assertFalse(slot["completeness_verified"])

    def test_malformed_source_types_rejected(self):
        for bad in ("profile", [{"value": 1}], True, 0, 1.2):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "must be an object"):
                self.panel(calibration_live_overlay=bad)

    def test_cross_relation_source_rejected(self):
        for bad in ("relation-2", "", None):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "cross-relation"):
                self.panel(calibration_live_overlay={"relation_id": bad})

    def test_parent_relation_verification_required(self):
        with self.assertRaises(ValueError):
            build_calibration_overlay_panel(relation_id="relation-2", relational_state=self.state())
        with self.assertRaises(ValueError):
            self.panel(ok=False)
        with self.assertRaises(ValueError):
            self.panel(relations=[{"relation_id": "relation-1"}, {"relation_id": "relation-2"}])
        with self.assertRaises(ValueError):
            build_calibration_overlay_panel(relation_id="x" * 301)

    def test_read_only_does_not_promote_or_mutate_source(self):
        source = {"floor": {"candidate": 12}, "owner_confirmed": "unverified"}
        before = repr(source)
        item = self.panel(calibration_live_overlay=source)
        self.assertEqual(before, repr(source))
        self.assertTrue(item["authority"]["read_only"])
        self.assertFalse(item["authority"]["runs_calibration_or_promotion"])
        self.assertFalse(item["authority"]["mutates_calibration_profiles_or_floors"])
        self.assertFalse(item["consent_and_gates_verified"])

    def test_canonical_section_nineteen_embeds_redacted_projection(self):
        secret = "do-not-leak-recovered-calibration"
        doc = build_canonical_dashboard(
            relation_id="relation-1",
            relational_state=self.state(calibration_live_overlay={"private": secret}),
        )
        section = doc["sections"][18]
        self.assertEqual(section["ordinal"], 19)
        self.assertEqual(section["section_id"], "CALIBRATION_LIVE_OVERLAY")
        self.assertEqual(section["status"], "PARTIAL")
        self.assertEqual(section["field_audit"], section["panel_output"]["slots"])
        self.assertNotIn(secret, str(section))
        self.assertFalse(section["model_output_is_evidence"])

    def test_ui_fail_closed_and_nonpromotion_guards(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "apps/master-system/web/routes/master/relational/index.html").read_text(encoding="utf-8")
        js = (root / "apps/master-system/web/assets/relational.js").read_text(encoding="utf-8")
        for name in ("calibration-overlay-panel", "calibration-overlay-heading",
                     "calibration-overlay-status", "calibration-overlay-fields",
                     "calibration-overlay-audit"):
            self.assertIn('id="' + name + '"', html)
        self.assertIn("function renderCalibrationOverlay()", js)
        self.assertIn("sections[18]", js)
        self.assertIn("panel.owner_promotion_verified!==false", js)
        self.assertIn("panel.calibration_profile_verified!==false", js)
        self.assertIn("slot.value===null", js)
        self.assertIn("renderCalibrationOverlay();", js)


if __name__ == "__main__":
    unittest.main()
