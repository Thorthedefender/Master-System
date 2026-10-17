"""CAP-231 / REP-018 Formal EOD Master Wall report source boundary tests."""
import unittest
from pathlib import Path

from services.relational.msc_formal_eod_master_wall_report import (
    SCHEMA, SOURCE_FIELDS, REPORT_OBLIGATIONS, build_formal_eod_master_wall_report,
)
from services.relational.msc_canonical_dashboard import build_canonical_dashboard


class FormalEODMasterWallReportTests(unittest.TestCase):
    def state(self, **overrides):
        source = {"ok": True, "relations": [{"relation_id": "relation-1"}]}
        source.update(overrides)
        return source

    def report(self, **overrides):
        return build_formal_eod_master_wall_report(
            relation_id="relation-1", relational_state=self.state(**overrides),
        )

    def test_report_identity_and_five_source_slots(self):
        x = self.report()
        self.assertEqual(x["schema"], SCHEMA)
        self.assertEqual(x["source_capability"], "CAP-231")
        self.assertEqual(x["audit_unit"], "LT-AUDIT-MIG-231")
        self.assertEqual(x["report_id"], "REP-018")
        self.assertEqual([s["field_id"] for s in x["slots"]], list(SOURCE_FIELDS))
        self.assertEqual(x["slot_count"], 5)

    def test_six_report_obligations_remain_unverified(self):
        x = self.report(eod_closes=[{"relation_id": "relation-1", "frozen": True}])
        self.assertEqual(x["report_obligation_count"], 6)
        self.assertEqual([s["field_id"] for s in x["report_obligations"]], list(REPORT_OBLIGATIONS))
        self.assertTrue(all(s["status"] == "UNKNOWN" for s in x["report_obligations"]))
        self.assertTrue(all(s["verified"] is False and s["value"] is None
                            for s in x["report_obligations"]))

    def test_unbound_catalog_is_no_op(self):
        x = build_formal_eod_master_wall_report()
        self.assertEqual(x["scope"], "UNBOUND_CATALOG_ONLY")
        self.assertEqual(x["status"], "NO_OP")
        self.assertEqual(x["slot_status_counts"]["NO_OP"], 5)

    def test_missing_sources_remain_unknown(self):
        x = self.report()
        self.assertEqual(x["status"], "UNKNOWN")
        self.assertEqual(x["slot_status_counts"]["UNKNOWN"], 5)
        self.assertFalse(x["frozen_formal_state_verified"])

    def test_explicitly_empty_sources_do_not_imply_clean_close(self):
        x = self.report(**{key: [] for key in SOURCE_FIELDS})
        self.assertEqual(x["status"], "UNKNOWN")
        self.assertEqual(x["slot_status_counts"]["NO_OP"], 5)
        self.assertFalse(x["native_close_receipt_verified"])

    def test_populated_native_close_is_only_sourced_partial(self):
        x = self.report(eod_closes=[{"relation_id": "relation-1", "frozen": True,
                                     "close_status": "PASS"}])
        self.assertEqual(x["status"], "PARTIAL")
        self.assertEqual(x["slot_status_counts"]["PARTIAL"], 1)
        self.assertFalse(x["frozen_formal_state_verified"])
        self.assertFalse(x["writeback_readback_verified"])
        self.assertFalse(x["full_run_passed"])

    def test_native_formal_inventory_not_verified_wall(self):
        x = self.report(formal_states=[{"relation_id": "relation-1", "active": True}])
        self.assertEqual(x["slots"][1]["status"], "PARTIAL")
        self.assertFalse(x["selection_enactment_verified"])
        self.assertFalse(x["formal_delta_morphology_verified"])

    def test_snapshots_cannot_certify_eod_freeze(self):
        x = self.report(snapshots=[{"relation_id": "relation-1", "kind": "PROVISIONAL"}])
        self.assertFalse(x["frozen_formal_state_verified"])
        self.assertFalse(x["source_lineage_verified"])

    def test_historical_wall_import_is_separate_from_native(self):
        x = self.report(migration_wall_snapshots=[{"relation_id": "relation-1",
                                                    "usable_as_current_seed": True}])
        self.assertTrue(x["legacy_import_separated_from_native"])
        self.assertFalse(x["migration_source_promoted_to_native_formal"])
        self.assertFalse(x["native_close_receipt_verified"])
        self.assertFalse(x["authority"]["promotes_historical_to_native"])

    def test_migration_head_seed_does_not_make_current_formal_state(self):
        x = self.report(migration_head_seeds=[{"relation_id": "relation-1",
                                               "source_local_date": "2026-09-18"}])
        self.assertFalse(x["frozen_formal_state_verified"])
        self.assertFalse(x["exact_source_horizon_verified"])

    def test_bounded_counts_not_complete_inventory(self):
        x = self.report(eod_closes=[{"relation_id": "relation-1"} for _ in range(3)])
        self.assertEqual(x["slots"][0]["record_count"], 3)
        self.assertEqual(x["slots"][0]["record_count_kind"], "BOUNDED_INVENTORY_ROWS")
        self.assertFalse(x["inventory_complete"])

    def test_no_private_eod_values_or_ids_exported(self):
        secret = "private-formal-wall-or-close-token"
        x = self.report(eod_closes=[{"relation_id": "relation-1", "private": secret}],
                        snapshots=[{"relation_id": "relation-1", "raw": secret}])
        self.assertNotIn(secret, str(x))
        self.assertTrue(all(s["value"] is None for s in x["slots"]))
        self.assertTrue(all(s["promoted_to_evidence"] is False for s in x["slots"]))

    def test_rejects_wrong_source_types(self):
        for field, bad in (("eod_closes", {}), ("formal_states", "yes"),
                           ("snapshots", 5), ("migration_wall_snapshots", {}),
                           ("migration_head_seeds", True)):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "object rows"):
                self.report(**{field: bad})

    def test_rejects_wrong_relation_and_missing_row_ids(self):
        for field in SOURCE_FIELDS:
            for bad in ("relation-2", None):
                with self.subTest(field=field, bad=bad), self.assertRaisesRegex(ValueError, "relation-matched"):
                    self.report(**{field: [{"relation_id": bad}]})

    def test_rejects_nondict_rows(self):
        with self.assertRaises(ValueError):
            self.report(eod_closes=["unscoped"])

    def test_verified_parent_relation_is_mandatory(self):
        with self.assertRaises(ValueError):
            self.report(ok=False)
        with self.assertRaises(ValueError):
            self.report(relations=[{"relation_id": "relation-1"}, {"relation_id": "relation-2"}])
        with self.assertRaises(ValueError):
            build_formal_eod_master_wall_report(relation_id="relation-2", relational_state=self.state())
        with self.assertRaises(ValueError):
            build_formal_eod_master_wall_report(relation_id="relation-1", relational_state="wrong")
        with self.assertRaises(ValueError):
            build_formal_eod_master_wall_report(relation_id="x" * 301)

    def test_no_mutation_of_eod_source_or_authority(self):
        records = [{"relation_id": "relation-1", "frozen": True}]
        before = repr(records)
        x = self.report(eod_closes=records)
        self.assertEqual(repr(records), before)
        self.assertTrue(x["authority"]["read_only"])
        self.assertFalse(x["authority"]["mutates_formal_or_live_wall"])
        self.assertFalse(x["authority"]["runs_eod_replay_or_calibration"])
        self.assertFalse(x["authority"]["creates_close_or_writeback_receipt"])

    def test_canonical_dashboard_attaches_outside_required_sections(self):
        secret = "private-close"
        doc = build_canonical_dashboard(
            relation_id="relation-1",
            relational_state=self.state(eod_closes=[{"relation_id": "relation-1", "private": secret}])
        )
        x = doc["formal_eod_master_wall_report"]
        self.assertEqual(doc["section_count"], 28)
        self.assertEqual(doc["sections"][27]["section_id"], "FINAL_RUN_RECEIPT")
        self.assertEqual(x["status"], "PARTIAL")
        self.assertNotIn(secret, str(x))
        self.assertFalse(doc["contract_audit"]["full_run_passed"])

    def test_read_only_ui_and_fail_closed_guards(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "apps/master-system/web/routes/master/relational/index.html").read_text(encoding="utf-8")
        js = (root / "apps/master-system/web/assets/relational.js").read_text(encoding="utf-8")
        for name in ("formal-eod-master-wall-report", "formal-eod-master-wall-heading",
                     "formal-eod-master-wall-status", "formal-eod-master-wall-fields",
                     "formal-eod-master-wall-audit"):
            self.assertIn('id="' + name + '"', html)
        for marker in ("function renderFormalEODMasterWall()", "contract?.formal_eod_master_wall_report",
                       "report.native_close_receipt_verified!==false",
                       "report.migration_source_promoted_to_native_formal!==false",
                       "slot.value===null", "renderFormalEODMasterWall();"):
            self.assertIn(marker, js)


if __name__ == "__main__":
    unittest.main()
