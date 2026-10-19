"""CAP-015 wall-mode command isolated mocks; no Actions or native runtime execution."""
import copy
import unittest

from services.system.msc_wall_mode_command import execute_wall_mode_command, WALL_AXES


class Store:
    def get_relation(self, relation_id):
        if relation_id != "rel-1":
            raise KeyError(relation_id)
        return {"relation_id":relation_id}


def current(**kwargs):
    return {
        "schema":"MSC-CURRENT-STATUS-SHORTHAND-1.0",
        "source_capability":"CAP-009",
        "status":"PARTIAL_SOURCE_BOUNDED_CURRENT_STATUS",
        "relation_id":"rel-1","source_project_parity_verified":False,
        "local_date":"2026-10-19","unknowns":["numeric_wall"],
        "canonical_heads":{
            "current_runtime":{"status":"CURRENT_DAY_NATIVE_RUNTIME_RECEIPTS_VERIFIED",
                               "native_receipts_verified":True},
            "current_live_wall":{"snapshot_id":"snap-1",
                                 "snapshot_as_of_time":"2026-10-19T10:00:00-05:00",
                                 "latest_eligible_event_id":"event-1",
                                 "native_runtime_horizon_matches_latest_eligible_event":True,
                                 "live_wall_values_verified":False,
                                 "live_wall_currentness_verified":False},
            "formal_eod":{"close_id":"eod-1","close_date":"2026-10-18",
                          "snapshot_id":"formal-1",
                          "native_freeze_reference_verified":True,
                          "live_state_substituted_for_formal":False,
                          "status":"FROZEN_NATIVE_FORMAL_BASELINE_REFERENCE"},
        },
        "authority":{
            "read_only":True,
            "writes_formal_or_live_wall":False,
            "creates_or_relabels_evidence":False,
            "mutates_calibration_or_gate_or_consent":False,
            "runs_growth_or_historian_engines":False,
            "infers_counterpart_private_state":False,
        },
    }


def historical(**kwargs):
    return {
        "schema":"MSC-AVAILABLE-HISTORICAL-WALL-COMMAND-1.0",
        "source_capability":"CAP-006","report_source_capability":"CAP-232",
        "report_id":"REP-019","relation_id":"rel-1",
        "historical_wall_computed":False,
        "native_historical_reconstruction_verified":False,
        "calendar_cutoff_locked":False,
        "source_project_parity_verified":False,
        "inventory_complete":False,"inventory_limit_per_source":200,
        "historical_import_candidate_rows_bounded":3,
        "source_slots":[
            {"source_field":s,"source_lane":"UNCLASSIFIED_OR_NATIVE_REFERENCE_ONLY",
             "bounded_record_count":1,"count_is_complete":False}
            for s in ("migration_wall_snapshots","migration_head_seeds","snapshots",
                      "eod_closes","measurement_cutovers")
        ],
        "authority":{
            "read_only":True,
            "writes_historical_or_live_state":False,
            "writes_evidence_or_provenance":False,
            "writes_formal_eod_or_calibration":False,
            "runs_replay_or_recalibration":False,
            "promotes_consent_gates_or_counterpart_state":False,
        },
    }


