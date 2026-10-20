"""CAP-232 / REP-019 Historical Wall bounded source report regression fixtures."""
import unittest
from pathlib import Path

from services.relational.msc_historical_wall_report import (
    SCHEMA, SOURCE_FIELDS, REPORT_OBLIGATIONS, build_historical_wall_report,
)
from services.relational.msc_canonical_dashboard import build_canonical_dashboard


class HistoricalWallReportTests(unittest.TestCase):
    def state(self, **overrides):
        state = {"ok": True, "relations": [{"relation_id": "relation-1"}]}
        state.update(overrides)
        return state

    def report(self, **overrides):
        return build_historical_wall_report(
            relation_id="relation-1", relational_state=self.state(**overrides)
        )

    def test_contract_identity_and_five_historical_sources(self):
        doc = self.report()
        self.assertEqual(doc["schema"], SCHEMA)
        self.assertEqual(doc["source_capability"], "CAP-232")
        self.assertEqual(doc["audit_unit"], "LT-AUDIT-MIG-232")
        self.assertEqual(doc["report_id"], "REP-019")
        self.assertEqual([x["field_id"] for x in doc["slots"]], list(SOURCE_FIELDS))
        self.assertEqual(doc["slot_count"], 5)

    def test_all_six_historical_report_obligations_remain_unknown(self):
        doc = self.report(migration_wall_snapshots=[{"relation_id": "relation-1"}])
        self.assertEqual(doc["report_obligation_count"], 6)
        self.assertEqual([x["field_id"] for x in doc["report_obligations"]],
                         list(REPORT_OBLIGATIONS))
        self.assertTrue(all(x["status"] == "UNKNOWN" and x["verified"] is False
                            and x["value"] is None for x in doc["report_obligations"]))

    def test_unbound_catalog_no_op(self):
        doc = build_historical_wall_report()
        self.assertEqual(doc["status"], "NO_OP")
        self.assertEqual(doc["scope"], "UNBOUND_CATALOG_ONLY")
        self.assertEqual(doc["slot_status_counts"]["NO_OP"], 5)

    def test_missing_historical_sources_remain_unknown(self):
        doc = self.report()
        self.assertEqual(doc["status"], "UNKNOWN")
        self.assertEqual(doc["slot_status_counts"]["UNKNOWN"], 5)
        self.assertFalse(doc["historical_state_reconstructed_verified"])

    def test_empty_sources_are_not_an_empty_valid_wall(self):
        doc = self.report(**{field: [] for field in SOURCE_FIELDS})
        self.assertEqual(doc["status"], "UNKNOWN")
        self.assertEqual(doc["slot_status_counts"]["NO_OP"], 5)
        self.assertFalse(doc["calendar_lock_verified"])

    def test_imported_snapshot_is_only_partial_source(self):
        doc = self.report(migration_wall_snapshots=[{
            "relation_id": "relation-1", "source_local_date": "2026-09-18",
            "r": 4.0, "usable_as_current_seed": False,
        }])
        self.assertEqual(doc["status"], "PARTIAL")
        self.assertEqual(doc["slot_status_counts"]["PARTIAL"], 1)
        self.assertFalse(doc["topology_verified"])
        self.assertFalse(doc["frontier_verified"])
        self.assertFalse(doc["historical_numeric_support_verified"])

    def test_historical_head_seed_not_native_or_live(self):
        doc = self.report(migration_head_seeds=[{
            "relation_id": "relation-1", "seed": {"r": 5.0}
        }])
        self.assertFalse(doc["historical_vs_live_separation_verified"])
        self.assertFalse(doc["legacy_import_promoted_to_native"])
        self.assertFalse(doc["authority"]["promotes_historical_to_native"])

    def test_snapshot_inventory_not_verified_calendar_cutoff(self):
        doc = self.report(snapshots=[{"relation_id": "relation-1", "as_of_time": "2025-01-01"}])
        self.assertFalse(doc["source_cutoff_verified"])
        self.assertFalse(doc["calendar_lock_verified"])
        self.assertFalse(doc["version_pin_verified"])

    def test_eod_closes_do_not_backfill_historical_measurement(self):
        doc = self.report(eod_closes=[{"relation_id": "relation-1", "frozen": True}])
        self.assertFalse(doc["historical_state_reconstructed_verified"])
        self.assertFalse(doc["hindsight_used_as_historical_evidence"])
        self.assertFalse(doc["full_run_passed"])

    def test_measurement_cutovers_not_history_rewrite(self):
        doc = self.report(measurement_cutovers=[{
            "relation_id": "relation-1", "historical_snapshots_rewritten": False
        }])
        self.assertFalse(doc["topology_verified"])
        self.assertFalse(doc["authority"]["mutates_historical_sources_or_imports"])

    def test_bounded_counts_not_complete_source_horizons(self):
        doc = self.report(migration_wall_snapshots=[
            {"relation_id": "relation-1"}, {"relation_id": "relation-1"}
        ])
        slot = doc["slots"][0]
        self.assertEqual(slot["record_count"], 2)
        self.assertEqual(slot["record_count_kind"], "BOUNDED_INVENTORY_ROWS")
        self.assertFalse(doc["inventory_complete"])

    def test_confidential_source_never_appears_in_report(self):
        secret = "very-private-wall-source"
        doc = self.report(migration_wall_snapshots=[{
            "relation_id": "relation-1", "raw": secret, "r_value": 6.1
        }])
        self.assertNotIn(secret, str(doc))
        self.assertNotIn("6.1", str(doc))
        self.assertTrue(all(x["value"] is None and x["promoted_to_evidence"] is False
                            for x in doc["slots"]))

    def test_invalid_source_types_rejected(self):
        for key in SOURCE_FIELDS:
            for bad in ({}, "unknown", 3):
                with self.subTest(key=key, bad=bad), self.assertRaisesRegex(ValueError, "object rows"):
                    self.report(**{key: bad})

    def test_mixed_or_unscoped_relation_records_rejected(self):
        for key in SOURCE_FIELDS:
            for row in ({"relation_id": "relation-2"}, {}, {"relation_id": None}):
                with self.subTest(key=key, row=row), self.assertRaisesRegex(ValueError, "relation-matched"):
                    self.report(**{key: [row]})

    def test_nonobject_source_rows_rejected(self):
        with self.assertRaises(ValueError):
            self.report(migration_head_seeds=["unscoped"])

    def test_parent_scope_integrity(self):
        with self.assertRaises(ValueError):
            self.report(ok=False)
        with self.assertRaises(ValueError):
            self.report(relations=[{"relation_id": "relation-1"}, {"relation_id": "relation-2"}])
        with self.assertRaises(ValueError):
            build_historical_wall_report(relation_id="relation-2", relational_state=self.state())
        with self.assertRaises(ValueError):
            build_historical_wall_report(relation_id="relation-1", relational_state="bad")
        with self.assertRaises(ValueError):
            build_historical_wall_report(relation_id="x" * 301)

    def test_does_not_modify_source_or_execute_replay(self):
        src = [{"relation_id": "relation-1", "source_local_date": "2026-09-18"}]
        before = repr(src)
        doc = self.report(migration_wall_snapshots=src)
        self.assertEqual(repr(src), before)
        self.assertTrue(doc["authority"]["read_only"])
        self.assertFalse(doc["authority"]["runs_replay_recalibration_or_ingest"])
        self.assertFalse(doc["authority"]["mutates_live_or_formal_wall"])
        self.assertFalse(doc["authority"]["creates_persisted_wall_or_receipt"])

    def test_canonical_report_is_separate_from_the_required_28_sections(self):
        secret = "historical-source-hidden"
        doc = build_canonical_dashboard(
            relation_id="relation-1",
            relational_state=self.state(migration_wall_snapshots=[{
                "relation_id": "relation-1", "secret": secret
            }]),
        )
        report = doc["historical_wall_report"]
        self.assertEqual(doc["section_count"], 28)
        self.assertEqual(doc["sections"][27]["section_id"], "FINAL_RUN_RECEIPT")
        self.assertEqual(report["status"], "PARTIAL")
        self.assertNotIn(secret, str(report))
        self.assertFalse(doc["contract_audit"]["full_run_passed"])

    def test_ui_guards_and_source_separation(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "apps/master-system/web/routes/master/relational/index.html").read_text(encoding="utf-8")
        js = (root / "apps/master-system/web/assets/relational.js").read_text(encoding="utf-8")
        for key in ("historical-wall-report", "historical-wall-heading", "historical-wall-status",
                    "historical-wall-fields", "historical-wall-audit"):
            self.assertIn('id="' + key + '"', html)
        for key in ("function renderHistoricalWall()", "contract?.historical_wall_report",
                    "report.historical_numeric_support_verified!==false",
                    "report.legacy_import_promoted_to_native!==false",
                    "slot.value===null", "renderHistoricalWall();"):
            self.assertIn(key, js)


if __name__ == "__main__":
    unittest.main()
