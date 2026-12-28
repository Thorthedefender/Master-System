"""CAP-218 System Health: no invented healthy status or source authority."""
import unittest
from pathlib import Path

from services.relational.msc_system_health_panel import (
    SCHEMA, build_system_health_panel,
)
from services.relational.msc_canonical_dashboard import build_canonical_dashboard


class SystemHealthPanelTests(unittest.TestCase):
    def state(self, **overrides):
        payload = {"ok": True, "relations": [{"relation_id": "relation-1"}]}
        payload.update(overrides)
        return payload

    def panel(self, **overrides):
        return build_system_health_panel(
            relation_id="relation-1", relational_state=self.state(**overrides)
        )

    def test_single_source_slot_is_not_a_health_metric(self):
        item = self.panel()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["source_capability"], "CAP-218")
        self.assertEqual(item["slot_count"], 1)
        self.assertEqual(item["slots"][0]["field_id"], "system_health")
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertEqual(item["slot_status_counts"]["UNKNOWN"], 1)

    def test_unbound_mode_no_op_has_no_health_claim(self):
        item = build_system_health_panel()
        self.assertEqual(item["status"], "NO_OP")
        self.assertEqual(item["scope"], "UNBOUND_CATALOG_ONLY")
        self.assertFalse(item["system_health_source_found"])
        self.assertFalse(item["slots"][0]["source_present"])

    def test_missing_relation_scoped_source_is_unknown(self):
        item = self.panel()
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertIsNone(item["slots"][0]["source_key"])
        self.assertIsNone(item["health_checks_passed"])

    def test_empty_source_is_known_no_op_not_pass(self):
        item = self.panel(system_health={})
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertEqual(item["slots"][0]["status"], "NO_OP")
        self.assertEqual(item["slots"][0]["record_count"], 0)
        self.assertTrue(item["system_health_source_found"])
        self.assertIsNone(item["health_checks_passed"])

    def test_sourced_health_does_not_certify_health(self):
        item = self.panel(system_health={"status": "PASS", "uptime": 100})
        self.assertEqual(item["status"], "PARTIAL")
        slot = item["slots"][0]
        self.assertEqual(slot["status"], "PARTIAL")
        self.assertEqual(slot["record_count"], 2)
        self.assertEqual(slot["source_key"], "system_health")
        self.assertIsNone(slot["value"])
        self.assertFalse(item["source_health_report_verified"])
        self.assertFalse(item["domain_parity_verified"])
        self.assertFalse(item["full_run_passed"])
        self.assertIsNone(item["health_checks_passed"])

    def test_secret_payload_not_returned(self):
        secret = "unrestricted-health-private-message"
        item = self.panel(system_health={"private": secret})
        self.assertNotIn(secret, str(item))
        self.assertEqual(item["slots"][0]["source_tier"], "READ_ONLY_SOURCE_REFERENCE")
        self.assertFalse(item["slots"][0]["promoted_to_evidence"])
        self.assertFalse(item["slots"][0]["completeness_verified"])

    def test_invalid_source_shapes_fail_closed(self):
        for raw in ("healthy", ["ok"], True, 1):
            with self.subTest(raw=raw):
                with self.assertRaisesRegex(ValueError, "must be an object"):
                    self.panel(system_health=raw)

    def test_scope_and_verified_single_relation_required(self):
        with self.assertRaises(ValueError):
            build_system_health_panel(relation_id="relation-2", relational_state=self.state())
        with self.assertRaises(ValueError):
            self.panel(ok=False)
        with self.assertRaises(ValueError):
            self.panel(relations=[
                {"relation_id": "relation-1"}, {"relation_id": "relation-2"}
            ])
        with self.assertRaises(ValueError):
            build_system_health_panel(relation_id="x" * 301)

    def test_nonmutating_source_read_and_no_authority_promotions(self):
        raw = {"status": "FAIL", "details": "private"}
        before = repr(raw)
        item = self.panel(system_health=raw)
        self.assertEqual(repr(raw), before)
        for key, value in item["authority"].items():
            if key == "output_tier":
                self.assertEqual(value, "TIER3 / MODEL-DERIVED")
            elif key == "read_only":
                self.assertTrue(value)
            else:
                self.assertFalse(value)

    def test_canonical_section_six_has_bounded_health_audit(self):
        doc = build_canonical_dashboard(
            relation_id="relation-1", relational_state=self.state(
                system_health={"status": "source-claimed-healthy", "secret": "private"}
            )
        )
        section = doc["sections"][5]
        self.assertEqual(section["ordinal"], 6)
        self.assertEqual(section["section_id"], "SYSTEM_HEALTH")
        self.assertEqual(section["status"], "PARTIAL")
        self.assertEqual(section["field_audit"], section["panel_output"]["slots"])
        self.assertNotIn("source-claimed-healthy", str(section["panel_output"]))
        self.assertFalse(section["model_output_is_evidence"])
        self.assertTrue(section["requires_domain_parity_validation"])

    def test_dedicated_ui_guards_fail_closed(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "apps/master-system/web/routes/master/relational/index.html").read_text(encoding="utf-8")
        js = (root / "apps/master-system/web/assets/relational.js").read_text(encoding="utf-8")
        for name in ("system-health-panel", "system-health-heading",
                     "system-health-status", "system-health-fields", "system-health-audit"):
            self.assertIn(f'id="{name}"', html)
        self.assertIn("function renderSystemHealth()", js)
        self.assertIn("panel.health_checks_passed!==null", js)
        self.assertIn("panel.source_health_report_verified!==false", js)
        self.assertIn("slot.value===null", js)
        self.assertIn("renderSystemHealth();", js)


if __name__ == "__main__":
    unittest.main()
