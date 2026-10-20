"""CAP-235 / REP-024 Calibration Audit source-report safeguards."""
import unittest
from pathlib import Path

from services.relational.msc_calibration_audit_report import (
    SCHEMA, SOURCE_FIELDS, REPORT_OBLIGATIONS, build_calibration_audit_report,
)
from services.relational.msc_canonical_dashboard import build_canonical_dashboard


class CalibrationAuditReportTests(unittest.TestCase):
    def state(self, **kw):
        state = {"ok": True, "relations": [{"relation_id": "relation-1"}]}
        state.update(kw)
        return state

    def report(self, **kw):
        return build_calibration_audit_report(
            relation_id="relation-1", relational_state=self.state(**kw))

    def test_capability_identity_and_four_lanes(self):
        item = self.report()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["report_id"], "REP-024")
        self.assertEqual(item["source_capability"], "CAP-235")
        self.assertEqual(item["audit_unit"], "LT-AUDIT-MIG-235")
        self.assertEqual(item["slot_count"], 4)
        self.assertEqual([(x["field_id"], x["source_lane"]) for x in item["slots"]], list(SOURCE_FIELDS))

    def test_seven_report_obligations_are_not_auto_verified(self):
        item = self.report(calibration_historical_replay_validations=[
            {"relation_id": "relation-1", "historical_replay_passed": True}])
        self.assertEqual(item["report_obligation_count"], 7)
        self.assertEqual([x["field_id"] for x in item["report_obligations"]], list(REPORT_OBLIGATIONS))
        self.assertTrue(all(x["status"] == "UNKNOWN" and x["verified"] is False
                            and x["value"] is None for x in item["report_obligations"]))

    def test_unbound_is_no_op_without_calibration(self):
        item = build_calibration_audit_report()
        self.assertEqual(item["scope"], "UNBOUND_CATALOG_ONLY")
        self.assertEqual(item["status"], "NO_OP")
        self.assertEqual(item["slot_status_counts"]["NO_OP"], 4)

    def test_missing_sources_unknown_not_no_calibration_exists(self):
        item = self.report()
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertEqual(item["slot_status_counts"]["UNKNOWN"], 4)
        self.assertFalse(item["bounded_inventories_complete"])

    def test_empty_native_inventories_do_not_prove_no_history(self):
        fields = {x[0]: [] for x in SOURCE_FIELDS}
        item = self.report(**fields)
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertEqual(item["slot_status_counts"]["NO_OP"], 4)
        self.assertFalse(item["append_only_lineage_verified"])

    def test_staged_candidate_not_promoted(self):
        item = self.report(calibration_candidate_staging_evaluations=[
            {"relation_id": "relation-1", "candidate_staged": True}])
        self.assertEqual(item["status"], "PARTIAL")
        self.assertFalse(item["owner_promotion_verified"])
        self.assertFalse(item["staging_treated_as_promotion"])

    def test_replay_pass_claim_not_validation(self):
        item = self.report(calibration_historical_replay_validations=[
            {"relation_id": "relation-1", "historical_replay_passed": True}])
        self.assertFalse(item["replay_validation_verified"])
        self.assertFalse(item["replay_attempt_treated_as_validation"])
        self.assertFalse(item["full_run_passed"])

    def test_promotion_source_not_owner_approval_or_lineage(self):
        item = self.report(calibration_append_only_promotions=[
            {"relation_id": "relation-1", "live_head_advanced": True}])
        self.assertTrue(item["native_promotion_inventory_found"])
        self.assertFalse(item["owner_promotion_verified"])
        self.assertFalse(item["append_only_lineage_verified"])

    def test_residual_inventory_not_numerical_accuracy(self):
        item = self.report(calibration_residual_evaluations=[
            {"relation_id": "relation-1", "residual": 0.23}])
        self.assertFalse(item["residual_accuracy_verified"])
        self.assertFalse(item["anchor_eligibility_verified"])

    def test_source_count_is_bounded_not_complete(self):
        item = self.report(calibration_residual_evaluations=[
            {"relation_id": "relation-1"} for _ in range(3)])
        self.assertEqual(item["slots"][0]["record_count"], 3)
        self.assertEqual(item["slots"][0]["record_count_kind"], "BOUNDED_INVENTORY_ROWS")
        self.assertFalse(item["bounded_inventories_complete"])

    def test_sensitive_payload_and_numeric_values_redacted(self):
        secret = "private-calibration-anchor"
        item = self.report(calibration_candidate_staging_evaluations=[
            {"relation_id": "relation-1", "proposal": secret, "value": 0.87654}])
        self.assertNotIn(secret, str(item))
        self.assertNotIn("0.87654", str(item))
        self.assertTrue(all(x["value"] is None for x in item["slots"]))
        self.assertTrue(all(not x["promoted_to_evidence"] for x in item["slots"]))

    def test_invalid_source_shape_rejected(self):
        for field, _ in SOURCE_FIELDS:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "relation-matched"):
                self.report(**{field: "broken"})

    def test_cross_relation_and_missing_scope_rejected(self):
        for field, _ in SOURCE_FIELDS:
            for wrong in ("relation-2", None):
                with self.subTest(field=field, wrong=wrong), self.assertRaises(ValueError):
                    self.report(**{field: [{"relation_id": wrong}]})
        with self.assertRaises(ValueError):
            self.report(ok=False)
        with self.assertRaises(ValueError):
            self.report(relations=[{"relation_id": "relation-1"}, {"relation_id": "relation-2"}])
        with self.assertRaises(ValueError):
            build_calibration_audit_report(relation_id="relation-2", relational_state=self.state())
        with self.assertRaises(ValueError):
            build_calibration_audit_report(relation_id="x"*301)
        with self.assertRaises(ValueError):
            build_calibration_audit_report(relation_id="relation-1", relational_state="bad")

    def test_native_source_records_are_not_mutated(self):
        rows = [{"relation_id": "relation-1", "result": {"anchor": "source"}}]
        before = repr(rows)
        item = self.report(calibration_residual_evaluations=rows)
        self.assertEqual(repr(rows), before)
        self.assertTrue(item["authority"]["read_only"])
        self.assertFalse(item["authority"]["executes_calibration_replay_or_promotion"])
        self.assertFalse(item["authority"]["mutates_evidence_or_provenance"])

    def test_dashboard_separate_report_preserves_28_sections(self):
        private = "hidden-calibration-contents"
        item = build_canonical_dashboard(
            relation_id="relation-1", relational_state=self.state(
                calibration_candidate_staging_evaluations=[
                    {"relation_id": "relation-1", "private": private}]))
        self.assertEqual(item["section_count"], 28)
        self.assertEqual(item["sections"][27]["section_id"], "FINAL_RUN_RECEIPT")
        self.assertEqual(item["calibration_audit_report"]["status"], "PARTIAL")
        self.assertNotIn(private, str(item["calibration_audit_report"]))
        self.assertFalse(item["contract_audit"]["full_run_passed"])

    def test_existing_native_get_services_are_read_only(self):
        root = Path(__file__).resolve().parents[1]
        server = (root / "server_runtime.py").read_text("utf-8")
        for marker in ("RELATIONAL_CALIBRATION_RESIDUAL_TRACKING.list_evaluations(",
                       "RELATIONAL_CALIBRATION_CANDIDATE_STAGING.list_evaluations(",
                       "RELATIONAL_CALIBRATION_HISTORICAL_REPLAY.list_validations(",
                       "RELATIONAL_CALIBRATION_APPEND_ONLY_PROMOTION.list_promotions("):
            self.assertIn(marker, server)
        self.assertIn('"calibration_residual_evaluations": RELATIONAL_CALIBRATION_RESIDUAL_TRACKING.list_evaluations(', server)

    def test_ui_requires_redacted_native_lanes_and_nonpromotion(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "apps/master-system/web/routes/master/relational/index.html").read_text("utf-8")
        js = (root / "apps/master-system/web/assets/relational.js").read_text("utf-8")
        for id in ("calibration-audit-report", "calibration-audit-heading",
                   "calibration-audit-status", "calibration-audit-fields",
                   "calibration-audit-audit"):
            self.assertIn('id="' + id + '"', html)
        for marker in ("function renderCalibrationAudit()", "contract?.calibration_audit_report",
                       "report.owner_promotion_verified!==false",
                       "report.replay_validation_verified!==false",
                       "report.staging_treated_as_promotion!==false",
                       "slot.value===null", "renderCalibrationAudit();"):
            self.assertIn(marker, js)


if __name__ == "__main__":
    unittest.main()
