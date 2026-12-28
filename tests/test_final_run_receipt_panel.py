"""CAP-229 Final Run Receipt source audit: no fake run or receipt validation."""
import unittest
from pathlib import Path

from services.relational.msc_final_run_receipt_panel import (
    SCHEMA, SOURCE_FIELD, build_final_run_receipt_panel,
)
from services.relational.msc_canonical_dashboard import build_canonical_dashboard


class FinalRunReceiptPanelTests(unittest.TestCase):
    def state(self, **overrides):
        state = {"ok": True, "relations": [{"relation_id": "relation-1"}]}
        state.update(overrides)
        return state

    def panel(self, **overrides):
        return build_final_run_receipt_panel(
            relation_id="relation-1", relational_state=self.state(**overrides)
        )

    def test_identity_one_slot_and_receipt_source(self):
        doc = self.panel()
        self.assertEqual(doc["schema"], SCHEMA)
        self.assertEqual(doc["source_capability"], "CAP-229")
        self.assertEqual(doc["audit_unit"], "LT-AUDIT-MIG-229")
        self.assertEqual(doc["slot_count"], 1)
        self.assertEqual(doc["slots"][0]["field_id"], SOURCE_FIELD)

    def test_unbound_catalog_never_claims_execution(self):
        doc = build_final_run_receipt_panel()
        self.assertEqual(doc["status"], "NO_OP")
        self.assertEqual(doc["scope"], "UNBOUND_CATALOG_ONLY")
        self.assertFalse(doc["final_receipt_source_found"])
        self.assertFalse(doc["full_run_passed"])

    def test_missing_receipt_is_unknown(self):
        doc = self.panel()
        self.assertEqual(doc["status"], "UNKNOWN")
        self.assertEqual(doc["slot_status_counts"]["UNKNOWN"], 1)
        self.assertIsNone(doc["slots"][0]["record_count"])
        self.assertFalse(doc["receipt_authenticity_verified"])

    def test_empty_receipt_object_is_not_successful_run(self):
        doc = self.panel(final_run_receipt={})
        self.assertEqual(doc["status"], "UNKNOWN")
        self.assertEqual(doc["slots"][0]["status"], "NO_OP")
        self.assertEqual(doc["slots"][0]["record_count"], 0)
        self.assertFalse(doc["native_receipt_verified"])

    def test_claimed_pass_does_not_verify_run_or_readback(self):
        doc = self.panel(final_run_receipt={
            "status": "PASS", "run_id": "claimed-run", "readback": "OK"
        })
        self.assertEqual(doc["status"], "PARTIAL")
        self.assertFalse(doc["receipt_run_identity_verified"])
        self.assertFalse(doc["engine_execution_verified"])
        self.assertFalse(doc["required_sections_passed_verified"])
        self.assertFalse(doc["writeback_and_readback_verified"])
        self.assertFalse(doc["full_run_passed"])

    def test_historical_close_cannot_become_native_receipt(self):
        doc = self.panel(final_run_receipt={
            "source": "LT-GE-EOD-CLOSE-1.2", "close_id": "legacy-2026-09-18"
        })
        self.assertFalse(doc["native_receipt_verified"])
        self.assertFalse(doc["historical_live_separation_verified"])
        self.assertFalse(doc["authority"]["promotes_historical_close_to_native_receipt"])

    def test_receipt_source_key_count_is_not_run_count(self):
        doc = self.panel(final_run_receipt={"run_id": "x", "result": "PASS"})
        self.assertEqual(doc["slots"][0]["record_count"], 2)
        self.assertEqual(doc["slots"][0]["record_count_kind"], "TOP_LEVEL_SOURCE_KEYS")
        self.assertFalse(doc["post_repair_validation_verified"])

    def test_matching_relation_claim_only_verifies_identity(self):
        doc = self.panel(final_run_receipt={"relation_id": "relation-1"})
        self.assertTrue(doc["source_relation_id_verified"])
        self.assertFalse(doc["receipt_source_lineage_verified"])
        self.assertFalse(doc["receipt_authenticity_verified"])

    def test_absent_receipt_relation_identity_unverified(self):
        doc = self.panel(final_run_receipt={"status": "COMPLETE"})
        self.assertFalse(doc["source_relation_id_verified"])
        self.assertEqual(doc["status"], "PARTIAL")

    def test_sensitive_receipt_contents_never_disclosed(self):
        secret = "private-run-token-and-receipt-hash"
        doc = self.panel(final_run_receipt={"secret": secret, "score": 0.984321})
        self.assertNotIn(secret, str(doc))
        self.assertNotIn("0.984321", str(doc))
        self.assertIsNone(doc["slots"][0]["value"])
        self.assertFalse(doc["slots"][0]["promoted_to_evidence"])
        self.assertFalse(doc["slots"][0]["completeness_verified"])

    def test_malformed_source_rejected(self):
        for value in ("PASS", ["run"], True, 1, 0.0):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "must be an object"):
                self.panel(final_run_receipt=value)

    def test_explicit_cross_relation_receipt_rejected(self):
        for value in ("relation-2", None, ""):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "cross-relation"):
                self.panel(final_run_receipt={"relation_id": value})

    def test_invalid_parent_relation_rejected(self):
        with self.assertRaises(ValueError):
            build_final_run_receipt_panel(relation_id="relation-2", relational_state=self.state())
        with self.assertRaises(ValueError):
            self.panel(ok=False)
        with self.assertRaises(ValueError):
            self.panel(relations=[{"relation_id": "relation-1"}, {"relation_id": "relation-2"}])
        with self.assertRaises(ValueError):
            build_final_run_receipt_panel(relation_id="x" * 301)
        with self.assertRaises(ValueError):
            build_final_run_receipt_panel(relation_id="relation-1", relational_state="invalid")

    def test_no_mutation_or_receipt_execution(self):
        source = {"status": "PASS", "run_id": "untrusted"}
        before = repr(source)
        doc = self.panel(final_run_receipt=source)
        self.assertEqual(before, repr(source))
        self.assertTrue(doc["authority"]["read_only"])
        self.assertFalse(doc["authority"]["runs_engines_or_writeback"])
        self.assertFalse(doc["authority"]["mutates_storage_or_historian"])
        self.assertFalse(doc["authority"]["fabricates_receipt_or_validation_pass"])

    def test_canonical_section_28_redacts_final_receipt(self):
        secret = "hidden-final-run-payload"
        doc = build_canonical_dashboard(
            relation_id="relation-1",
            relational_state=self.state(final_run_receipt={"private": secret}),
        )
        section = doc["sections"][27]
        self.assertEqual(section["ordinal"], 28)
        self.assertEqual(section["section_id"], "FINAL_RUN_RECEIPT")
        self.assertEqual(section["status"], "PARTIAL")
        self.assertEqual(section["field_audit"], section["panel_output"]["slots"])
        self.assertNotIn(secret, str(section))
        self.assertFalse(section["model_output_is_evidence"])
        self.assertFalse(doc["contract_audit"]["full_run_passed"])

    def test_ui_guards_nonexecution_and_receipt_invalidity(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "apps/master-system/web/routes/master/relational/index.html").read_text(encoding="utf-8")
        js = (root / "apps/master-system/web/assets/relational.js").read_text(encoding="utf-8")
        for name in ("final-run-receipt-panel", "final-run-receipt-heading",
                     "final-run-receipt-status", "final-run-receipt-fields",
                     "final-run-receipt-audit"):
            self.assertIn('id="' + name + '"', html)
        self.assertIn("function renderFinalRunReceipt()", js)
        self.assertIn("sections[27]", js)
        self.assertIn("panel.receipt_authenticity_verified!==false", js)
        self.assertIn("panel.native_receipt_verified!==false", js)
        self.assertIn("panel.full_run_passed!==false", js)
        self.assertIn("slot.value===null", js)
        self.assertIn("renderFinalRunReceipt();", js)


if __name__ == "__main__":
    unittest.main()
