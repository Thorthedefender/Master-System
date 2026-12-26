import json
import os
import sqlite3
import tempfile
import time
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from services.fabric import msc_live_plan_impact as impact
from services.fabric import msc_plan_approval as approval
from services.fabric.msc_plan_revision import snapshot as plan_snapshot
from services.fabric.msc_world_model import WorldModelStore
from services.fabric.msc_decision_scope import SCHEMA as TARGET_SCHEMA

class NativeImpactTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.world=WorldModelStore(Path(self.tmp.name)/"world.sqlite3")
        self.engine=SimpleNamespace(world=self.world)
        self.world.observe(kind="sensor",name="Sensor alpha",state={"nested":{"old":1},"keep":True},entity_id="sensor-a")
        self.revision=self.world.state(limit=1)["snapshot"]["revision"]
        self.inputs={"entity_id":"sensor-a","kind":"sensor","name":"Sensor alpha",
            "state":{"nested":{"new":2}},"expected_revision":self.revision}

    def dump(self):
        with sqlite3.connect(self.world.db_path) as con:
            return list(con.iterdump())

    def observe_preview(self,inputs=None,targets=None):
        with impact.snapshot(self.engine,time.monotonic()+3) as (con,revision,world):
            return impact.observe_footprint(con,revision,world,self.inputs if inputs is None else inputs,
                "Assess sensor evidence",["sensor-a"] if targets is None else targets)

    def test_actual_native_preview_matches_isolated_observe(self):
        before=self.dump()
        with patch.object(self.world,"observe",side_effect=AssertionError("preview must not invoke observe")),patch.object(self.world,"_pulse",side_effect=AssertionError("preview must not pulse")):
            result=self.observe_preview()
        self.assertEqual(before,self.dump())
        self.assertEqual(result["expected_entity_operation"],"update")
        self.assertEqual(result["expected_affected_record_count"],1)
        self.assertEqual(result["expected_state_sha256"],impact.digest({"nested":{"old":1,"new":2},"keep":True}))
        self.assertIn("world_subscription_feed",[r["table"] for r in result["expected_world_writes"]])
        with sqlite3.connect(self.world.db_path) as con:
            prior=con.execute("SELECT COUNT(*) FROM world_subscription_feed").fetchone()[0]
        # Explicitly invoke the native operation only in this isolated test.
        actual=self.world.observe(**self.inputs)
        self.assertEqual(impact.digest(actual["entity"]["state"]),result["expected_state_sha256"])
        self.assertEqual(actual["revision"]["after"]-actual["revision"]["before"],result["expected_revision_increment"])
        with sqlite3.connect(self.world.db_path) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM world_subscription_feed").fetchone()[0],prior+1)

    def test_new_target_preview_does_not_insert(self):
        before=self.dump()
        inputs={**self.inputs,"entity_id":"sensor-b","name":"Sensor beta"}
        result=self.observe_preview(inputs,["sensor-b"])
        self.assertEqual(result["expected_entity_operation"],"insert")
        self.assertEqual(result["existing_target_count"],0)
        self.assertEqual(before,self.dump())

    def test_wrong_revision_target_and_identity_denied(self):
        before=self.dump()
        for inputs,targets in (({**self.inputs,"expected_revision":self.revision-1},["sensor-a"]),
            (self.inputs,["sensor-b"]),({**self.inputs,"entity_id":"sensor-b"},["sensor-b"]),
            ({**self.inputs,"name":"Sensor other"},["sensor-a"])):
            with self.assertRaises(ValueError):self.observe_preview(inputs,targets)
        self.assertEqual(before,self.dump())

    def test_private_state_and_unexpected_trigger_denied(self):
        with self.assertRaises(PermissionError):
            self.observe_preview({**self.inputs,"state":{"project":"private"}})
        with sqlite3.connect(self.world.db_path) as con:
            con.execute("CREATE TRIGGER unexpected AFTER UPDATE ON world_entities BEGIN SELECT 1; END")
        before=self.dump()
        with self.assertRaises(ValueError):self.observe_preview()
        self.assertEqual(before,self.dump())

    def test_read_footprint_counts_actual_native_rows_and_is_read_only(self):
        before=self.dump()
        with impact.snapshot(self.engine,time.monotonic()+3) as (con,revision,world):
            result=impact.read_footprint(con,{"limit":1})
            with self.assertRaises(sqlite3.OperationalError):
                con.execute("DELETE FROM world_entities")
        actual=self.world.state(limit=1)
        self.assertEqual(result["returned_record_count"],sum(len(actual[k]) for k in ("entities","relations","predictions","events")))
        self.assertEqual(result["expected_affected_record_count"],0)
        self.assertEqual(before,self.dump())

    def test_native_identity_tie_break_matches_world_state(self):
        self.world.observe(kind="sensor",name="Sensor beta",state={},entity_id="sensor-b")
        with sqlite3.connect(self.world.db_path) as con:
            con.execute("UPDATE world_entities SET updated_at='2026-01-01T00:00:00+00:00',salience=0.5")
        with impact.snapshot(self.engine,time.monotonic()+3) as (con,revision,world):
            result=impact.read_footprint(con,{"limit":1})
        self.assertTrue(result["selected_identity_inventory_exact"])
        actual=self.world.state(limit=1)
        self.assertEqual(result["tables"][0]["selected_identity_sha256"],
                         impact.digest([[actual["entities"][0]["entity_id"]]]))

    def review_fixture(self):
        con=sqlite3.connect(":memory:")
        self.addCleanup(con.close)
        con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
        con.execute("CREATE TABLE cognitive_plan_supersessions(previous_cycle_id TEXT)")
        con.execute(approval.DDL)
        con.execute(approval.REVOCATIONS_DDL)
        con.execute("INSERT INTO cognitive_cycles VALUES('cycle')")
        con.commit()
        con.execute("BEGIN IMMEDIATE")
        now=datetime.now(timezone.utc)
        exp=(now+timedelta(minutes=5)).isoformat()
        step={"id":"a","capability_id":"world.observe","capability_revision":1,"depends_on":[]}
        graph={"declared":True,"steps":[step],"order":["a"],"required_closure":["a"],"review_hold":True,"graph_sha256":"graph"}
        static={"preview_sha256":"preview","steps":[{"step_id":"a","reported_estimate":None,"reported_resource_envelope":None,"blockers":["write_requires_native_approval"]}],
            "variants":[{"kind":"mandatory_closure","step_ids":["a"],"reported_estimate":None,"reported_resource_envelope":None,"blockers":["write_requires_native_approval"]}]}
        cycle={"cycle_id":"cycle","goal":"Assess sensor evidence","observations":{"plan_targets":{"schema":TARGET_SCHEMA,"maximum_records":1,
            "steps":[{"step_id":"a","entity_ids":["sensor-a"]}]}},"constraints":[],
            "runtime_context":{"run_id":"run","project":"legacy-shared","principal":"unattributed-local","policy_revision":"v1"},
            "context_manifest":{"scope_admission_checked":True},"candidate_plan":["Review"],"world_context":{"snapshot":{"revision":self.revision}},
            "evidence":{"plan_graph":graph,"plan_feasibility":{},"plan_alternatives":{},"plan_impact":static}}
        rev=plan_snapshot(cycle)
        cycle["evidence"]["plan_revision"]=rev
        grant={"cycle_id":"cycle","project":"legacy-shared","scope_sha256":rev["scope_sha256"],"revision_sha256":rev["revision_sha256"],
            "action":approval.ACTION,"grant_id":"review","reviewer":"owner","token_sha256":"a"*64,"expires_at":exp}
        review=approval.review_receipt(cycle,grant)
        approval.store_or_check(con,review,record=True,now=now)
        step_grant={"review_grant_id":"review","review_grant_fingerprint":review["grant_fingerprint"],"cycle_id":"cycle",
            "revision_sha256":rev["revision_sha256"],"scope_sha256":rev["scope_sha256"],"step_id":"a","capability_id":"world.observe",
            "capability_revision":1,"inputs":self.inputs,"expires_at":exp}
        return con,cycle,review,now,step_grant,static

    def test_granted_held_plan_can_preview_but_not_execute(self):
        con,cycle,review,now,grant,static=self.review_fixture()
        before=self.dump()
        with patch.dict(os.environ,{impact.ENV:json.dumps([grant])}),patch.object(impact,"verify_cycle_impact",return_value=static):
            result=impact.inspect(con,self.engine,cycle,review,now)
        self.assertTrue(result["steps"][0]["native_footprint_available"],result)
        self.assertIn("write_requires_native_approval",result["steps"][0]["candidate_blockers"])
        self.assertTrue(result["review_hold"])
        self.assertFalse(result["execution_allowed"])
        self.assertEqual(before,self.dump())

    def test_no_grant_wrong_grant_and_revoked_review_never_open_snapshot(self):
        con,cycle,review,now,grant,static=self.review_fixture()
        with patch.object(impact,"verify_cycle_impact",return_value=static),patch.object(impact,"snapshot") as snap:
            for grants in ([],[{**grant,"scope_sha256":"0"*64}]):
                with patch.dict(os.environ,{impact.ENV:json.dumps(grants)}):
                    result=impact.inspect(con,self.engine,cycle,review,now)
                    self.assertFalse(result["steps"][0]["native_footprint_available"])
            approval.revoke(con,review,now)
            with patch.dict(os.environ,{impact.ENV:json.dumps([grant])}):
                with self.assertRaises(PermissionError):impact.inspect(con,self.engine,cycle,review,now)
            snap.assert_not_called()

    def test_duplicate_and_noncanonical_inputs_denied(self):
        _,_,_,_,grant,_=self.review_fixture()
        for grants in ([grant,grant],[{**grant,"inputs":{**self.inputs,"expected_revision":True}}],
                       [{**grant,"inputs":{**self.inputs,"name":" Sensor alpha"}}]):
            with self.assertRaises(PermissionError):impact.policy({impact.ENV:json.dumps(grants)})

    def test_final_return_rechecks_policy_and_expiry(self):
        con,cycle,review,now,grant,static=self.review_fixture()
        with patch.dict(os.environ,{impact.ENV:json.dumps([grant])}),patch.object(impact,"verify_cycle_impact",return_value=static):
            result=impact.inspect(con,self.engine,cycle,review,now)
            impact.recheck_return(result,datetime.now(timezone.utc))
            with self.assertRaises(PermissionError):
                impact.recheck_return(result,impact.expiry(grant["expires_at"]))
            os.environ[impact.ENV]="[]"
            with self.assertRaises(PermissionError):
                impact.recheck_return(result,datetime.now(timezone.utc))

    def test_isolated_native_rollback_restores_insert_and_update_without_live_write(self):
        from services.fabric.msc_native_rollback_rehearsal import rehearse
        before=self.dump()
        for inputs in (self.inputs,{**self.inputs,"entity_id":"sensor-b","name":"Sensor beta"}):
            with impact.snapshot(self.engine,time.monotonic()+3) as (con,revision,world):
                footprint=impact.observe_footprint(con,revision,world,inputs,"Assess sensor evidence",[inputs["entity_id"]])
                result=rehearse(con,revision,inputs,footprint)
                self.assertTrue(result["isolated_transaction_rollback_passed"],result)
                self.assertFalse(result["committed_effect_compensation_verified"])
        self.assertEqual(before,self.dump())

    def test_return_boundary_rejects_native_world_revision_drift(self):
        con,cycle,review,now,grant,static=self.review_fixture()
        with patch.dict(os.environ,{impact.ENV:json.dumps([grant])}),patch.object(impact,"verify_cycle_impact",return_value=static):
            result=impact.inspect(con,self.engine,cycle,review,now)
            self.assertTrue(result["steps"][0]["native_footprint_available"])
            impact.recheck_return(result,datetime.now(timezone.utc),engine=self.engine,cycle=cycle,review=review)
            self.world.observe(kind="sensor",name="Sensor beta",state={"ready":True},entity_id="sensor-b")
            with self.assertRaises(ValueError):
                impact.recheck_return(result,datetime.now(timezone.utc),engine=self.engine,cycle=cycle,review=review)

    def test_committed_compensation_restores_existing_and_inserted_target_in_isolation(self):
        from services.fabric.msc_native_rollback_rehearsal import committed_rehearse
        before=self.dump()
        for inputs in (self.inputs,{**self.inputs,"entity_id":"sensor-b","name":"Sensor beta"}):
            with impact.snapshot(self.engine,time.monotonic()+3) as (con,revision,world):
                footprint=impact.observe_footprint(con,revision,world,inputs,"Assess sensor evidence",[inputs["entity_id"]])
                result=committed_rehearse(con,revision,inputs,footprint)
            self.assertTrue(result["isolated_committed_compensation_passed"],result)
            self.assertTrue(result["isolated_original_event_preserved"])
            self.assertTrue(result["isolated_subscription_history_preserved"])
            self.assertTrue(result["stale_revision_rejected"])
            self.assertTrue(result["unrelated_effect_rejected"])
            self.assertTrue(result["replay_rejected"])
            self.assertFalse(result["live_committed_effect_compensation_verified"])
            self.assertEqual(before,self.dump())

    def test_committed_rehearsal_requires_memory_only_store(self):
        from services.fabric.msc_native_rollback_rehearsal import IsolatedWorld
        with sqlite3.connect(self.world.db_path) as con:
            with self.assertRaises(PermissionError):IsolatedWorld(con)

    def test_compensation_review_opt_in_runs_actual_isolated_rehearsal(self):
        con,cycle,review,now,grant,static=self.review_fixture()
        before=self.dump()
        with patch.dict(os.environ,{impact.ENV:json.dumps([grant])}),patch.object(impact,"verify_cycle_impact",return_value=static):
            result=impact.inspect(con,self.engine,cycle,review,now,compensation_step_id="a")
        self.assertTrue(result["steps"][0]["isolated_committed_compensation"]["isolated_committed_compensation_passed"],result)
        self.assertFalse(result["execution_allowed"])
        self.assertEqual(before,self.dump())

    def test_subscription_footprint_matches_native_status(self):
        before=self.dump()
        with impact.snapshot(self.engine,time.monotonic()+3) as (con,revision,world):
            result=impact.subscription_footprint(con,{})
        status=self.world.subscription_status()
        self.assertEqual((result["cursor"],result["head"],result["sequence_lag"]),
                         (status["cursor"],status["head"],status["sequence_lag"]))
        self.assertEqual(result["expected_affected_record_count"],0)
        self.assertEqual(before,self.dump())
