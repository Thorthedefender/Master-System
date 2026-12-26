import hashlib
import json
import sqlite3
import unittest
from datetime import datetime,timedelta,timezone
from services.fabric import msc_owner_objective_priority as priority
from services.fabric import msc_planning_fairness as fairness
from services.fabric import msc_plan_approval as approval
from services.fabric.msc_plan_revision import snapshot
from services.fabric.msc_goal_normalization import digest

NOW=datetime(2026,1,1,tzinfo=timezone.utc)

def fixture(cid,sequence,*,categories=(),effect="read_only",explicit=True,owner=False,age=0):
    cycle={"cycle_id":cid,"goal":"Review "+cid,"observations":{},"constraints":[],
        "runtime_context":{"run_id":"run-"+cid,"project":approval.PROJECT,"principal":"local","policy_revision":"v1"},
        "context_manifest":{"scope_admission_checked":True},"candidate_plan":["Review"],
        "evidence":{"plan_graph":{"declared":True,"graph_sha256":"graph"},"plan_alternatives":{},"plan_feasibility":{},
            "plan_impact":{},"normalized_goal":{"explicit":explicit,"scope_admission_checked":True,"effect":effect},
            "missing_information":{"checklist":[{"category":c} for c in categories]}}}
    rev=snapshot(cycle)
    cycle["evidence"]["plan_revision"]=rev
    token="test-only-token-"+cid+"x"*40
    body={"cycle_id":cid,"project":approval.PROJECT,"scope_sha256":rev["scope_sha256"],
        "revision_sha256":rev["revision_sha256"],"action":approval.ACTION}
    grant={**body,"grant_id":"grant-"+cid,"reviewer":"operator","token_sha256":hashlib.sha256(token.encode()).hexdigest(),
        "expires_at":(NOW+timedelta(minutes=10)).isoformat()}
    verified=approval.authorize({"Authorization":"Bearer "+token},body,environ={approval.ENV:json.dumps([grant])},now=NOW)
    review=approval.review_receipt(cycle,verified)
    designation={"cycle_id":cid,"revision_sha256":rev["revision_sha256"],"scope_sha256":rev["scope_sha256"],
        "objective_sha256":rev["objective_sha256"],"review_grant_fingerprint":review["grant_fingerprint"],
        "expires_at":(NOW+timedelta(minutes=5)).isoformat()}
    created=(NOW-timedelta(seconds=age)).isoformat()
    env={priority.ENV:json.dumps([designation] if owner else [])}
    return cycle,review,designation,created,sequence,env

def candidate(*args,**kwargs):
    c,r,d,created,seq,env=fixture(*args,**kwargs)
    return fairness.candidate(c,r,created,seq,NOW,environ=env)

def batch(*specs):
    fixtures=[fixture(cid,seq,**kwargs) for cid,seq,kwargs in specs]
    grants=[d for _,_,d,_,_,env in fixtures if json.loads(env[priority.ENV])]
    env={priority.ENV:json.dumps(grants)}
    return [fairness.candidate(c,r,created,seq,NOW,environ=env) for c,r,_,created,seq,_ in fixtures]

