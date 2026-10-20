"""CAP-228 persistence/writeback panel: no fabricated receipt or durability."""
import unittest
from pathlib import Path

from services.relational.msc_persistence_writeback_panel import (
    SCHEMA, WRITEBACK_FIELDS, build_persistence_writeback_panel,
)
from services.relational.msc_canonical_dashboard import build_canonical_dashboard


class PersistenceWritebackPanelTests(unittest.TestCase):
    def state(self, **overrides):
        state = {"ok": True, "relations": [{"relation_id": "relation-1"}]}
        state.update(overrides)
        return state

    def panel(self, section_id="PERSISTENCE_RESULT", **overrides):
        return build_persistence_writeback_panel(
            section_id=section_id, relation_id="relation-1",
            relational_state=self.state(**overrides),
        )

    def test_identity_for_both_canonical_sections(self):
        for section in ("PERSISTENCE_RESULT", "WRITEBACK_VERIFICATION"):
            with self.subTest(section=section):
                item = self.panel(section)
                self.assertEqual(item["schema"], SCHEMA)
                self.assertEqual(item["source_capability"], "CAP-228")
                self.assertEqual(item["audit_unit"], "LT-AUDIT-MIG-228")
                self.assertEqual(item["section_id"], section)

    def test_writeback_field_contract_is_exact_and_ordered(self):
        self.assertEqual(WRITEBACK_FIELDS, (
            "event_ledger_horizon", "timeline_index_horizon",
            "temporal_learning_horizon", "daily_state_date",
            "event_register_horizon", "runtime_state_date",
            "current_heads_date", "writeback_receipt_id", "repair_report_status"
        ))
        self.assertEqual([x["field_id"] for x in self.panel("WRITEBACK_VERIFICATION")["slots"]],
                         list(WRITEBACK_FIELDS))

    def test_unbound_catalog_both_sections_no_op(self):
        for section in ("PERSISTENCE_RESULT", "WRITEBACK_VERIFICATION"):
            item = build_persistence_writeback_panel(section_id=section)
            self.assertEqual(item["status"], "NO_OP")
            self.assertEqual(item["scope"], "UNBOUND_CATALOG_ONLY")
            self.assertFalse(item["source_object_found"])

    def test_absent_sources_unknown_not_success(self):
        for section in ("PERSISTENCE_RESULT", "WRITEBACK_VERIFICATION"):
            item = self.panel(section)
            self.assertEqual(item["status"], "UNKNOWN")
            self.assertEqual(item["slot_status_counts"]["UNKNOWN"], item["slot_count"])
            self.assertFalse(item["writeback_executed_verified"])
            self.assertFalse(item["persisted_state_verified"])

    def test_empty_persistence_object_is_no_op_slot_not_durable_readback(self):
        item = self.panel(persistence_result={})
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertEqual(item["slots"][0]["status"], "NO_OP")
        self.assertTrue(item["source_object_found"])
        self.assertEqual(item["slots"][0]["record_count"], 0)
        self.assertFalse(item["restart_durability_verified"])

    def test_empty_writeback_object_does_not_create_receipts(self):
        item = self.panel("WRITEBACK_VERIFICATION", writeback_verification={})
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertTrue(item["source_object_found"])
        self.assertFalse(item["source_receipt_id_found"])
        self.assertTrue(all(s["status"] == "UNKNOWN" for s in item["slots"]))

    def test_receipt_id_source_does_not_prove_writeback(self):
        item = self.panel("WRITEBACK_VERIFICATION", writeback_verification={
            "writeback_receipt_id": "claimed-receipt", "repair_report_status": "PASS"
        })
        self.assertEqual(item["status"], "PARTIAL")
        self.assertTrue(item["source_receipt_id_found"])
        self.assertEqual(item["slot_status_counts"]["PARTIAL"], 2)
        self.assertFalse(item["receipt_authenticity_verified"])
        self.assertFalse(item["writeback_executed_verified"])
        self.assertFalse(item["readback_consistency_verified"])
        self.assertFalse(item["repair_report_verified"])
        self.assertFalse(item["full_run_passed"])

    def test_zero_and_false_are_present_not_silent_omissions(self):
        item = self.panel("WRITEBACK_VERIFICATION", writeback_verification={
            "event_ledger_horizon": 0, "repair_report_status": False,
        })
        slots = {x["field_id"]: x for x in item["slots"]}
        for field in ("event_ledger_horizon", "repair_report_status"):
            self.assertEqual(slots[field]["status"], "PARTIAL")
            self.assertTrue(slots[field]["source_present"])
            self.assertIsNone(slots[field]["value"])

    def test_empty_string_receipt_is_no_op_not_authenticated(self):
        item = self.panel("WRITEBACK_VERIFICATION", writeback_verification={
            "writeback_receipt_id": "",
        })
        slot = next(x for x in item["slots"] if x["field_id"] == "writeback_receipt_id")
        self.assertEqual(slot["status"], "NO_OP")
        self.assertFalse(item["receipt_authenticity_verified"])

    def test_populated_persistence_object_only_counts_source_keys(self):
        item = self.panel(persistence_result={"stored": True, "checkpoint": "claimed"})
        self.assertEqual(item["status"], "PARTIAL")
        self.assertEqual(item["slots"][0]["record_count"], 2)
        self.assertEqual(item["slots"][0]["record_count_kind"], "TOP_LEVEL_SOURCE_KEYS")
        self.assertFalse(item["write_atomicity_verified"])

    def test_explicit_relation_binding_is_not_receipt_verification(self):
        item = self.panel("WRITEBACK_VERIFICATION", writeback_verification={
            "relation_id": "relation-1", "writeback_receipt_id": "unknown",
        })
        self.assertTrue(item["source_relation_id_verified"])
        self.assertFalse(item["horizon_coherence_verified"])

    def test_source_without_relation_claim_does_not_verify_identity(self):
        item = self.panel(persistence_result={"readback": "claimed"})
        self.assertFalse(item["source_relation_id_verified"])

    def test_raw_sources_never_returned_from_both_sections(self):
        secret = "PRIVATE-RECEIPT-OR-HORIZON"
        for section, name in (("PERSISTENCE_RESULT", "persistence_result"),
                              ("WRITEBACK_VERIFICATION", "writeback_verification")):
            item = self.panel(section, **{name: {"secret": secret, "writeback_receipt_id": secret}})
            self.assertNotIn(secret, str(item))
            self.assertTrue(all(x["value"] is None for x in item["slots"]))
            self.assertTrue(all(x["promoted_to_evidence"] is False for x in item["slots"]))

    def test_wrong_types_are_rejected(self):
        for section, name in (("PERSISTENCE_RESULT", "persistence_result"),
                              ("WRITEBACK_VERIFICATION", "writeback_verification")):
            for value in ("SUCCESS", ["receipt"], True, 0):
                with self.subTest(section=section, value=value), self.assertRaisesRegex(ValueError, "must be an object"):
                    self.panel(section, **{name: value})

    def test_cross_relation_source_and_parent_scope_rejected(self):
        for section, name in (("PERSISTENCE_RESULT", "persistence_result"),
                              ("WRITEBACK_VERIFICATION", "writeback_verification")):
            for bad in ("relation-2", None, ""):
                with self.subTest(section=section, bad=bad), self.assertRaisesRegex(ValueError, "cross-relation"):
                    self.panel(section, **{name: {"relation_id": bad}})
        with self.assertRaises(ValueError):
            self.panel("PERSISTENCE_RESULT", ok=False)
        with self.assertRaises(ValueError):
            self.panel("PERSISTENCE_RESULT", relations=[{"relation_id": "relation-2"}])
        with self.assertRaises(ValueError):
            self.panel("PERSISTENCE_RESULT", relations=[{"relation_id": "relation-1"}, {"relation_id": "relation-2"}])
        with self.assertRaises(ValueError):
            build_persistence_writeback_panel(section_id="PERSISTENCE_RESULT", relation_id="x" * 301)

    def test_unknown_section_and_invalid_state_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "unsupported canonical section"):
            build_persistence_writeback_panel(section_id="FINAL_RUN_RECEIPT")
        with self.assertRaises(ValueError):
            build_persistence_writeback_panel(section_id="PERSISTENCE_RESULT", relation_id="relation-1", relational_state="wrong")

    def test_projection_does_not_mutate_or_execute_writeback(self):
        source = {"writeback_receipt_id": "pretend", "event_ledger_horizon": 5}
        before = repr(source)
        item = self.panel("WRITEBACK_VERIFICATION", writeback_verification=source)
        self.assertEqual(repr(source), before)
        self.assertTrue(item["authority"]["read_only"])
        self.assertFalse(item["authority"]["runs_persistence_or_readback"])
        self.assertFalse(item["authority"]["writes_storage_or_head_state"])
        self.assertFalse(item["authority"]["fabricates_receipt_or_repair_report"])

    def test_canonical_sections_twenty_six_and_twenty_seven_redacted(self):
        secret = "confidential-readback"
        doc = build_canonical_dashboard(
            relation_id="relation-1", relational_state=self.state(
                persistence_result={"private": secret},
                writeback_verification={"writeback_receipt_id": secret},
            ),
        )
        persistence, writeback = doc["sections"][25], doc["sections"][26]
        self.assertEqual((persistence["ordinal"], writeback["ordinal"]), (26, 27))
        self.assertEqual(persistence["section_id"], "PERSISTENCE_RESULT")
        self.assertEqual(writeback["section_id"], "WRITEBACK_VERIFICATION")
        self.assertEqual(persistence["status"], "PARTIAL")
        self.assertEqual(writeback["status"], "PARTIAL")
        self.assertEqual(len(writeback["field_audit"]), 9)
        self.assertEqual(persistence["field_audit"], persistence["panel_output"]["slots"])
        self.assertEqual(writeback["field_audit"], writeback["panel_output"]["slots"])
        self.assertNotIn(secret, str(persistence))
        self.assertNotIn(secret, str(writeback))
        self.assertFalse(writeback["model_output_is_evidence"])

    def test_ui_renders_both_sections_with_nonauthority_checks(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "apps/master-system/web/routes/master/relational/index.html").read_text(encoding="utf-8")
        js = (root / "apps/master-system/web/assets/relational.js").read_text(encoding="utf-8")
        for name in ("persistence-writeback-panel", "persistence-writeback-heading",
                     "persistence-writeback-status", "persistence-writeback-fields",
                     "persistence-writeback-audit"):
            self.assertIn('id="' + name + '"', html)
        self.assertIn("function renderPersistenceWriteback()", js)
        self.assertIn("sections[25]", js)
        self.assertIn("sections[26]", js)
        self.assertIn("panel.receipt_authenticity_verified!==false", js)
        self.assertIn("panel.readback_consistency_verified!==false", js)
        self.assertIn("slot.value===null", js)
        self.assertIn("renderPersistenceWriteback();", js)


if __name__ == "__main__":
    unittest.main()
