import unittest
import sqlite3
import json
from copy import deepcopy
from services.fabric.msc_decision_registry import DDL,INDEX,append,page,alternatives,verify_record,build
from services.fabric.msc_decision_scoring import score
from services.fabric.msc_priority_policy import priority
from services.fabric.msc_decision_outcomes import review_outcome,cycle_outcome
from services.fabric.msc_plan_revision import snapshot
from uuid import uuid4

def fixture():
    cid,mid,aid=[str(uuid4()) for _ in range(3)]
    c={"cycle_id":cid,"runtime_context":{"run_id":cid,"project":"legacy-shared","principal":"unattributed-local","policy_revision":"v1"},
       "goal":"SECRET_INPUT","observations":{"password":"SECRET_PASSWORD"},"constraints":[],
       "context_manifest":{"scope_admission_checked":True},"candidate_plan":["SECRET_PLAN"],
       "action":{"status":"candidate_only","requires_human_approval":True,"may_execute":False,"external_execution_performed":False},
       "contradiction_graph":{"count":0},"evidence":{"plan_graph":{"declared":True,"graph_sha256":"graph"},
       "plan_alternatives":{},"plan_feasibility":{},"evidence_sufficiency":{"review_hold":True},
       "missing_information":{"prerequisites_unresolved":True},"abstention":{"candidate_review_permitted":False}}}
    c["evidence"]["decision_outcome"]=cycle_outcome(c)
    c["evidence"]["plan_revision"]=snapshot(c)
    s=score("evidence_first",{"uncertainty":.5,"conflict_penalty":.1})
    row={"candidate_id":aid,"candidate_type":"evidence_first","review_state":"review_ready","review_score":s["score"],
         "blockers":[],"title":"SECRET_TITLE","steps":["SECRET_STEP"],"metrics":{"decision_scoring":s,
         "review_priority":priority("evidence_first","review_ready",safety_hold=True,explicit_objective=True)}}
    row["metrics"]["decision_outcome"]=review_outcome(row)
    return c,mid,[row]

class RegistryTests(unittest.TestCase):
    def test_minimized_and_reconstructible(self):
        c,m,rows=fixture();r=build(c,m,rows)
        self.assertNotIn("SECRET",json.dumps(r))
        self.assertEqual(verify_record(r,rows,matrix_id=m,cycle_id=c["cycle_id"],cycle=c),r)
    def test_modified_cycle_rejected(self):
        c,m,rows=fixture();r=build(c,m,rows)
        c["candidate_plan"].append("changed");c["evidence"]["plan_revision"]=snapshot(c)
        with self.assertRaises(ValueError):verify_record(r,rows,matrix_id=m,cycle_id=c["cycle_id"],cycle=c)
    def test_missing_policy_rejected(self):
        _,_,rows=fixture();del rows[0]["metrics"]["decision_scoring"]
        with self.assertRaises(ValueError):alternatives(rows)
    def test_score_mutation_rejected(self):
        _,_,rows=fixture();rows[0]["review_score"]=1
        with self.assertRaises(ValueError):alternatives(rows)
    def test_duplicate_candidate_rejected(self):
        _,_,rows=fixture()
        with self.assertRaises(ValueError):alternatives(rows+deepcopy(rows))
    def test_atomic_and_bounded_page(self):
        c,m,rows=fixture();r=build(c,m,rows)
        with sqlite3.connect(":memory:") as con:
            con.execute("CREATE TABLE decision_matrices(matrix_id TEXT PRIMARY KEY)")
            con.execute("CREATE TABLE decision_candidates(candidate_id TEXT,candidate_type TEXT,review_state TEXT,review_score REAL,metrics_json TEXT,blockers_json TEXT,matrix_id TEXT)")
            con.execute(DDL);con.execute(INDEX)
            con.execute("INSERT INTO decision_matrices VALUES(?)",(m,))
            a=rows[0];con.execute("INSERT INTO decision_candidates VALUES(?,?,?,?,?,?,?)",
                (a["candidate_id"],a["candidate_type"],a["review_state"],a["review_score"],json.dumps(a["metrics"]),json.dumps(a["blockers"]),m))
            append(con,r,"2026-01-01T00:00:00Z")
            self.assertEqual(page(con,c["cycle_id"])["items"][0]["receipt"],r)
            self.assertEqual(page(con,str(uuid4()))["items"],[])
            with self.assertRaises(ValueError):page(con,c["cycle_id"],limit=51)
            with self.assertRaises(sqlite3.IntegrityError):append(con,r,"now")
    def test_receipt_tamper_rejected(self):
        c,m,rows=fixture();r=build(c,m,rows);r["execution_allowed"]=True
        with self.assertRaises(ValueError):verify_record(r,rows,matrix_id=m,cycle_id=c["cycle_id"])