class OwnerPriorityTests(unittest.TestCase):
    def test_authenticated_owner_precedes_older_ordinary_and_discretionary(self):
        rows=batch(("ordinary",1,{"age":300}),("discretionary",2,{"explicit":False,"age":300}),
              ("owner",3,{"owner":True}))
        self.assertEqual(fairness.choose(rows,{})["cycle_id"],"owner")
        self.assertTrue(rows[2]["owner_priority"]["owner_objective_authenticated"])

    def test_safety_never_displaced_by_owner_or_age(self):
        rows=batch(("owner",1,{"owner":True,"age":300}),("safety",2,{"categories":["constraint"]}),
              ("ordinary",3,{"age":300}))
        self.assertEqual(fairness.choose(rows,{})["cycle_id"],"safety")
        self.assertEqual(candidate("mutation",4,owner=True,effect="write_requested")["owner_priority"]["tier"],0)

    def test_generic_review_holds_do_not_erase_owner_priority(self):
        row=candidate("owner",1,owner=True,categories=["plan_risk","plan_rollback","evidence_sufficiency","decision_scope"])
        self.assertEqual(row["owner_priority"]["tier"],1)
        self.assertFalse(row["owner_priority"]["execution_allowed"])

    def test_current_review_grant_alone_does_not_authenticate_owner_objective(self):
        self.assertEqual(candidate("ordinary",1)["owner_priority"]["tier"],2)
        self.assertEqual(candidate("implicit",2,owner=True,explicit=False)["owner_priority"]["tier"],3)

    def test_wrong_revision_scope_objective_fingerprint_or_expiry_denies_owner_tier(self):
        c,r,d,created,seq,_=fixture("owner",1,owner=True)
        for key in ("revision_sha256","scope_sha256","objective_sha256","review_grant_fingerprint"):
            env={priority.ENV:json.dumps([{**d,key:"0"*64}])}
            self.assertEqual(fairness.candidate(c,r,created,seq,NOW,environ=env)["owner_priority"]["tier"],2)
        for expires in (NOW.isoformat(),(NOW+timedelta(hours=1)).isoformat()):
            env={priority.ENV:json.dumps([{**d,"expires_at":expires}])}
            self.assertEqual(fairness.candidate(c,r,created,seq,NOW,environ=env)["owner_priority"]["tier"],2)

    def test_duplicate_designation_and_resealed_authority_claim_denied(self):
        c,r,d,created,seq,env=fixture("owner",1,owner=True)
        with self.assertRaises(PermissionError):priority.policy({priority.ENV:json.dumps([d,d])})
        row=fairness.candidate(c,r,created,seq,NOW,environ=env)
        row["owner_priority"]["grants_authority"]=True
        with self.assertRaises(ValueError):fairness.choose([row],{})

    def test_aged_discretionary_progress_within_ordinary_tier(self):
        old=candidate("old",1,explicit=False,age=300)
        for n in range(2,20):
            self.assertEqual(fairness.choose([candidate("new"+str(n),n),old],{})["cycle_id"],"old")

    def test_persisted_mixed_queue_drains_in_priority_order(self):
        rows=batch(("ordinary",1,{}),("owner",2,{"owner":True}),("safe",3,{"categories":["conflict"]}))
        with sqlite3.connect(":memory:") as con:
            con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
            con.executemany("INSERT INTO cognitive_cycles VALUES(?)",[(r["cycle_id"],) for r in rows])
            con.executescript(fairness.DDL)
            con.execute("BEGIN IMMEDIATE")
            for expected in ("safe","owner","ordinary"):
                self.assertEqual(fairness.nominate(con,rows,NOW)["cycle_id"],expected)
            self.assertEqual(fairness.nominate(con,rows,NOW)["status"],"no_new_review_nomination")
            saved=con.execute("SELECT sequence,cycle_id,revision_sha256,project_sha256,receipt_json FROM cognitive_fair_review_nominations ORDER BY sequence").fetchall()
            self.assertEqual([fairness.verify_saved(r)[1]["owner_priority"]["tier"] for r in saved],[0,1,2])

    def test_nomination_postcondition_failure_rolls_back_only_nomination(self):
        row=candidate("owner",1,owner=True)
        with sqlite3.connect(":memory:") as con:
            con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
            con.executescript(fairness.DDL)
            con.execute("CREATE TRIGGER corrupt AFTER INSERT ON cognitive_fair_review_nominations BEGIN UPDATE cognitive_fair_review_nominations SET receipt_json='{}'; END")
            con.execute("BEGIN IMMEDIATE")
            con.execute("INSERT INTO cognitive_cycles VALUES('owner')")
            with self.assertRaises(ValueError):fairness.nominate(con,[row],NOW)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM cognitive_fair_review_nominations").fetchone()[0],0)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM cognitive_cycles").fetchone()[0],1)

    def test_mixed_policy_snapshots_denied(self):
        with self.assertRaises(ValueError):
            fairness.choose([candidate("owner",1,owner=True),candidate("ordinary",2)],{})
