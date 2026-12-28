"""CAP-234 / REP-021 Prediction Register bounded reporting regression."""
import unittest
from pathlib import Path

from services.relational.msc_prediction_register_report import (
    SCHEMA, SOURCE_FIELDS, REPORT_OBLIGATIONS, build_prediction_register_report,
)
from services.relational.msc_canonical_dashboard import build_canonical_dashboard


class PredictionRegisterReportTests(unittest.TestCase):
    def state(self, **kw):
        data = {"ok": True, "relations": [{"relation_id": "relation-1"}]}
        data.update(kw)
        return data

    def report(self, **kw):
        return build_prediction_register_report(
            relation_id="relation-1", relational_state=self.state(**kw))

    def test_identity_slots_lanes_and_source_contract(self):
        x = self.report()
        self.assertEqual(x["schema"], SCHEMA)
        self.assertEqual(x["source_capability"], "CAP-234")
        self.assertEqual(x["audit_unit"], "LT-AUDIT-MIG-234")
        self.assertEqual(x["report_id"], "REP-021")
        self.assertEqual([(s["field_id"], s["source_lane"]) for s in x["slots"]], list(SOURCE_FIELDS))
        self.assertEqual(x["slot_count"], 2)

    def test_all_seven_report_obligations_remain_unknown(self):
        x = self.report(prediction_register_entries=[{"relation_id": "relation-1"}])
        self.assertEqual([s["field_id"] for s in x["report_obligations"]], list(REPORT_OBLIGATIONS))
        self.assertEqual(x["report_obligation_count"], 7)
        self.assertTrue(all(s["status"] == "UNKNOWN" and s["value"] is None and
                            s["verified"] is False for s in x["report_obligations"]))

    def test_unbound_catalog_is_no_op(self):
        x = build_prediction_register_report()
        self.assertEqual(x["scope"], "UNBOUND_CATALOG_ONLY")
        self.assertEqual(x["status"], "NO_OP")
        self.assertEqual(x["slot_status_counts"]["NO_OP"], 2)
        self.assertTrue(all(s["status"] == "NO_OP" for s in x["report_obligations"]))

    def test_missing_feeds_unknown_not_miss(self):
        x = self.report()
        self.assertEqual(x["slot_status_counts"]["UNKNOWN"], 2)
        self.assertEqual(x["status"], "UNKNOWN")
        self.assertFalse(x["naturalistic_outcomes_verified"])
        self.assertFalse(x["resolution_status_verified"])

    def test_empty_bounded_feeds_do_not_prove_no_predictions_exist(self):
        x = self.report(prediction_register_entries=[], forecasts=[])
        self.assertEqual(x["status"], "UNKNOWN")
        self.assertEqual(x["slot_status_counts"]["NO_OP"], 2)
        self.assertFalse(x["snapshot_inventory_complete"])

    def test_preregistered_native_record_presence_is_partial_only(self):
        x = self.report(prediction_register_entries=[{
            "relation_id": "relation-1", "state": "HIT", "prediction_id": "private"
        }])
        self.assertEqual(x["status"], "PARTIAL")
        self.assertEqual(x["slots"][0]["status"], "PARTIAL")
        self.assertFalse(x["resolution_status_verified"])
        self.assertFalse(x["preregistered_claims_verified"])
        self.assertFalse(x["falsifiers_verified"])
        self.assertFalse(x["score_error_verified"])

    def test_contextual_forecasts_are_never_prediction_outcomes(self):
        x = self.report(forecasts=[{
            "relation_id": "relation-1", "confidence": .99, "predicted": "hit"
        }])
        self.assertEqual(x["slots"][1]["status"], "PARTIAL")
        self.assertFalse(x["confidence_or_forecast_promoted_to_outcome"])
        self.assertFalse(x["naturalistic_outcomes_verified"])
        self.assertFalse(x["authority"]["promotes_forecasts_to_outcome_evidence"])

    def test_inventory_counts_not_validated_scores(self):
        x = self.report(prediction_register_entries=[
            {"relation_id": "relation-1"} for _ in range(3)])
        self.assertEqual(x["slots"][0]["record_count"], 3)
        self.assertEqual(x["slots"][0]["record_count_kind"], "BOUNDED_INVENTORY_ROWS")
        self.assertFalse(x["score_error_verified"])
        self.assertFalse(x["append_only_lineage_verified"])

    def test_raw_claims_cutoffs_and_ids_are_hidden(self):
        secret = "private-preregistered-claim-hash"
        x = self.report(prediction_register_entries=[
            {"relation_id": "relation-1", "claim": secret, "cutoff": "2026-10-01"}
        ])
        self.assertNotIn(secret, str(x))
        self.assertNotIn("2026-10-01", str(x))
        self.assertTrue(all(s["value"] is None and not s["promoted_to_evidence"] for s in x["slots"]))

    def test_wrong_types_are_rejected(self):
        for field, bad in (("prediction_register_entries", {}),
                           ("forecasts", "forecast"), ("forecasts", [1]),
                           ("prediction_register_entries", [None])):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "relation-matched"):
                self.report(**{field: bad})

    def test_cross_relation_or_unscoped_items_rejected(self):
        for field in ("prediction_register_entries", "forecasts"):
            for item in ({}, {"relation_id": "relation-2"}, {"relation_id": None}):
                with self.subTest(field=field, item=item), self.assertRaises(ValueError):
                    self.report(**{field: [item]})

    def test_wrong_parent_relation_is_rejected(self):
        with self.assertRaises(ValueError):
            self.report(ok=False)
        with self.assertRaises(ValueError):
            self.report(relations=[{"relation_id": "relation-1"}, {"relation_id": "relation-2"}])
        with self.assertRaises(ValueError):
            build_prediction_register_report(relation_id="relation-2", relational_state=self.state())
        with self.assertRaises(ValueError):
            build_prediction_register_report(relation_id="relation-1", relational_state="broken")
        with self.assertRaises(ValueError):
            build_prediction_register_report(relation_id="x"*301)

    def test_model_does_not_write_scoring_or_promote_evidence(self):
        records = [{"relation_id": "relation-1", "outcome": "HIT"}]
        old = repr(records)
        x = self.report(prediction_register_entries=records)
        self.assertEqual(repr(records), old)
        self.assertTrue(x["authority"]["read_only"])
        self.assertFalse(x["authority"]["mutates_preregistration_or_scores"])
        self.assertFalse(x["authority"]["runs_scoring_or_outcome_adjudication"])
        self.assertFalse(x["authority"]["fabricates_prediction_outcome_or_receipt"])

    def test_canonical_dashboard_report_retains_twenty_eight_sections(self):
        private = "private-prediction-token"
        x = build_canonical_dashboard(
            relation_id="relation-1",
            relational_state=self.state(prediction_register_entries=[
                {"relation_id": "relation-1", "private": private}]))
        self.assertEqual(x["section_count"], 28)
        self.assertEqual(x["sections"][27]["section_id"], "FINAL_RUN_RECEIPT")
        self.assertEqual(x["prediction_register_report"]["status"], "PARTIAL")
        self.assertNotIn(private, str(x["prediction_register_report"]))
        self.assertFalse(x["contract_audit"]["full_run_passed"])

    def test_existing_native_get_bound_to_canonical_read(self):
        server = (Path(__file__).resolve().parents[1] / "server_runtime.py").read_text("utf-8")
        self.assertIn('RELATIONAL_CAP191_PREDICTIONS.list_entries(', server)
        self.assertIn('"prediction_register_entries": RELATIONAL_CAP191_PREDICTIONS.list_entries(', server)
        self.assertIn('"/api/relational/dashboard/canonical"', server)

    def test_ui_fail_closed_and_source_bound(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "apps/master-system/web/routes/master/relational/index.html").read_text("utf-8")
        js = (root / "apps/master-system/web/assets/relational.js").read_text("utf-8")
        for id in ("prediction-register-report", "prediction-register-heading",
                   "prediction-register-status", "prediction-register-fields",
                   "prediction-register-audit"):
            self.assertIn('id="' + id + '"', html)
        for marker in ("function renderPredictionRegister()", "contract?.prediction_register_report",
                       "report.frozen_cutoffs_verified!==false", "report.score_error_verified!==false",
                       "report.confidence_or_forecast_promoted_to_outcome!==false",
                       "slot.value===null", "renderPredictionRegister();"):
            self.assertIn(marker, js)


if __name__ == "__main__":
    unittest.main()
