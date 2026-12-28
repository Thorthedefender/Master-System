import sqlite3
import unittest
from unittest.mock import patch
from services.fabric.msc_autonomy_modes import DDL
from services.fabric.msc_autonomy_allowlist import assess,precheck
from tests.test_pr37_autonomy_modes import NOW,grant,change,env

class AllowlistTests(unittest.TestCase):
    def setUp(self):
        self.con=sqlite3.connect(":memory:");self.addCleanup(self.con.close)
        from services.fabric.msc_autonomy_pause import DDL as CONTROL_DDL
        self.con.executescript(DDL+";"+CONTROL_DDL);self.con.execute("BEGIN IMMEDIATE")
        self.pin={"declared":True,"scope_admitted":True,"revision_sha256":"r","scope_sha256":"s"}
        self.cycle={"cycle_id":"c","runtime_context":{"project":"legacy-shared"},
            "evidence":{"plan_graph":{"steps":[{"id":"a","capability_id":"master.runtime-contract","capability_revision":1},
                {"id":"b","capability_id":"brain.cycle","capability_revision":1}]}}}
        self.review={"project":"legacy-shared","cycle_id":"c","revision_sha256":"r","scope_sha256":"s",
            "operator_review_attested":True,"execution_approval":False,"execution_allowed":False,"grants_authority":False,"receipt_sha256":"review"}
        p=patch("services.fabric.msc_autonomy_allowlist.verify_cycle_plan_revision",return_value=self.pin)
        p.start();self.addCleanup(p.stop)
    def mode(self,mode):
        self.g=grant(mode=mode);self.m=change(self.con,self.g)
        self.req={"action":"inspect_runtime_contract","capability_id":"master.runtime-contract","capability_revision":1,
            "mode_revision":self.m["revision"],"mode_sha256":self.m["mode_sha256"],
            "cycle_id":"c","revision_sha256":"r","scope_sha256":"s","step_id":"a","project":"legacy-shared"}
    def check(self,req=None,environ=None):
        return assess(self.con,self.cycle,self.review,self.req if req is None else req,
                      environ=env(self.g) if environ is None else environ,now=NOW)
    def proposal(self):
        return {**self.req,"action":"propose_candidate_review","capability_id":"brain.cycle","step_id":"b"}
    def test_observe_only_exact_metadata_read(self):
        self.mode("OBSERVE");r=self.check()
        self.assertTrue(r["action_allowlisted"]);self.assertFalse(r["invocation_allowed"])
        with self.assertRaises(PermissionError):self.check(self.proposal())
    def test_propose_never_dispatches_post(self):
        self.mode("PROPOSE");r=self.check(self.proposal())
        self.assertEqual(r["effect_class"],"candidate_review_only")
        self.assertFalse(r["claim_allowed"]);self.assertFalse(r["execution_allowed"])
    def test_scoped_execute_cannot_activate_world_write(self):
        self.mode("SCOPED_EXECUTE")
        with self.assertRaises(PermissionError):
            self.check({**self.req,"action":"world.observe","capability_id":"world.observe"})
        self.assertFalse(self.check(self.proposal())["native_dispatch_adapter_available"])
    def test_revoked_mode_denies(self):
        self.mode("OBSERVE")
        with self.assertRaises(PermissionError):self.check(environ={})
    def test_stale_mode_pin_denies(self):
        self.mode("OBSERVE")
        with self.assertRaises(PermissionError):self.check({**self.req,"mode_sha256":"other"})
    def test_wrong_revision_and_bool_denied_before_claim(self):
        self.mode("OBSERVE")
        for rev in (True,2):
            with self.assertRaises(PermissionError):precheck({**self.req,"capability_revision":rev})
    def test_scope_expansion_and_step_substitution_denied(self):
        self.mode("OBSERVE")
        for field,value in (("project","other"),("scope_sha256","other"),("cycle_id","other"),("step_id","b")):
            with self.assertRaises(PermissionError):self.check({**self.req,field:value})
    def test_no_arbitrary_arguments_or_routes(self):
        self.mode("PROPOSE")
        for key,value in (("route","/api/world/observe"),("targets",["other"]),("arguments",{})):
            with self.assertRaises(ValueError):self.check({**self.req,key:value})
    def test_review_authority_and_boolean_step_revision_denied(self):
        self.mode('OBSERVE');self.review['grants_authority']=True
        with self.assertRaises(PermissionError):self.check()
        self.review['grants_authority']=False;self.cycle['evidence']['plan_graph']['steps'][0]['capability_revision']=True
        with self.assertRaises(PermissionError):self.check()
    def test_non_string_pins_denied(self):
        self.mode('OBSERVE')
        for field in ('cycle_id','step_id','mode_sha256','revision_sha256','scope_sha256'):
            with self.assertRaises(PermissionError):precheck({**self.req,field:True})
    def test_forged_execution_review_denied(self):
        self.mode("OBSERVE");self.review["execution_approval"]=True
        with self.assertRaises(PermissionError):self.check()

    def test_paused_admission_blocks_allowlisted_read(self):
        from services.fabric import msc_autonomy_pause as pause
        self.mode("OBSERVE")
        pause.pause(self.con,0,0,NOW)
        with self.assertRaises(PermissionError):self.check()

    def test_native_permission_contract_change_denied(self):
        from dataclasses import replace
        from services.system.msc_master_capabilities import REGISTRY
        self.mode("OBSERVE")
        descriptor=REGISTRY.resolve("master.runtime-contract","server_integrated")
        with patch("services.fabric.msc_autonomy_allowlist.REGISTRY.resolve",return_value=replace(descriptor,permission_requirement="changed")):
            with self.assertRaises(PermissionError):self.check()

    def test_native_descriptor_layer_and_lifecycle_mismatch_denied(self):
        from dataclasses import replace,asdict
        from services.system.msc_master_capabilities import REGISTRY
        from services.fabric.msc_goal_normalization import digest
        self.mode("OBSERVE")
        native=REGISTRY.resolve("master.runtime-contract","server_integrated")
        self.assertEqual(self.check()["native_descriptor_sha256"],digest(asdict(native)))
        for descriptor in (replace(native,minimum_layer=1),replace(native,lifecycle="retired"),replace(native,capability_id="master.other")):
            with patch("services.fabric.msc_autonomy_allowlist.REGISTRY.resolve",return_value=descriptor):
                with self.assertRaises(PermissionError):self.check()
