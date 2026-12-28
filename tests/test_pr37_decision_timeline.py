import unittest
import sqlite3
import json
from datetime import timedelta
from datetime import datetime,timezone
from unittest.mock import patch
from services.fabric.msc_decision_timeline import project,unavailable
from services.fabric.msc_goal_normalization import digest
NOW=datetime(2026,1,1,tzinfo=timezone.utc)
class TimelineTests(unittest.TestCase):
    def setUp(self):
        self.con=sqlite3.connect(":memory:");self.addCleanup(self.con.close)
        self.con.executescript("""CREATE TABLE cognitive_decision_corrections(previous_cycle_id,current_cycle_id,correction_sha256,receipt_json);
        CREATE TABLE cognitive_plan_supersessions(previous_cycle_id,current_cycle_id,supersession_sha256,receipt_json);
        CREATE TABLE cognitive_plan_review_approvals(grant_id,cycle_id,revision_sha256,receipt_json);
        CREATE TABLE cognitive_plan_review_revocations(grant_id,cycle_id,revision_sha256,receipt_json,revoked_at);
        CREATE TABLE cognitive_deferred_decisions(cycle_id,status,receipt_json);""")
        self.c={"cycle_id":"c","evidence":{"plan_graph":{"declared":True,"order":["private-a","private-b"],
            "required_closure":["private-a"],"steps":[{"id":"private-a","depends_on":[]},{"id":"private-b","depends_on":["private-a"]}]}}}
        for name,value in (("verify_cycle_plan_revision",{"scope_admitted":True,"revision_sha256":"r","scope_sha256":"s"}),("rejections.matching",None),("cancellation.get",None),("pause.latest",(None,None)),("load",None)):
            p=patch("services.fabric.msc_decision_timeline."+name,return_value=value);p.start();self.addCleanup(p.stop)
    def project(self):return project(self.con,self.c,NOW,environ={})
    def test_redacted_dependency_numbers(self):
        r=self.project()
        self.assertEqual(r["steps"][1]["prerequisites"],[1])
        self.assertNotIn("private-a",str(r))
        self.assertFalse(r["execution_allowed"]);self.assertFalse(r["actual_outcome_verified"])
    def test_cancelled_takes_precedence(self):
        with patch("services.fabric.msc_decision_timeline.cancellation.get",return_value={"cancelled":True}), patch("services.fabric.msc_decision_timeline.cancellation.verify_cleanup"):
            self.assertEqual(self.project()["status"],"cancelled")
    def test_paused_state(self):
        with patch("services.fabric.msc_decision_timeline.pause.latest",return_value=({"generation":2},None)):
            self.assertEqual(self.project()["status"],"paused")
    def test_denied_state(self):
        with patch("services.fabric.msc_decision_timeline.rejections.matching",return_value={"denied":True}):
            self.assertEqual(self.project()["status"],"denied")
    def test_corrupt_receipt_not_displayed_as_success(self):
        self.con.execute("INSERT INTO cognitive_plan_review_approvals VALUES('g','c','r','{}')")
        self.assertEqual(self.project(),unavailable())
    def test_revoked_grant_not_counted_as_current(self):
        grant={'grant_id':'g','expires_at':(NOW+timedelta(minutes=1)).isoformat()}
        r={'schema':'MSC-PLAN-REVIEW-1.0','expires_at':grant['expires_at'],'grant_id':'g','cycle_id':'c','revision_sha256':'r','scope_sha256':'s','operator_review_attested':True,'execution_approval':False,'execution_allowed':False,'grants_authority':False,'grant_fingerprint':digest(grant)};r['receipt_sha256']=digest(r)
        self.con.execute('INSERT INTO cognitive_plan_review_approvals VALUES(?,?,?,?)',('g','c','r',json.dumps(r)))
        with patch('services.fabric.msc_decision_timeline.policy',return_value=[grant]):
            self.assertEqual(self.project()['configured_unexpired_review_count'],1)
            from services.fabric.msc_plan_approval import revoke
            revoke(self.con,r,NOW)
            self.assertEqual(self.project()['configured_unexpired_review_count'],0)
            self.assertEqual(self.project()['revoked_review_count'],1)
    def test_missing_table_returns_unavailable(self):
        self.con.execute('DROP TABLE cognitive_plan_review_approvals')
        self.assertEqual(self.project(),unavailable())
    def test_no_plan_is_not_complete(self):
        self.c["evidence"]["plan_graph"]["declared"]=False
        self.assertEqual(self.project()["status"],"no_explicit_plan")
        self.assertFalse(self.project()["actual_outcome_verified"])

    def test_local_withdrawal_status_does_not_claim_live_revalidation(self):
        from services.fabric import msc_source_withdrawal as withdrawal
        from services.fabric.msc_context_manifest import ContextHold
        self.c["evidence"]["source_dependencies"]={"dependencies":[],"world_revision":None,"rule_revision":"r"}
        with patch.object(withdrawal,"verify_cycle_registry",side_effect=ContextHold(["native_source_explicitly_withdrawn"])):
            r=self.project()
        self.assertEqual(r["status"],"source_withdrawn")
        self.assertEqual(r["local_source_withdrawal_status"],"withdrawn")
        self.assertFalse(r["current_source_revalidated"])
        self.assertFalse(r["execution_allowed"])

    def test_verified_correction_takes_precedence_without_claiming_terminal_current(self):
        with patch("services.fabric.msc_decision_timeline.corrections.verified_chain",return_value=[{},{}]):
            r=self.project()
            self.assertEqual(r["status"],"corrected")
            self.assertEqual(r["verified_correction_link_count"],2)
            self.assertFalse(r["correction_terminal_current_verified"])
        with patch("services.fabric.msc_decision_timeline.corrections.verified_chain",side_effect=ValueError("corrupt")):
            self.assertEqual(self.project(),unavailable())

    def test_timeline_owns_read_snapshot_only_when_needed(self):
        self.assertFalse(self.con.in_transaction)
        self.assertTrue(self.project()["local_snapshot_atomic"])
        self.assertFalse(self.con.in_transaction)
        self.con.execute("BEGIN IMMEDIATE")
        self.assertTrue(self.project()["local_snapshot_atomic"])
        self.assertTrue(self.con.in_transaction)
        self.con.rollback()

    def test_resealed_grant_expiry_not_counted(self):
        grant={"grant_id":"g","expires_at":(NOW+timedelta(minutes=5)).isoformat()}
        r={"schema":"MSC-PLAN-REVIEW-1.0","grant_id":"g","cycle_id":"c","revision_sha256":"r","scope_sha256":"s",
            "operator_review_attested":True,"execution_approval":False,"execution_allowed":False,"grants_authority":False,
            "grant_fingerprint":digest(grant),"expires_at":(NOW+timedelta(minutes=10)).isoformat()}
        r["receipt_sha256"]=digest(r)
        self.con.execute("INSERT INTO cognitive_plan_review_approvals VALUES(?,?,?,?)",("g","c","r",json.dumps(r)))
        with patch("services.fabric.msc_decision_timeline.policy",return_value=[grant]):
            self.assertEqual(self.project()["configured_unexpired_review_count"],0)

    def test_cancelled_cleanup_missing_is_unavailable(self):
        with patch("services.fabric.msc_decision_timeline.cancellation.get",return_value={"cancelled":True}), patch("services.fabric.msc_decision_timeline.cancellation.verify_cleanup",side_effect=ValueError("missing")):
            self.assertEqual(self.project(),unavailable())
