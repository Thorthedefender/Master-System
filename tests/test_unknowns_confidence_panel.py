"""CAP-227 Unknowns/Confidence panel: uncertainty preserved, relation bounded."""
import unittest
from pathlib import Path

from services.relational.msc_unknowns_confidence_panel import (
    SCHEMA, SOURCE_FIELD, build_unknowns_confidence_panel,
)
from services.relational.msc_canonical_dashboard import build_canonical_dashboard


class UnknownsConfidencePanelTests(unittest.TestCase):
    def state(self, **overrides):
        state = {"ok": True, "relations": [{"relation_id": "relation-1"}]}
        state.update(overrides)
        return state

    def panel(self, **overrides):
        return build_unknowns_confidence_panel(
            relation_id="relation-1", relational_state=self.state(**overrides)
        )

    def test_identity_and_one_opaque_slot(self):
        doc = self.panel()
        self.assertEqual(doc["schema"], SCHEMA)
        self.assertEqual(doc["source_capability"], "CAP-227")
        self.assertEqual(doc["audit_unit"], "LT-AUDIT-MIG-227")
        self.assertEqual(doc["slot_count"], 1)
        self.assertEqual(doc["slots"][0]["field_id"], SOURCE_FIELD)

    def test_unbound_is_catalog_no_op(self):
        doc = build_unknowns_confidence_panel()
        self.assertEqual(doc["status"], "NO_OP")
        self.assertEqual(doc["scope"], "UNBOUND_CATALOG_ONLY")
        self.assertFalse(doc["unknowns_confidence_source_found"])

    def test_absent_source_remains_unknown_not_negative(self):
        doc = self.panel()
        self.assertEqual(doc["status"], "UNKNOWN")
        self.assertEqual(doc["slot_status_counts"]["UNKNOWN"], 1)
        self.assertIsNone(doc["slots"][0]["record_count"])
        self.assertFalse(doc["missingness_interpreted_as_negative"])

    def test_empty_object_is_no_op_slot_without_parent_certainty(self):
        doc = self.panel(unknowns_and_confidence={})
        self.assertEqual(doc["status"], "UNKNOWN")
        self.assertEqual(doc["slots"][0]["status"], "NO_OP")
        self.assertEqual(doc["slots"][0]["record_count"], 0)
        self.assertFalse(doc["uncertainty_collapsed_to_certainty"])

    def test_populated_censored_source_cannot_certify_coverage(self):
        doc = self.panel(unknowns_and_confidence={
            "coverage": "CENSORED", "confidence": "HIGH", "direction": "POSITIVE"
        })
        self.assertEqual(doc["status"], "PARTIAL")
        self.assertEqual(doc["slots"][0]["record_count"], 3)
        self.assertFalse(doc["missingness_coverage_verified"])
        self.assertFalse(doc["censoring_and_conflicts_verified"])
        self.assertFalse(doc["confidence_calibration_verified"])
        self.assertFalse(doc["confidence_direction_verified"])

    def test_conflicting_source_is_not_collapsed_to_confidence(self):
        doc = self.panel(unknowns_and_confidence={"conflicts": ["a", "b"]})
        self.assertFalse(doc["confidence_score_inferred"])
        self.assertFalse(doc["uncertainty_collapsed_to_certainty"])
        self.assertFalse(doc["full_run_passed"])

    def test_source_key_count_is_not_number_of_unknowns(self):
        doc = self.panel(unknowns_and_confidence={"unknowns": [1, 2, 3], "quality": None})
        self.assertEqual(doc["slots"][0]["record_count"], 2)
        self.assertEqual(doc["slots"][0]["record_count_kind"], "TOP_LEVEL_SOURCE_KEYS")
        self.assertFalse(doc["unknowns_enumeration_verified"])

    def test_matching_source_relation_only_verifies_identity(self):
        doc = self.panel(unknowns_and_confidence={"relation_id": "relation-1"})
        self.assertTrue(doc["source_relation_id_verified"])
        self.assertFalse(doc["source_lineage_verified"])
        self.assertFalse(doc["domain_parity_verified"])

    def test_unidentified_source_relation_is_unverified(self):
        doc = self.panel(unknowns_and_confidence={"unknown": True})
        self.assertFalse(doc["source_relation_id_verified"])
        self.assertEqual(doc["status"], "PARTIAL")

    def test_raw_uncertainty_or_private_text_not_disclosed(self):
        private = "confidential-personal-unknown"
        doc = self.panel(unknowns_and_confidence={"private": private, "score": 0.95})
        self.assertNotIn(private, str(doc))
        self.assertNotIn("0.95", str(doc))
        self.assertIsNone(doc["slots"][0]["value"])
        self.assertFalse(doc["slots"][0]["promoted_to_evidence"])
        self.assertFalse(doc["slots"][0]["completeness_verified"])

    def test_bad_source_shapes_fail_closed(self):
        for raw in ("UNKNOWN", ["gap"], 0, 0.99, False):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, "must be an object"):
                self.panel(unknowns_and_confidence=raw)

    def test_explicit_cross_relation_sources_rejected(self):
        for raw in ("relation-2", None, ""):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, "cross-relation"):
                self.panel(unknowns_and_confidence={"relation_id": raw})

    def test_wrong_parent_scope_rejected(self):
        with self.assertRaises(ValueError):
            build_unknowns_confidence_panel(relation_id="relation-2", relational_state=self.state())
        with self.assertRaises(ValueError):
            self.panel(ok=False)
        with self.assertRaises(ValueError):
            self.panel(relations=[{"relation_id": "relation-1"}, {"relation_id": "relation-2"}])
        with self.assertRaises(ValueError):
            build_unknowns_confidence_panel(relation_id="x" * 301)
        with self.assertRaises(ValueError):
            build_unknowns_confidence_panel(relation_id="relation-1", relational_state="broken")

    def test_projection_never_modifies_source_or_calls_engines(self):
        source = {"confidence": {"value": 0.4}, "coverage": "PARTIAL"}
        before = repr(source)
        doc = self.panel(unknowns_and_confidence=source)
        self.assertEqual(repr(source), before)
        self.assertTrue(doc["authority"]["read_only"])
        self.assertFalse(doc["authority"]["runs_confidence_or_uncertainty_engine"])
        self.assertFalse(doc["authority"]["promotes_unknowns_to_negative_evidence"])
        self.assertFalse(doc["authority"]["mutates_counterpart_or_relationship_wall"])

    def test_canonical_section_twenty_four_redacts_source(self):
        private = "private-source-unknown"
        doc = build_canonical_dashboard(
            relation_id="relation-1",
            relational_state=self.state(unknowns_and_confidence={"private": private})
        )
        section = doc["sections"][23]
        self.assertEqual(section["ordinal"], 24)
        self.assertEqual(section["section_id"], "UNKNOWNS_AND_CONFIDENCE")
        self.assertEqual(section["status"], "PARTIAL")
        self.assertEqual(section["field_audit"], section["panel_output"]["slots"])
        self.assertNotIn(private, str(section))
        self.assertFalse(section["model_output_is_evidence"])

    def test_ui_guards_coverage_confidence_and_nonpromotion(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "apps/master-system/web/routes/master/relational/index.html").read_text(encoding="utf-8")
        js = (root / "apps/master-system/web/assets/relational.js").read_text(encoding="utf-8")
        for name in ("unknowns-confidence-panel", "unknowns-confidence-heading",
                     "unknowns-confidence-status", "unknowns-confidence-fields",
                     "unknowns-confidence-audit"):
            self.assertIn('id="' + name + '"', html)
        self.assertIn("function renderUnknownsConfidence()", js)
        self.assertIn("sections[23]", js)
        self.assertIn("panel.missingness_interpreted_as_negative!==false", js)
        self.assertIn("panel.confidence_calibration_verified!==false", js)
        self.assertIn("panel.uncertainty_collapsed_to_certainty!==false", js)
        self.assertIn("slot.value===null", js)
        self.assertIn("renderUnknownsConfidence();", js)


if __name__ == "__main__":
    unittest.main()
