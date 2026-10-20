"""CAP-220 Observable Counterpart panel: redaction, relation and authority."""
import unittest
from pathlib import Path

from services.relational.msc_observable_counterpart_panel import (
    SCHEMA, build_observable_counterpart_panel,
)
from services.relational.msc_canonical_dashboard import build_canonical_dashboard


class ObservableCounterpartPanelTests(unittest.TestCase):
    def state(self, **kwargs):
        state = {"ok": True, "relations": [{"relation_id": "relation-1"}]}
        state.update(kwargs)
        return state

    def panel(self, **kwargs):
        return build_observable_counterpart_panel(
            relation_id="relation-1", relational_state=self.state(**kwargs)
        )

    def test_source_identity_and_single_slot(self):
        item = self.panel()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["source_capability"], "CAP-220")
        self.assertEqual(item["audit_unit"], "LT-AUDIT-MIG-220")
        self.assertEqual(item["slot_count"], 1)
        self.assertEqual(item["slots"][0]["field_id"], "counterpart_observable_context")

    def test_unbound_catalog_no_op_does_not_claim_observation(self):
        item = build_observable_counterpart_panel()
        self.assertEqual(item["status"], "NO_OP")
        self.assertEqual(item["scope"], "UNBOUND_CATALOG_ONLY")
        self.assertFalse(item["counterpart_observable_source_found"])

    def test_missing_source_unknown(self):
        item = self.panel()
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertEqual(item["slot_status_counts"]["UNKNOWN"], 1)
        self.assertFalse(item["slots"][0]["source_present"])

    def test_explicit_empty_source_is_no_op_not_certified(self):
        item = self.panel(counterpart_observable_context={})
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertEqual(item["slots"][0]["status"], "NO_OP")
        self.assertEqual(item["slots"][0]["record_count"], 0)
        self.assertFalse(item["direct_observation_verified"])

    def test_nonempty_source_partial_not_knowledge_or_consent(self):
        item = self.panel(counterpart_observable_context={"source": "text"})
        self.assertEqual(item["status"], "PARTIAL")
        self.assertEqual(item["slots"][0]["status"], "PARTIAL")
        for key in ("direct_observation_verified", "counterpart_private_state_verified",
                    "identity_binding_verified", "consent_or_intent_verified",
                    "domain_parity_verified", "full_run_passed"):
            self.assertFalse(item[key])

    def test_source_content_cannot_escape_into_projection(self):
        private = "private counterpart material: not observable"
        item = self.panel(counterpart_observable_context={"opaque": private})
        self.assertNotIn(private, str(item))
        slot = item["slots"][0]
        self.assertIsNone(slot["value"])
        self.assertEqual(slot["source_scope"], "VERIFIED_RELATION_BOUNDED_SNAPSHOT")
        self.assertEqual(slot["source_tier"], "READ_ONLY_SOURCE_REFERENCE")
        self.assertFalse(slot["promoted_to_evidence"])
        self.assertFalse(slot["completeness_verified"])

    def test_malformed_source_fails_closed(self):
        for value in ("claimed", ["private"], 1, True, 0):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "must be an object"):
                self.panel(counterpart_observable_context=value)

    def test_wrong_multiple_or_unverified_relation_rejected(self):
        with self.assertRaises(ValueError):
            build_observable_counterpart_panel(
                relation_id="relation-2", relational_state=self.state()
            )
        with self.assertRaises(ValueError):
            self.panel(ok=False)
        with self.assertRaises(ValueError):
            self.panel(relations=[{"relation_id": "relation-1"},
                                  {"relation_id": "relation-2"}])
        with self.assertRaises(ValueError):
            build_observable_counterpart_panel(relation_id="x" * 301)

    def test_source_immutable_no_implicit_identity_binding(self):
        source = {"role": "unverified", "private_claim": "not evidence"}
        before = repr(source)
        item = self.panel(counterpart_observable_context=source)
        self.assertEqual(repr(source), before)
        self.assertFalse(item["authority"]["conflates_person_or_role_aliases"])
        self.assertFalse(item["authority"]["infers_private_state_or_intent"])
        self.assertFalse(item["authority"]["mutates_consent_or_gates"])
        self.assertTrue(item["authority"]["read_only"])

    def test_canonical_section_eight_embeds_only_redacted_slot(self):
        secret = "cannot leak private counterpart payload"
        doc = build_canonical_dashboard(
            relation_id="relation-1",
            relational_state=self.state(counterpart_observable_context={"notes": secret})
        )
        section = doc["sections"][7]
        self.assertEqual(section["ordinal"], 8)
        self.assertEqual(section["section_id"], "ELLIE_OBSERVABLE_CONTEXT")
        self.assertEqual(section["status"], "PARTIAL")
        self.assertEqual(section["field_audit"], section["panel_output"]["slots"])
        self.assertNotIn(secret, str(section["panel_output"]))
        self.assertFalse(section["model_output_is_evidence"])

    def test_accessible_ui_and_fail_closed_guards(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "apps/master-system/web/routes/master/relational/index.html").read_text(encoding="utf-8")
        js = (root / "apps/master-system/web/assets/relational.js").read_text(encoding="utf-8")
        for name in ("observable-counterpart-panel", "observable-counterpart-heading",
                     "observable-counterpart-status", "observable-counterpart-fields",
                     "observable-counterpart-audit"):
            self.assertIn(f'id="{name}"', html)
        self.assertIn("function renderObservableCounterpart()", js)
        self.assertIn("panel.counterpart_private_state_verified!==false", js)
        self.assertIn("panel.consent_or_intent_verified!==false", js)
        self.assertIn("slot.value===null", js)
        self.assertIn("renderObservableCounterpart();", js)


if __name__ == "__main__":
    unittest.main()
