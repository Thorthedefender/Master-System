"""CAP-222 Boundary/Gate panel: source scoping, redaction and nonauthority."""
import unittest
from pathlib import Path

from services.relational.msc_boundary_gate_panel import (
    SCHEMA, SOURCE_FIELD, build_boundary_gate_panel,
)
from services.relational.msc_canonical_dashboard import build_canonical_dashboard


class BoundaryGatePanelTests(unittest.TestCase):
    def state(self, **kwargs):
        payload = {"ok": True, "relations": [{"relation_id": "relation-1"}]}
        payload.update(kwargs)
        return payload

    def panel(self, **kwargs):
        return build_boundary_gate_panel(
            relation_id="relation-1", relational_state=self.state(**kwargs)
        )

    def test_one_redacted_slot_and_source_contract(self):
        item = self.panel()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["source_capability"], "CAP-222")
        self.assertEqual(item["audit_unit"], "LT-AUDIT-MIG-222")
        self.assertEqual(item["slot_count"], 1)
        self.assertEqual(item["slots"][0]["field_id"], SOURCE_FIELD)

    def test_unbound_catalog_is_no_op_not_gate_clearance(self):
        item = build_boundary_gate_panel()
        self.assertEqual(item["status"], "NO_OP")
        self.assertEqual(item["scope"], "UNBOUND_CATALOG_ONLY")
        self.assertFalse(item["gate_source_found"])
        self.assertFalse(item["effective_gate_state_verified"])

    def test_missing_gate_source_is_unknown(self):
        item = self.panel()
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertEqual(item["slot_status_counts"]["UNKNOWN"], 1)
        self.assertIsNone(item["slots"][0]["source_key"])

    def test_explicit_empty_is_no_op_not_consent(self):
        item = self.panel(active_gates=[])
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertEqual(item["slots"][0]["status"], "NO_OP")
        self.assertEqual(item["slots"][0]["record_count"], 0)
        self.assertFalse(item["consent_verified"])
        self.assertFalse(item["all_gate_entries_relation_verified"])

    def test_sourced_entries_partial_not_enacted_gate(self):
        item = self.panel(active_gates=[{"relation_id": "relation-1",
                                         "state": "blocked", "active": True}])
        self.assertEqual(item["status"], "PARTIAL")
        self.assertTrue(item["all_gate_entries_relation_verified"])
        self.assertFalse(item["effective_gate_state_verified"])
        self.assertFalse(item["gate_authority_verified"])
        self.assertFalse(item["full_run_passed"])

    def test_missing_entry_scope_does_not_prove_authority(self):
        item = self.panel(active_gates=[{"gate_key": "legacy-fixture-only"}])
        self.assertEqual(item["status"], "PARTIAL")
        self.assertFalse(item["all_gate_entries_relation_verified"])
        self.assertFalse(item["boundary_registry_readback_verified"])
        self.assertFalse(item["consent_verified"])

    def test_no_secret_boundary_or_consent_payload_disclosed(self):
        secret = "private consent boundary source"
        item = self.panel(active_gates=[{"relation_id": "relation-1", "note": secret}])
        self.assertNotIn(secret, str(item))
        slot = item["slots"][0]
        self.assertEqual(slot["source_tier"], "READ_ONLY_SOURCE_REFERENCE")
        self.assertEqual(slot["source_scope"], "VERIFIED_RELATION_BOUNDED_SNAPSHOT")
        self.assertIsNone(slot["value"])
        self.assertFalse(slot["promoted_to_evidence"])
        self.assertFalse(slot["completeness_verified"])

    def test_wrong_type_and_malformed_gate_entries_fail_closed(self):
        for bad in ({}, "source", True, 3):
            with self.subTest(source=bad), self.assertRaisesRegex(ValueError, "must be a list"):
                self.panel(active_gates=bad)
        for bad in ("gate", 1, True, None, []):
            with self.subTest(entry=bad), self.assertRaisesRegex(ValueError, "entries must be objects"):
                self.panel(active_gates=[bad])

    def test_cross_relation_or_null_scoped_entry_rejected(self):
        for entry in ({"relation_id": "relation-2"}, {"relation_id": None}):
            with self.subTest(entry=entry), self.assertRaisesRegex(ValueError, "cross-relation"):
                self.panel(active_gates=[entry])

    def test_wrong_parent_relation_and_unverified_scope_fail_closed(self):
        with self.assertRaises(ValueError):
            build_boundary_gate_panel(relation_id="relation-2", relational_state=self.state())
        with self.assertRaises(ValueError):
            self.panel(ok=False)
        with self.assertRaises(ValueError):
            self.panel(relations=[{"relation_id": "relation-1"}, {"relation_id": "relation-2"}])
        with self.assertRaises(ValueError):
            build_boundary_gate_panel(relation_id="x" * 301)

    def test_no_source_mutation_or_gate_clearance(self):
        raw = [{"relation_id": "relation-1", "authority": "boundary_consent",
                "consent_required": True, "active": True}]
        before = repr(raw)
        item = self.panel(active_gates=raw)
        self.assertEqual(repr(raw), before)
        self.assertFalse(item["authority"]["overrides_hard_boundary_or_consent"])
        self.assertFalse(item["authority"]["mutates_gate_or_boundary_state"])
        self.assertFalse(item["authority"]["executes_gate_evaluations"])
        self.assertTrue(item["authority"]["read_only"])

    def test_canonical_section_thirteen_embeds_redacted_slot(self):
        secret = "private gate rationale"
        doc = build_canonical_dashboard(
            relation_id="relation-1",
            relational_state=self.state(active_gates=[
                {"relation_id": "relation-1", "note": secret}
            ]),
        )
        section = doc["sections"][12]
        self.assertEqual(section["ordinal"], 13)
        self.assertEqual(section["section_id"], "BOUNDARY_AND_GATES")
        self.assertEqual(section["status"], "PARTIAL")
        self.assertEqual(section["field_audit"], section["panel_output"]["slots"])
        self.assertNotIn(secret, str(section["panel_output"]))
        self.assertFalse(section["model_output_is_evidence"])

    def test_accessible_ui_and_fail_closed_guards(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "apps/master-system/web/routes/master/relational/index.html").read_text(encoding="utf-8")
        js = (root / "apps/master-system/web/assets/relational.js").read_text(encoding="utf-8")
        for name in ("boundary-gate-panel", "boundary-gate-heading",
                     "boundary-gate-status", "boundary-gate-fields", "boundary-gate-audit"):
            self.assertIn(f'id="{name}"', html)
        self.assertIn("function renderBoundaryGate()", js)
        self.assertIn("panel.consent_verified!==false", js)
        self.assertIn("panel.effective_gate_state_verified!==false", js)
        self.assertIn("slot.value===null", js)
        self.assertIn("renderBoundaryGate();", js)


if __name__ == "__main__":
    unittest.main()