class WallModeTests(unittest.TestCase):
    def setUp(self):
        self.invocations=[]
        def read_current(**kw):
            self.invocations.append("current")
            return current(**kw)
        def read_history(**kw):
            self.invocations.append("historical")
            return historical(**kw)
        self.kw={"command":"wall","relation_id":"rel-1","lane":"current",
                 "relational_store":Store(),"runtime":object(),"meter":object(),
                 "read_current":read_current,"read_historical":read_history}
    def call(self, **changes):
        return execute_wall_mode_command(**{**self.kw,**changes})
    def test_current_dispatch_readonly(self):
        result=self.call()
        self.assertEqual(self.invocations,["current"])
        self.assertEqual(result["lane"],"current")
        self.assertFalse(result["wall"]["numeric_wall_computed"])
    def test_formal_dispatch_reuses_only_native_baseline(self):
        result=self.call(lane="formal")
        self.assertEqual(self.invocations,["current"])
        self.assertEqual(result["source_context"]["formal_close_id"],"eod-1")
        self.assertTrue(result["source_context"]["native_freeze_reference_present"])
        self.assertFalse(result["source_context"]["full_formal_wall_freeze_readback_verified"])
    def test_historical_only_native_inspection(self):
        result=self.call(lane="historical")
        self.assertEqual(self.invocations,["historical"])
        self.assertFalse(result["source_context"]["calendar_cutoff_locked"])
        self.assertFalse(result["source_context"]["inventory_complete"])
    def test_no_numeric_fabrication_in_any_lane(self):
        for lane in ("current","formal","historical"):
            with self.subTest(lane=lane):
                self.invocations.clear()
                result=self.call(lane=lane)
                self.assertEqual(tuple(result["wall"]["wall_values"]),WALL_AXES)
                self.assertTrue(all(x["value"] is None for x in result["wall"]["wall_values"].values()))
    def test_ambiguity_no_default_lane(self):
        with self.assertRaises(TypeError):
            execute_wall_mode_command(command="wall",relation_id="rel-1",
                                      relational_store=Store(),runtime=None,meter=None)
    def test_reject_wrong_command(self):
        for command in ("recalculate wall","wall and close","historical wall"):
            with self.subTest(command=command), self.assertRaises(ValueError):
                self.call(command=command)
    def test_relation_scope_required(self):
        for relation in ("", "other", "a b"):
            with self.subTest(relation=relation),self.assertRaises((ValueError,KeyError)):
                self.call(relation_id=relation)
    def test_wrong_lane_fails_before_reader(self):
        with self.assertRaises(ValueError):
            self.call(lane="live-and-promote")
        self.assertEqual(self.invocations,[])
    def test_wrong_lane_type_rejected(self):
        with self.assertRaises(ValueError):
            self.call(lane=None)
    def test_source_relation_mismatch_rejected(self):
        def wrong(**kw):
            return {**current(**kw),"relation_id":"other"}
        with self.assertRaises(RuntimeError):
            self.call(read_current=wrong)
    def test_source_status_mismatch_rejected(self):
        def wrong(**kw):
            return {**current(**kw),"status":"PASS"}
        with self.assertRaises(RuntimeError):
            self.call(read_current=wrong)
    def test_source_untrusted_readonly_guard_fails(self):
        def wrong(**kw):
            s=current(**kw);s["authority"]["read_only"]=False;return s
        with self.assertRaises(RuntimeError):
            self.call(read_current=wrong)
    def test_native_live_wall_false_claim_guard(self):
        def wrong(**kw):
            s=current(**kw)
            s["canonical_heads"]["current_live_wall"]["live_wall_values_verified"]=True
            return s
        with self.assertRaises(RuntimeError):
            self.call(read_current=wrong)
    def test_hist_source_parity_false_claim_guard(self):
        def wrong(**kw):
            s=historical(**kw);s["native_historical_reconstruction_verified"]=True;return s
        with self.assertRaises(RuntimeError):
            self.call(lane="historical",read_historical=wrong)
    def test_hist_unbounded_slot_rejected(self):
        def wrong(**kw):
            s=historical(**kw);s["source_slots"][0]["bounded_record_count"]=201;return s
        with self.assertRaises(RuntimeError):
            self.call(lane="historical",read_historical=wrong)
    def test_hist_missing_slot_rejected(self):
        def wrong(**kw):
            s=historical(**kw);s["source_slots"].pop();return s
        with self.assertRaises(RuntimeError):
            self.call(lane="historical",read_historical=wrong)
    def test_never_mutates_or_implies_consent(self):
        result=self.call()
        self.assertFalse(result["wall"]["hidden_counterpart_state_inferred"])
        self.assertFalse(result["authority"]["changes_eod_calibration_or_consent"])
        self.assertFalse(result["authority"]["starts_growth_engine_or_historical_replay"])
        self.assertFalse(result["github_actions_started"])


if __name__ == "__main__":
    unittest.main()
