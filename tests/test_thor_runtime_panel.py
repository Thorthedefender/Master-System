"""CAP-219 Thor Runtime read-only, source-bounded panel fixtures."""
import unittest
from pathlib import Path

from services.relational.msc_thor_runtime_panel import (
    SCHEMA, build_thor_runtime_panel,
)
from services.relational.msc_canonical_dashboard import build_canonical_dashboard


class ThorRuntimePanelTests(unittest.TestCase):
    def state(self, **overrides):
        payload = {"ok": True, "relations": [{"relation_id": "relation-1"}]}
        payload.update(overrides)
        return payload

    def panel(self, **overrides):
        return build_thor_runtime_panel(
            relation_id="relation-1", relational_state=self.state(**overrides)
        )

    def test_one_slot_and_source_contract_identity(self):
        item = self.panel()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["source_capability"], "CAP-219")
        self.assertEqual(item["audit_unit"], "LT-AUDIT-MIG-219")
        self.assertEqual(item["slot_count"], 1)
        self.assertEqual(item["slots"][0]["field_id"], "thor_runtime")

    def test_unbound_catalog_is_no_op_without_runtime(self):
        item = build_thor_runtime_panel()
        self.assertEqual(item["status"], "NO_OP")
        self.assertEqual(item["scope"], "UNBOUND_CATALOG_ONLY")
        self.assertFalse(item["thor_runtime_source_found"])
        self.assertFalse(item["slots"][0]["source_present"])

    def test_missing_runtime_source_is_unknown(self):
        item = self.panel()
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertEqual(item["slot_status_counts"]["UNKNOWN"], 1)
        self.assertIsNone(item["slots"][0]["source_key"])

    def test_known_empty_is_bounded_no_op_not_pass(self):
        item = self.panel(thor_runtime={})
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertEqual(item["slots"][0]["status"], "NO_OP")
        self.assertTrue(item["thor_runtime_source_found"])
        self.assertEqual(item["slots"][0]["record_count"], 0)

    def test_populated_source_is_partial_not_executed(self):
        item = self.panel(thor_runtime={"state": "claimed-ready", "run_id": "source-only"})
        self.assertEqual(item["status"], "PARTIAL")
        self.assertEqual(item["slots"][0]["status"], "PARTIAL")
        self.assertEqual(item["slots"][0]["record_count"], 2)
        self.assertFalse(item["source_runtime_receipt_verified"])
        self.assertFalse(item["thor_state_verified"])
        self.assertFalse(item["full_run_passed"])

    def test_no_raw_thor_state_is_disclosed(self):
        secret = "unrestricted-thor-private-state"
        item = self.panel(thor_runtime={"private": secret})
        self.assertNotIn(secret, str(item))
        slot = item["slots"][0]
        self.assertIsNone(slot["value"])
        self.assertEqual(slot["source_tier"], "READ_ONLY_SOURCE_REFERENCE")
        self.assertEqual(slot["source_scope"], "VERIFIED_RELATION_BOUNDED_SNAPSHOT")
        self.assertFalse(slot["promoted_to_evidence"])
        self.assertFalse(slot["completeness_verified"])

    def test_invalid_runtime_source_shapes_fail_closed(self):
        for value in ("running", ["simulated"], True, 7, 0):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "must be an object"):
                    self.panel(thor_runtime=value)

    def test_relation_scope_and_verification_required(self):
        with self.assertRaises(ValueError):
            build_thor_runtime_panel(
                relation_id="relation-2", relational_state=self.state()
            )
        with self.assertRaises(ValueError):
            self.panel(ok=False)
        with self.assertRaises(ValueError):
            self.panel(relations=[
                {"relation_id": "relation-1"}, {"relation_id": "relation-2"},
            ])
        with self.assertRaises(ValueError):
            build_thor_runtime_panel(relation_id="x" * 301)

    def test_projection_does_not_mutate_source_or_authority(self):
        source = {"state": "FAIL", "notes": "source-only"}
        before = repr(source)
        item = self.panel(thor_runtime=source)
        self.assertEqual(repr(source), before)
        for key, value in item["authority"].items():
            if key == "output_tier":
                self.assertEqual(value, "TIER3 / MODEL-DERIVED")
            elif key == "read_only":
                self.assertTrue(value)
            else:
                self.assertFalse(value)
        self.assertFalse(item["domain_parity_verified"])

    def test_canonical_section_seven_renders_redacted_slot(self):
        doc = build_canonical_dashboard(
            relation_id="relation-1",
            relational_state=self.state(thor_runtime={"state": "private-state"}),
        )
        section = doc["sections"][6]
        self.assertEqual(section["ordinal"], 7)
        self.assertEqual(section["section_id"], "THOR_RUNTIME")
        self.assertEqual(section["status"], "PARTIAL")
        self.assertEqual(section["field_audit"], section["panel_output"]["slots"])
        self.assertNotIn("private-state", str(section["panel_output"]))
        self.assertFalse(section["model_output_is_evidence"])
        self.assertTrue(section["requires_domain_parity_validation"])

    def test_dedicated_ui_guards_are_present(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "apps/master-system/web/routes/master/relational/index.html").read_text(encoding="utf-8")
        js = (root / "apps/master-system/web/assets/relational.js").read_text(encoding="utf-8")
        for name in ("thor-runtime-panel", "thor-runtime-heading",
                     "thor-runtime-status", "thor-runtime-fields", "thor-runtime-audit"):
            self.assertIn(f'id="{name}"', html)
        self.assertIn("function renderThorRuntime()", js)
        self.assertIn("slot.value===null", js)
        self.assertIn("panel.thor_state_verified!==false", js)
        self.assertIn("panel.source_runtime_receipt_verified!==false", js)
        self.assertIn("renderThorRuntime();", js)


if __name__ == "__main__":
    unittest.main()
