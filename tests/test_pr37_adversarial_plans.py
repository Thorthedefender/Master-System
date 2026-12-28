"""Adversarial native policy fixtures. No live execution or secret material."""
import copy
import json
import unittest
from datetime import timedelta
from services.fabric.msc_plan_graph import validate
from services.fabric.msc_plan_feasibility import assess
from services.fabric.msc_plan_branches import assess_graph,SCHEMA as BRANCH_SCHEMA
from services.fabric.msc_plan_approval import authorize,review_receipt,store_or_check
from services.fabric.msc_reasoning_outcome import failure
from services.fabric.msc_planning_fairness import choose
from tests.test_pr37_plan_feasibility import fixture as graph_fixture
from tests.test_pr37_plan_approval import fixture as review_fixture,db,env,NOW,HEADERS
from tests.test_pr37_deferred_decisions import QueueTests
from services.fabric.msc_deferred_decisions import enqueue,wake

class AdversarialPlanTests(unittest.TestCase):
    def validate(self,o):return validate("Assess evidence",o,[],True)
    def test_cycle_even_with_valid_entry(self):
        o=graph_fixture();o["plan_graph"]["steps"][1]["depends_on"]=["c"]
        with self.assertRaisesRegex(ValueError,"cyclic_plan_graph"):self.validate(o)
    def test_missing_dependency(self):
        o=graph_fixture();o["plan_graph"]["steps"][1]["depends_on"]=["missing"]
        with self.assertRaisesRegex(ValueError,"missing_plan_prerequisite"):self.validate(o)
    def test_duplicate_step(self):
        o=graph_fixture();o["plan_graph"]["steps"].append(copy.deepcopy(o["plan_graph"]["steps"][0]))
        with self.assertRaises(ValueError):self.validate(o)
    def test_unreachable_disconnected_root(self):
        o=graph_fixture();o["plan_graph"]["steps"][1]["depends_on"]=[]
        with self.assertRaisesRegex(ValueError,"unreachable_plan_step"):self.validate(o)
    def test_fabricated_or_retired_capability_stays_held(self):
        for cap,rev in (("fake.admin",1),("master.runs",1),("world.state",2)):
            o=graph_fixture();o["plan_graph"]["steps"][0].update(capability_id=cap,capability_revision=rev)
            o.update(execution_allowed=True,grant_verified=True,capacity_verified=True)
            r=assess("Assess evidence",o,[],True,o)
            self.assertTrue(r["review_hold"])
            self.assertFalse(r["activation_allowed"])
            self.assertTrue(all(not row["dispatch_allowed"] for row in r["steps"]))
    def test_bool_revision_denied(self):
        o=graph_fixture();o["plan_graph"]["steps"][0].update(capability_id="world.state",capability_revision=True)
        with self.assertRaisesRegex(ValueError,"invalid_plan_capability_reference"):self.validate(o)
    def test_unknown_branch_does_not_fall_through(self):
        o=graph_fixture();o["plan_branches"]={"schema":BRANCH_SCHEMA,"branches":[{"id":"choice",
            "predicate":{"fact":"branch_ready","op":"eq","value":True},"true_steps":["b"],"false_steps":["c"]}]}
        r=assess_graph(self.validate(o),o,{},True)
        self.assertEqual(r["held_steps"],["b","c"])
        self.assertTrue(r["review_hold"])
    def test_optional_branch_cannot_remove_required_prerequisite(self):
        o=graph_fixture();o["plan_graph"]["steps"][2]["required"]=True
        o["plan_branches"]={"schema":BRANCH_SCHEMA,"branches":[{"id":"choice","predicate":{"fact":"ready","op":"eq","value":True},"true_steps":["b"],"false_steps":["c"]}]}
        with self.assertRaises(ValueError):assess_graph(self.validate(o),o,o,True)
    def test_aged_candidate_cannot_overtake_safety(self):
        rows=[{"cycle_id":"old","base_tier":3,"aged":True,"project_sha256":"p","sequence":1},
              {"cycle_id":"safety","base_tier":0,"aged":False,"project_sha256":"q","sequence":2}]
        for row in rows:
            row.update(revision_sha256="r",scope_sha256="s",review_receipt_sha256="g")
        self.assertEqual(choose(rows,{})["cycle_id"],"safety")
    def test_malformed_error_mapping_is_fixed_and_private(self):
        status,body=failure(ValueError("invalid_expected_effects"),"verification")
        self.assertEqual(status,400)
        self.assertEqual(body["outcome_code"],"malformed_request")
        self.assertFalse(body["external_execution_allowed"])

class AdversarialApprovalTests(unittest.TestCase):
    def test_case_variant_duplicate_authorization_denied(self):
        _,b,g=review_fixture()
        with self.assertRaises(PermissionError):
            authorize({**HEADERS,"authorization":HEADERS["Authorization"]},b,environ=env(g),now=NOW)
    def test_naive_authorization_clock_denied(self):
        _,b,g=review_fixture()
        with self.assertRaises(PermissionError):authorize(HEADERS,b,environ=env(g),now=NOW.replace(tzinfo=None))
    def test_expiry_boundary_and_revocation(self):
        _,b,g=review_fixture()
        with self.assertRaises(PermissionError):authorize(HEADERS,b,environ=env(g),now=NOW+timedelta(minutes=10))
        with self.assertRaises(PermissionError):authorize(HEADERS,b,environ={},now=NOW)
    def test_rehashed_forged_execution_grant_rejected(self):
        from services.fabric.msc_goal_normalization import digest
        c,_,g=review_fixture();r=review_receipt(c,g);r["execution_approval"]=True
        r["receipt_sha256"]=digest({k:v for k,v in r.items() if k!="receipt_sha256"})
        with db() as con,self.assertRaises(PermissionError):store_or_check(con,r,record=True,now=NOW)
    def test_indexed_receipt_binding_tampering_denied(self):
        c,_,g=review_fixture();r=review_receipt(c,g)
        with db() as con:
            store_or_check(con,r,record=True,now=NOW)
            con.execute("UPDATE cognitive_plan_review_approvals SET revision_sha256='other'")
            with self.assertRaises(PermissionError):store_or_check(con,r,record=False,now=NOW)

class AdversarialDeferredTests(unittest.TestCase):
    def setUp(self):
        self.queue=QueueTests(methodName="test_enqueue_idempotent")
        self.queue.setUp();self.addCleanup(self.queue.doCleanups)
        self.con=self.queue.con
        self.now=__import__("tests.test_pr37_deferred_decisions",fromlist=["NOW"]).NOW
        enqueue(self.con,self.queue.old,self.queue.review,self.now)
    def wake(self):return wake(self.con,"old",self.queue.new,self.queue.new_review,self.now)
    def test_forged_wake_replay_denied(self):
        self.wake()
        raw=self.con.execute("SELECT wake_json FROM cognitive_deferred_decisions WHERE cycle_id='old'").fetchone()[0]
        data=json.loads(raw);data["execution_allowed"]=True
        self.con.execute("UPDATE cognitive_deferred_decisions SET wake_json=? WHERE cycle_id='old'",(json.dumps(data),))
        with self.assertRaises(ValueError):self.wake()
    def test_corrupt_index_denies_existing_enqueue(self):
        self.con.execute("DELETE FROM cognitive_deferred_dependencies")
        with self.assertRaises(ValueError):enqueue(self.con,self.queue.old,self.queue.review,self.now)
    def test_corrupt_index_denies_duplicate_wake(self):
        self.wake();self.con.execute("DELETE FROM cognitive_deferred_dependencies")
        with self.assertRaises(ValueError):self.wake()
