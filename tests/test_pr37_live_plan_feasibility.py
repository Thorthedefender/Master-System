import copy
import json
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from services.fabric import msc_live_plan_feasibility as live
from services.fabric import msc_plan_approval as approval
from services.fabric import msc_resource_reservations as reservations
from services.fabric.msc_plan_revision import snapshot
from services.fabric.msc_plan_resources import SCHEMA as RESOURCE_SCHEMA,DIMENSIONS
from services.fabric.msc_world_model import WorldModelStore

def vector(n):
    return {k:0 if k=="effect_count" else n for k in DIMENSIONS}

class LiveFeasibilityTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.world=WorldModelStore(Path(self.tmp.name)/"world.sqlite3")
        self.engine=SimpleNamespace(world=self.world)
        self.con=sqlite3.connect(":memory:")
        self.addCleanup(self.con.close)
        self.con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
        self.con.execute("CREATE TABLE cognitive_plan_supersessions(previous_cycle_id TEXT)")
        self.con.execute(approval.DDL)
        self.con.execute(approval.REVOCATIONS_DDL)
        self.con.executescript(reservations.DDL)
        self.con.execute("INSERT INTO cognitive_cycles VALUES('cycle')")
        self.con.commit()
        self.con.execute("BEGIN IMMEDIATE")
        self.now=datetime.now(timezone.utc)
        self.exp=(self.now+timedelta(minutes=5)).isoformat()
        self.step={"id":"a","capability_id":"world.state","capability_revision":1,
            "depends_on":[],"cost_ref":"cost","risk_ref":"risk"}
        self.graph={"declared":True,"steps":[self.step],"order":["a"],"required_closure":["a"],
            "review_hold":False,"graph_sha256":"graph"}
        self.cycle={"cycle_id":"cycle","goal":"Review","observations":{
            "cost":{"value":"1","unit":"USD"},"risk":"low","plan_resources":{
                "schema":RESOURCE_SCHEMA,"limits":vector(1000),"steps":[{"step_id":"a","demand":vector(10)}]}},
            "constraints":[],"runtime_context":{"run_id":"run","project":"legacy-shared",
            "principal":"unattributed-local","policy_revision":"v1"},"context_manifest":{"scope_admission_checked":True},
            "candidate_plan":["Review"],"logic":{},"contradiction_graph":{},"evidence":{
            "plan_graph":self.graph,"plan_feasibility":{"steps":[{"step_id":"a","declared_inputs_bounded":True}]},
            "plan_alternatives":{},"plan_impact":{},"plan_resources":{"resource_sha256":"resource","declared":False}}}
        self.revision=snapshot(self.cycle)
        self.cycle["evidence"]["plan_revision"]=self.revision
        self.grant={"cycle_id":"cycle","project":"legacy-shared","scope_sha256":self.revision["scope_sha256"],
            "revision_sha256":self.revision["revision_sha256"],"action":approval.ACTION,"grant_id":"review",
            "reviewer":"owner","token_sha256":"a"*64,"expires_at":self.exp}
        self.review=approval.review_receipt(self.cycle,self.grant)
        approval.store_or_check(self.con,self.review,record=True,now=self.now)
        self.step_grant={"review_grant_id":"review","review_grant_fingerprint":self.review["grant_fingerprint"],
            "cycle_id":"cycle","revision_sha256":self.revision["revision_sha256"],"scope_sha256":self.revision["scope_sha256"],
            "step_id":"a","capability_id":"world.state","capability_revision":1,"inputs":{"limit":1},"expires_at":self.exp}
        self.capacity=vector(1000)

    def environment(self,grants):
        return {live.ENV:json.dumps(grants),reservations.ENV:json.dumps(self.capacity)}

    def inspect(self,grants,blockers=()):
        with patch.dict(os.environ,self.environment(grants)),patch.object(live,"projection",return_value=self.cycle["observations"]),patch.object(
            live,"resource_check",return_value={"blockers":list(blockers),"sample":None,"reservation_sha256":None}):
            return live.inspect(self.con,self.engine,self.cycle,self.review,self.now)

    def test_actual_native_world_probe_is_read_only(self):
        with sqlite3.connect(self.world.db_path) as con:
            before=list(con.iterdump())
        result=live.probe_world(self.engine,{"limit":1})
        self.assertTrue(result["native_store_readable"])
        self.assertFalse(result["full_operation_executed"])
        with sqlite3.connect(self.world.db_path) as con:
            self.assertEqual(before,list(con.iterdump()))

    def test_exact_step_grant_allows_only_native_read_preflight(self):
        result=self.inspect([self.step_grant])
        self.assertTrue(result["mandatory_native_read_preflight_passed"],result)
        self.assertTrue(result["step_checks"][0]["probe"]["native_store_readable"])
        self.assertFalse(result["actual_feasibility_verified"])
        self.assertFalse(result["activation_allowed"])
        self.assertFalse(result["execution_allowed"])

    def test_missing_wrong_or_expired_grant_never_probes(self):
        for grants in ([],[{**self.step_grant,"scope_sha256":"0"*64}],
                       [{**self.step_grant,"expires_at":(self.now-timedelta(seconds=1)).isoformat()}]):
            with patch.object(live,"probe_world") as probe:
                result=self.inspect(grants)
                self.assertEqual(result["mandatory_held_steps"],["a"])
                probe.assert_not_called()

    def test_invalid_inputs_and_duplicate_grants_denied(self):
        for rows in ([{**self.step_grant,"inputs":{"limit":True}}],
                     [{**self.step_grant,"inputs":{"limit":201}}],
                     [self.step_grant,self.step_grant]):
            with self.assertRaises(PermissionError):
                live.policy(self.environment(rows))

    def test_capacity_denial_prevents_native_probe(self):
        with patch.object(live,"probe_world") as probe:
            result=self.inspect([self.step_grant],["host_review_headroom_insufficient"])
            self.assertEqual(result["mandatory_held_steps"],["a"])
            probe.assert_not_called()

    def test_missing_store_does_not_create_database(self):
        missing=Path(self.tmp.name)/"missing.sqlite3"
        self.world.db_path=missing
        with self.assertRaises(ValueError):live.probe_world(self.engine,{"limit":1})
        self.assertFalse(missing.exists())

    def test_real_reservation_binding_and_host_headroom(self):
        material={"schema":reservations.SCHEMA,"cycle_id":"cycle","revision_sha256":self.revision["revision_sha256"],
            "scope_sha256":self.revision["scope_sha256"],"resource_receipt_sha256":"resource",
            "review_receipt_sha256":self.review["receipt_sha256"],"demand":vector(10),
            "capacity_policy_sha256":live.digest(self.capacity),"expires_at":reservations.stamp(self.now+timedelta(minutes=1)),
            "physical_capacity_reserved":False,"execution_allowed":False,"grants_authority":False}
        receipt=reservations.seal(material,"reservation_sha256")
        sample={"cpu_capacity_milli":4000,"cpu_load_milli":0,"memory_available_bytes":2**30,"disk_free_bytes":2**30}
        with patch.dict(os.environ,self.environment([])),patch.object(live.host,"inspect",return_value={
            "sample":sample,"active_reservations":0,"blockers":[]}):
            args=(self.con,self.cycle,self.revision,self.review,self.graph,self.now)
            self.assertIn("current_logical_reservation_missing",live.resource_check(*args)["blockers"])
            self.con.execute("INSERT INTO cognitive_resource_reservations VALUES(?,?,?,'active',?,NULL,?)",
                ("cycle",self.revision["revision_sha256"],material["expires_at"],json.dumps(receipt),reservations.stamp(self.now)))
            result=live.resource_check(*args)
            self.assertEqual(result["blockers"],[])
            self.assertEqual(result["reservation_sha256"],receipt["reservation_sha256"])
            sample["cpu_capacity_milli"]=250
            self.assertIn("reported_cpu_demand_exceeds_sampled_headroom",live.resource_check(*args)["blockers"])

    def test_policy_change_during_probe_denies_result(self):
        original=live.probe_world
        def changed(engine,inputs,**kwargs):
            result=original(engine,inputs,**kwargs)
            os.environ[live.ENV]="[]"
            return result
        with patch.object(live,"probe_world",side_effect=changed):
            with self.assertRaises(PermissionError):self.inspect([self.step_grant])

    def test_revoked_review_denied_before_probe(self):
        approval.revoke(self.con,self.review,self.now)
        with patch.object(live,"probe_world") as probe:
            with self.assertRaises(PermissionError):self.inspect([self.step_grant])
            probe.assert_not_called()

    def test_individually_fitting_demands_exceed_cumulative_host_headroom(self):
        sample={"cpu_capacity_milli":2000,"cpu_load_milli":0,"memory_available_bytes":2**30,"disk_free_bytes":2**30}
        demand={"cpu_ms":1000,"elapsed_ms":1000,"disk_bytes":250*2**20,"effect_count":0}
        self.assertEqual(live.cumulative_headroom(sample,0,[demand]),[])
        blockers=live.cumulative_headroom(sample,0,[demand,demand])
        self.assertIn("cumulative_cpu_demand_exceeds_sampled_headroom",blockers)
        self.assertIn("cumulative_disk_demand_exceeds_sampled_headroom",blockers)
        self.assertIn("positive_cpu_with_zero_elapsed_budget",live.cumulative_headroom(sample,0,[{**demand,"elapsed_ms":0}]))

    def test_subscription_read_probe_and_missing_next_event(self):
        self.world.observe(kind="sensor",name="Fixture evidence",state={},entity_id="fixture")
        result=live.probe_world(self.engine,{},capability="world.subscription")
        self.assertEqual((result["subscription_cursor"],result["subscription_head"]),(0,1))
        self.assertTrue(result["subscription_next_event_checked"])
        grant={**self.step_grant,"capability_id":"world.subscription","inputs":{}}
        self.assertEqual(live.policy(self.environment([grant])),[grant])
        with sqlite3.connect(self.world.db_path) as con:
            con.execute("DELETE FROM world_subscription_feed")
        with self.assertRaises(ValueError):
            live.probe_world(self.engine,{},capability="world.subscription")

    def test_concurrent_review_overhead_counts_each_plan(self):
        sample={"cpu_capacity_milli":2000,"cpu_load_milli":0,
            "memory_available_bytes":live.host.MIN_MEMORY+live.host.MEMORY_PER_REVIEW,
            "disk_free_bytes":2**30}
        zero=vector(0)
        self.assertEqual(live.cumulative_headroom(sample,0,[zero]),[])
        self.assertIn("cumulative_review_memory_overhead_exceeds_sampled_headroom",
                      live.cumulative_headroom(sample,0,[zero,zero]))
