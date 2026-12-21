import json
import sqlite3
from services.fabric.msc_goal_normalization import digest
import unittest
from datetime import datetime,timezone
from unittest.mock import patch
from services.fabric.msc_decision_rejections import DDL,identity,record,require_not_rejected
from services.fabric.msc_decision_outcome_journal import DDL as JOURNAL_DDL,read as outcome_history

NOW=datetime(2026,1,1,tzinfo=timezone.utc)
def fixture(key,projection="old",graph="graph"):
    r={"declared":True,"scope_admitted":True,"scope_sha256":"scope","objective_sha256":"goal","graph_sha256":graph,"revision_sha256":key}
    c={"cycle_id":key,"evidence":{"plan_revision":r,"decision_outcome":{"receipt_sha256":"outcome"},"source_dependencies":{"dependencies":[{"lane":"world","reference":"id","projection_sha256":projection}],"rule_revision":"rule","world_revision":1}}}
    review={"cycle_id":key,"revision_sha256":key,"operator_review_attested":True,"execution_approval":False,"receipt_sha256":"review"}
    return c,review

class RejectionTests(unittest.TestCase):
    def setUp(self):
        self.con=sqlite3.connect(":memory:")
        self.addCleanup(self.con.close)
        self.con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
        self.con.execute("CREATE TABLE cognitive_deferred_decisions(cycle_id TEXT,status TEXT,wake_json TEXT)")
        self.con.executescript(DDL)
        self.con.execute(JOURNAL_DDL)
        self.con.execute("INSERT INTO cognitive_deferred_decisions VALUES('a','waiting',NULL)")
        for name,key in (("verify_cycle_plan_revision","plan_revision"),("verify_cycle_outcome","decision_outcome")):
            p=patch("services.fabric.msc_decision_rejections."+name,side_effect=lambda c,k=key:c["evidence"][k])
            p.start();self.addCleanup(p.stop)
        p=patch("services.fabric.msc_decision_outcome_journal.verify_cycle_outcome",side_effect=lambda c:{"outcome":"deferred",**c["evidence"]["decision_outcome"]})
        p.start();self.addCleanup(p.stop)
        self.c,self.review=fixture("a")
    def reject(self):
        return record(self.con,self.c,self.review,"insufficient_evidence",NOW)
    def test_same_graph_and_native_evidence_denied_across_new_cycle(self):
        self.reject()
        c,_=fixture("b")
        with self.assertRaises(PermissionError):require_not_rejected(self.con,c)
    def test_global_world_revision_alone_not_change(self):
        self.reject();c,_=fixture("b");c["evidence"]["source_dependencies"]["world_revision"]=99
        with self.assertRaises(PermissionError):require_not_rejected(self.con,c)
    def test_changed_projection_permits_new_review_only(self):
        self.reject();c,_=fixture("b","new")
        require_not_rejected(self.con,c)
    def test_changed_graph_distinct_proposal(self):
        self.reject();c,_=fixture("b",graph="other")
        require_not_rejected(self.con,c)
    def test_idempotence_and_queue_invalidation(self):
        r=self.reject();self.assertEqual(self.reject(),r)
        self.assertEqual(self.con.execute("SELECT status FROM cognitive_deferred_decisions").fetchone()[0],"superseded")
        self.assertFalse(r["execution_allowed"])
    def test_linked_wakes_invalidated_on_record_and_replay(self):
        self.con.execute("INSERT INTO cognitive_deferred_decisions VALUES(?,?,?)",('parent','review_requested',json.dumps({'new_cycle_id':'a'})))
        self.reject()
        self.assertEqual(self.con.execute("SELECT status FROM cognitive_deferred_decisions WHERE cycle_id='parent'").fetchone()[0],'superseded')
        self.con.execute("UPDATE cognitive_deferred_decisions SET status='review_requested' WHERE cycle_id='parent'")
        self.reject()
        self.assertEqual(self.con.execute("SELECT status FROM cognitive_deferred_decisions WHERE cycle_id='parent'").fetchone()[0],'superseded')
    def test_resealed_wrong_cycle_denied(self):
        r=self.reject();r['cycle_id']='other';r['rejection_sha256']=digest({k:v for k,v in r.items() if k!='rejection_sha256'})
        self.con.execute('UPDATE cognitive_decision_rejections SET rejection_sha256=?,receipt_json=?',(r['rejection_sha256'],json.dumps(r)))
        with self.assertRaises(ValueError):require_not_rejected(self.con,self.c)
    def test_rejection_not_rewritten(self):
        self.reject()
        with self.assertRaises(PermissionError):record(self.con,self.c,self.review,"incorrect_plan",NOW)
    def test_corrupt_receipt_fails_closed(self):
        self.reject();self.con.execute("UPDATE cognitive_decision_rejections SET receipt_json='{}'")
        with self.assertRaises(ValueError):require_not_rejected(self.con,self.c)

    def test_native_denial_journal_is_idempotent(self):
        r=self.reject()
        report=outcome_history(self.con,"a",self.c)
        self.assertEqual([v["outcome"] for v in report["events"]],["deferred","denied"])
        self.assertFalse(report["external_execution_verified"])
        self.assertEqual(self.reject(),r)
        self.assertEqual(len(outcome_history(self.con,"a",self.c)["events"]),2)
    def test_lost_native_journal_denial_denied(self):
        self.reject()
        self.con.execute("DELETE FROM cognitive_decision_outcome_journal WHERE event_no=0")
        with self.assertRaises(ValueError):
            outcome_history(self.con,"a",self.c)
