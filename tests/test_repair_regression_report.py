"""CAP-236 read-only Repair/Regression report fixtures."""
import json
import unittest
from pathlib import Path
from services.relational.msc_repair_regression_report import (
    SCHEMA, SOURCE_FIELDS, REPORT_OBLIGATIONS, MAX_ROWS,
    build_repair_regression_report,
)
from services.relational.msc_canonical_dashboard import build_canonical_dashboard


class RepairRegressionReportTests(unittest.TestCase):
    def state(self, **kw):
        row = {"ok": True, "relations": [{"relation_id": "relation-1"}]}
        row.update(kw)
        return row

    def report(self, **kw):
        return build_repair_regression_report(
            relation_id="relation-1", relational_state=self.state(**kw))

    def test_identity_and_four_source_lanes(self):
        r = self.report()
        self.assertEqual(r["schema"], SCHEMA)
        self.assertEqual(r["source_capability"], "CAP-236")
        self.assertEqual(r["audit_unit"], "LT-AUDIT-MIG-236")
        self.assertEqual(r["slot_count"], 4)
        self.assertEqual([(x["field_id"], x["source_lane"]) for x in r["slots"]],
                         list(SOURCE_FIELDS))

    def test_missing_sources_unknown(self):
        r = self.report()
        self.assertEqual(r["status"], "UNKNOWN")
        self.assertEqual(r["slot_status_counts"]["UNKNOWN"], 4)
        self.assertFalse(r["native_repair_source_wired"])

    def test_unbound_is_noop(self):
        r = build_repair_regression_report()
        self.assertEqual(r["scope"], "UNBOUND_CATALOG_ONLY")
        self.assertEqual(r["status"], "NO_OP")
        self.assertEqual(r["slot_status_counts"]["NO_OP"], 4)

    def test_empty_source_does_not_mean_no_repairs(self):
        r = self.report(**{name: [] for name, _ in SOURCE_FIELDS})
        self.assertEqual(r["status"], "UNKNOWN")
        self.assertEqual(r["slot_status_counts"]["NO_OP"], 4)
        self.assertFalse(r["bounded_inventories_complete"])

    def test_eight_unverified_obligations(self):
        r = self.report()
        self.assertEqual(r["report_obligation_count"], 8)
        self.assertEqual([x["field_id"] for x in r["report_obligations"]],
                         list(REPORT_OBLIGATIONS))
        self.assertTrue(all(x["status"] == "UNKNOWN" and x["verified"] is False
                            and x["value"] is None for x in r["report_obligations"]))

    def test_claimed_focused_pass_is_not_verified(self):
        r = self.report(focused_regression_runs=[
            {"relation_id": "relation-1", "result": "PASS"}])
        self.assertEqual(r["status"], "PARTIAL")
        self.assertFalse(r["focused_regression_executed"])
        self.assertFalse(r["regression_result_verified"])
        self.assertFalse(r["claimed_pass_treated_as_verified"])

    def test_cross_regression_claim_does_not_authorize_repair(self):
        r = self.report(cross_regression_runs=[
            {"relation_id": "relation-1", "result": "PASS"}])
        self.assertFalse(r["cross_regression_executed"])
        self.assertFalse(r["repair_verified"])
        self.assertFalse(r["fix_authorized"])

    def test_pending_validation_not_accepted(self):
        r = self.report(pending_live_validations=[
            {"relation_id": "relation-1", "status": "CLOSED"}])
        self.assertFalse(r["live_validation_executed"])
        self.assertFalse(r["migration_freeze_cleared"])

    def test_bounded_counts_are_not_complete_coverage(self):
        r = self.report(repair_cases=[{"relation_id": "relation-1"}] * 3)
        self.assertEqual(r["slots"][0]["record_count"], 3)
        self.assertEqual(r["slots"][0]["record_count_kind"], "BOUNDED_INVENTORY_ROWS")
        self.assertFalse(r["bounded_inventories_complete"])

    def test_secret_payload_and_identifiers_redacted(self):
        r = self.report(repair_cases=[{
            "relation_id": "relation-1", "fault": "PRIVATE-REPRO-12345",
            "owner_identity": "NOT_FOR_DASHBOARD"}])
        self.assertNotIn("PRIVATE-REPRO-12345", str(r))
        self.assertNotIn("NOT_FOR_DASHBOARD", str(r))
        self.assertTrue(all(s["value"] is None and not s["promoted_to_evidence"]
                            for s in r["slots"]))

    def test_source_rows_untouched(self):
        rows = [{"relation_id": "relation-1", "private": {"v": 1}}]
        before = repr(rows)
        self.report(repair_cases=rows)
        self.assertEqual(repr(rows), before)

    def test_bad_shapes_and_bounded_limit_fail_closed(self):
        for name, _ in SOURCE_FIELDS:
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.report(**{name: "bad"})
            with self.subTest(name=name+"-limit"), self.assertRaises(ValueError):
                self.report(**{name: [{"relation_id": "relation-1"}] * (MAX_ROWS + 1)})

    def test_cross_relation_and_invalid_scope_fail_closed(self):
        for name, _ in SOURCE_FIELDS:
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.report(**{name: [{"relation_id": "relation-2"}]})
        with self.assertRaises(ValueError):
            self.report(ok=False)
        with self.assertRaises(ValueError):
            self.report(relations=[{"relation_id": "relation-1"},
                                   {"relation_id": "relation-2"}])
        with self.assertRaises(ValueError):
            build_repair_regression_report(relation_id="x"*301)

    def test_dashboard_top_level_not_a_new_section(self):
        r = build_canonical_dashboard(relation_id="relation-1",
                                      relational_state=self.state())
        self.assertEqual(r["section_count"], 28)
        self.assertEqual(len(r["sections"]), 28)
        self.assertEqual(r["repair_regression_report"]["schema"], SCHEMA)
        self.assertEqual(r["repair_regression_report"]["status"], "UNKNOWN")

    def test_ui_render_guard_and_accessibility(self):
        js = Path("apps/master-system/web/assets/relational.js").read_text()
        html = Path("apps/master-system/web/routes/master/relational/index.html").read_text()
        self.assertIn("renderRepairRegression()", js)
        self.assertIn("repair_regression_report", js)
        self.assertIn('id="repair-regression-fields"', html)
        self.assertIn('id="repair-regression-status" role="status"', html)

    def test_route_contract_keeps_unwired_producer_honest(self):
        doc = json.loads(Path("apps/master-system/route-contracts/relational-route.json").read_text())
        spec = doc["runtime"]["repair_regression_report_cap236"]
        self.assertEqual(spec["source_capability"], "CAP-236")
        self.assertFalse(spec["native_producer_wired"])
        self.assertFalse(spec["source_project_parity_verified"])
        self.assertFalse(spec["mutation_or_engine_run"])
        self.assertEqual(spec["canonical_section_count_unchanged"], 28)


if __name__ == "__main__":
    unittest.main()
