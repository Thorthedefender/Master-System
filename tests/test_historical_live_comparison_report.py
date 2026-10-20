"""CAP-233 / REP-020 comparison reporting must not fabricate numeric change."""
import unittest
from pathlib import Path

from services.relational.msc_historical_live_comparison_report import (
    SCHEMA, SOURCE_FIELDS, REPORT_OBLIGATIONS, build_historical_live_comparison_report,
)
from services.relational.msc_canonical_dashboard import build_canonical_dashboard


class HistoricalLiveComparisonTests(unittest.TestCase):
    def state(self, **kw):
        s = {"ok": True, "relations": [{"relation_id": "relation-1"}]}
        s.update(kw)
        return s

    def report(self, **kw):
        return build_historical_live_comparison_report(
            relation_id="relation-1", relational_state=self.state(**kw))

    def test_identity_source_lanes_and_order(self):
        r = self.report()
        self.assertEqual(r["schema"], SCHEMA)
        self.assertEqual(r["source_capability"], "CAP-233")
        self.assertEqual(r["audit_unit"], "LT-AUDIT-MIG-233")
        self.assertEqual(r["report_id"], "REP-020")
        self.assertEqual(r["slot_count"], 6)
        self.assertEqual([(s["field_id"], s["source_lane"]) for s in r["slots"]], list(SOURCE_FIELDS))

    def test_all_seven_comparison_obligations_explicit_unknown(self):
        r = self.report(migration_wall_snapshots=[{"relation_id": "relation-1"}])
        self.assertEqual(r["report_obligation_count"], 7)
        self.assertEqual([x["field_id"] for x in r["report_obligations"]], list(REPORT_OBLIGATIONS))
        self.assertTrue(all(x["status"] == "UNKNOWN" and not x["verified"] and x["value"] is None for x in r["report_obligations"]))

    def test_catalog_is_no_op_with_no_calculated_deltas(self):
        r = build_historical_live_comparison_report()
        self.assertEqual(r["status"], "NO_OP")
        self.assertEqual(r["scope"], "UNBOUND_CATALOG_ONLY")
        self.assertEqual(r["slot_status_counts"]["NO_OP"], 6)
        self.assertTrue(all(x["status"] == "NO_OP" for x in r["report_obligations"]))
        self.assertFalse(r["state_delta_verified"])

    def test_missing_sources_unknown_not_zero_gap(self):
        r = self.report()
        self.assertEqual(r["status"], "UNKNOWN")
        self.assertEqual(r["slot_status_counts"]["UNKNOWN"], 6)
        self.assertFalse(r["gap_inventory_verified"])
        self.assertFalse(r["gap_velocity_verified"])

    def test_empty_objects_and_inventories_do_not_certify_no_change(self):
        r = self.report(migration_wall_snapshots=[], migration_head_seeds=[],
                        relationship_wall={}, events=[], current_heads={}, snapshots=[])
        self.assertEqual(r["status"], "UNKNOWN")
        self.assertEqual(r["slot_status_counts"]["NO_OP"], 6)
        self.assertFalse(r["matched_cutoffs_verified"])

    def test_legacy_and_live_sources_remain_separate(self):
        r = self.report(migration_wall_snapshots=[{"relation_id": "relation-1", "r": 3.1}],
                        relationship_wall={"r": 6.2})
        self.assertEqual(r["status"], "PARTIAL")
        self.assertEqual(r["slot_status_counts"]["PARTIAL"], 2)
        self.assertEqual(r["slots"][0]["source_lane"], "HISTORICAL_IMPORT")
        self.assertEqual(r["slots"][2]["source_lane"], "LIVE_CANDIDATE_UNVERIFIED")
        self.assertFalse(r["historical_source_promoted_to_live"])
        self.assertFalse(r["state_delta_verified"])

    def test_historical_source_dates_do_not_earn_calendar_alignment(self):
        r = self.report(migration_head_seeds=[{"relation_id": "relation-1", "source_local_date": "2026-09-18"}],
                        current_heads={"current_live_wall_head": "source-2026-10-01"})
        self.assertFalse(r["historical_live_calendar_lock_verified"])
        self.assertFalse(r["matched_cutoffs_verified"])
        self.assertFalse(r["phase_shift_mode_applied"])

    def test_unclassified_snapshots_are_not_current_live_measurements(self):
        r = self.report(snapshots=[{"relation_id": "relation-1", "kind": "FORMAL_EOD"}])
        self.assertEqual(r["slots"][5]["source_lane"], "UNCLASSIFIED_SOURCE")
        self.assertFalse(r["live_state_verified"])

    def test_packet_counts_are_not_gap_velocity(self):
        r = self.report(events=[{"relation_id": "relation-1"} for _ in range(4)])
        self.assertEqual(r["slots"][3]["record_count"], 4)
        self.assertEqual(r["slots"][3]["record_count_kind"], "BOUNDED_INVENTORY_ROWS")
        self.assertFalse(r["gap_velocity_verified"])
        self.assertFalse(r["inventory_complete"])

    def test_explicit_missing_event_relation_allowed_with_bounded_parent(self):
        r = self.report(events=[{"event_id": "opaque"}])
        self.assertEqual(r["status"], "PARTIAL")
        self.assertFalse(r["sample_coverage_verified"])

    def test_confidential_sources_are_redacted(self):
        private = "sensitive-historic-vs-live-content"
        r = self.report(migration_wall_snapshots=[{"relation_id": "relation-1", "private": private}],
                        relationship_wall={"confidential": private})
        self.assertNotIn(private, str(r))
        self.assertTrue(all(x["value"] is None and not x["promoted_to_evidence"] for x in r["slots"]))
        self.assertTrue(all(x["value"] is None for x in r["report_obligations"]))

    def test_invalid_source_shapes_rejected(self):
        for field, bad in (("migration_wall_snapshots", {}), ("migration_head_seeds", "string"),
                           ("relationship_wall", []), ("events", "event"), ("current_heads", False),
                           ("snapshots", {"x": 1})):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.report(**{field: bad})

    def test_unscoped_or_cross_relation_rows_rejected(self):
        for field in ("migration_wall_snapshots", "migration_head_seeds", "snapshots"):
            for row in ({}, {"relation_id": "relation-2"}, {"relation_id": None}):
                with self.subTest(field=field, row=row), self.assertRaises(ValueError):
                    self.report(**{field: [row]})
        with self.assertRaises(ValueError):
            self.report(events=[{"relation_id": "relation-2"}])

    def test_explicit_cross_relation_objects_rejected(self):
        for field in ("relationship_wall", "current_heads"):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "cross-relation"):
                self.report(**{field: {"relation_id": "relation-2"}})

    def test_bad_envelope_or_scope_rejected(self):
        with self.assertRaises(ValueError):
            self.report(ok=False)
        with self.assertRaises(ValueError):
            self.report(relations=[{"relation_id": "relation-1"}, {"relation_id": "relation-2"}])
        with self.assertRaises(ValueError):
            build_historical_live_comparison_report(relation_id="relation-2", relational_state=self.state())
        with self.assertRaises(ValueError):
            build_historical_live_comparison_report(relation_id="relation-1", relational_state="bad")
        with self.assertRaises(ValueError):
            build_historical_live_comparison_report(relation_id="x" * 301)

    def test_no_hindsight_no_phase_shift_no_implicit_replay(self):
        r = self.report(migration_wall_snapshots=[{"relation_id": "relation-1"}])
        self.assertFalse(r["hindsight_firewall_verified"])
        self.assertFalse(r["phase_shift_mode_applied"])
        self.assertFalse(r["authority"]["runs_replay_decode_or_recalibration"])
        self.assertFalse(r["authority"]["reclassifies_missing_coverage_as_negative"])

    def test_readonly_source_not_mutated(self):
        wall = {"value": 1.2}
        before = repr(wall)
        r = self.report(relationship_wall=wall)
        self.assertEqual(repr(wall), before)
        self.assertTrue(r["authority"]["read_only"])
        self.assertFalse(r["authority"]["mutates_historical_or_live_wall"])
        self.assertFalse(r["authority"]["creates_persisted_comparison_or_receipt"])

    def test_canonical_28_section_contract_unchanged(self):
        secret = "hidden-migration-content"
        d = build_canonical_dashboard(relation_id="relation-1", relational_state=self.state(
            migration_wall_snapshots=[{"relation_id": "relation-1", "secret": secret}]))
        self.assertEqual(d["section_count"], 28)
        self.assertEqual(d["sections"][27]["section_id"], "FINAL_RUN_RECEIPT")
        self.assertEqual(d["historical_live_comparison_report"]["status"], "PARTIAL")
        self.assertNotIn(secret, str(d["historical_live_comparison_report"]))
        self.assertFalse(d["contract_audit"]["full_run_passed"])

    def test_ui_contains_fail_closed_gates_and_source_lanes(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "apps/master-system/web/routes/master/relational/index.html").read_text(encoding="utf-8")
        js = (root / "apps/master-system/web/assets/relational.js").read_text(encoding="utf-8")
        for key in ("historical-live-comparison-report", "historical-live-comparison-heading",
                    "historical-live-comparison-status", "historical-live-comparison-fields",
                    "historical-live-comparison-audit"):
            self.assertIn('id="' + key + '"', html)
        for term in ("function renderHistoricalLiveComparison()",
                     "contract?.historical_live_comparison_report",
                     "report.historical_live_calendar_lock_verified!==false",
                     "report.gap_velocity_verified!==false",
                     "report.historical_source_promoted_to_live!==false",
                     "slot.value===null",
                     "renderHistoricalLiveComparison();"):
            self.assertIn(term, js)


if __name__ == "__main__":
    unittest.main()
