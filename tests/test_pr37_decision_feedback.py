import sqlite3
import json
import unittest
from unittest.mock import patch
from services.fabric.msc_decision_feedback import DDL,reported,observed
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_effect_divergence import SCHEMA,compare

class FeedbackTests(unittest.TestCase):
    def setUp(self):
        self.con=sqlite3.connect(":memory:");self.addCleanup(self.con.close)
        self.con.executescript("""CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY);
            CREATE TABLE cognitive_effect_divergences(cycle_id TEXT,step_id TEXT,observation_sha256 TEXT,receipt_json TEXT,created_at TEXT);""")
        self.con.executescript(DDL);self.con.execute("BEGIN IMMEDIATE")
        from services.fabric.msc_decision_scope import SCHEMA as TARGET_SCHEMA
        self.c={"cycle_id":"c","observations":{"plan_targets":{"schema":TARGET_SCHEMA,"maximum_records":1,
            "steps":[{"step_id":"a","entity_ids":["target"]}]},"plan_expected_effects":{"schema":SCHEMA,
            "steps":[{"step_id":"a","targets":[{"entity_id":"target","expected_projection_sha256":"a"*64}]}]}},
            "evidence":{"plan_graph":{"declared":True,"steps":[{"id":"a"}]}}}
        self.base={"step_id":"a","revision_sha256":"r","checkpoint_sha256":"checkpoint"}
        p=patch("services.fabric.msc_decision_feedback.load_checkpoints",return_value=[self.base])
        p.start();self.addCleanup(p.stop)
        p=patch("services.fabric.msc_decision_feedback.verify_cycle_plan_revision",return_value={"declared":True,"scope_sha256":"s","revision_sha256":"r"})
        p.start();self.addCleanup(p.stop)
    def observation(self,status):
        h='a'*64;observed={} if status=='unknown' else {'target':h if status=='matched_projection' else 'b'*64}
        r={'schema':SCHEMA,'cycle_id':'c','step_id':'a','revision_sha256':'r','checkpoint_sha256':'checkpoint',
           'world_revision':1,'native_snapshot_available':True,**compare({'target':h},observed),
           'independent_effect_adapter_available':False,'automatic_progression_allowed':False}
        r["observation_sha256"]=digest(r)
        self.con.execute("INSERT INTO cognitive_effect_divergences VALUES(?,?,?,?,?)",("c","a",r["observation_sha256"],json.dumps(r),"2026-01-01T00:00:00+00:00"))
        return r
    def test_negative_report_proposal_only(self):
        r=reported(self.con,self.c,"f",-1,"2026-01-01T00:00:00+00:00")
        self.assertIsNotNone(r["adjustment_proposal"]);self.assertFalse(r["policy_changed"])
        self.assertFalse(r["learning_dispatched"]);self.assertIsNone(r["verified_outcome"])
    def test_positive_report_not_verified(self):
        r=reported(self.con,self.c,"f",1,"2026-01-01T00:00:00+00:00")
        self.assertIsNone(r["prediction_error"]);self.assertFalse(r["native_effect_verified"])
    def test_nonfinite_score_rejected(self):
        for n in (float("nan"),float("inf"),True):
            with self.assertRaises(ValueError):reported(self.con,self.c,"f",n,"2026-01-01T00:00:00+00:00")
    def test_divergence_proposal_not_policy(self):
        r=observed(self.con,self.c,self.observation("diverged"),"2026-01-01T00:00:00+00:00")
        self.assertEqual(r["diverged_projection_count"],1)
        self.assertIsNotNone(r["adjustment_proposal"]);self.assertFalse(r["policy_changed"])
    def test_match_not_actual_effect(self):
        r=observed(self.con,self.c,self.observation("matched_projection"),"2026-01-01T00:00:00+00:00")
        self.assertIsNone(r["verified_outcome"]);self.assertIsNone(r["adjustment_proposal"])
    def test_repeated_observation_is_idempotent(self):
        o=self.observation("unknown")
        self.assertEqual(observed(self.con,self.c,o,"2026-01-01T00:00:00+00:00"),observed(self.con,self.c,o,"2026-01-01T00:00:01+00:00"))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_decision_feedback_receipts").fetchone()[0],1)
    def test_resealed_false_target_status_denied(self):
        r=self.observation('diverged');r['targets'][0]['status']='matched_projection';r['status']='matched_projection_only'
        r['observation_sha256']=digest({k:v for k,v in r.items() if k!='observation_sha256'})
        self.con.execute('INSERT INTO cognitive_effect_divergences VALUES(?,?,?,?,?)',('c','a',r['observation_sha256'],json.dumps(r),'2026-01-01T00:00:00+00:00'))
        with self.assertRaises(ValueError):observed(self.con,self.c,r,'2026-01-01T00:00:00+00:00')
    def test_invalid_feedback_id_and_huge_score_denied(self):
        for key,score in ((None,0),('',0),('f',10**1000)):
            with self.assertRaises(ValueError):reported(self.con,self.c,key,score,'2026-01-01T00:00:00+00:00')
    def test_missing_backing_observation_denied(self):
        o=self.observation("unknown");self.con.execute("DELETE FROM cognitive_effect_divergences")
        with self.assertRaises(ValueError):observed(self.con,self.c,o,"2026-01-01T00:00:00+00:00")

    def test_inventory_recomputes_observation_and_quarantines_reports(self):
        from services.fabric.msc_decision_feedback import review_inventory
        reported(self.con,self.c,"f",-1,"2026-01-01T00:00:00+00:00")
        o=self.observation("unknown");observed(self.con,self.c,o,"2026-01-01T00:00:00+00:00")
        r=review_inventory(self.con,self.c)
        self.assertEqual((r["caller_reports"],r["native_projection_observations"],r["review_adjustment_proposals"]),(1,1,2))
        self.assertFalse(r["native_outcome_verified"])
        self.con.execute("DELETE FROM cognitive_effect_divergences")
        with self.assertRaises(ValueError):review_inventory(self.con,self.c)

    def test_resealed_expected_target_substitution_denied(self):
        r=self.observation("unknown")
        r.update(compare({"target":"b"*64},{}))
        r["observation_sha256"]=digest({k:v for k,v in r.items() if k!="observation_sha256"})
        self.con.execute("DELETE FROM cognitive_effect_divergences")
        self.con.execute("INSERT INTO cognitive_effect_divergences VALUES(?,?,?,?,?)",("c","a",r["observation_sha256"],json.dumps(r),"2026-01-01T00:00:00+00:00"))
        with self.assertRaises(ValueError):observed(self.con,self.c,r,"2026-01-01T00:00:00+00:00")

    def test_feedback_capacity_and_timestamp(self):
        now="2026-01-01T00:00:00+00:00"
        for n in range(128):
            reported(self.con,self.c,f"f{n}",0,now)
        self.assertEqual(reported(self.con,self.c,"f0",0,now)["reported_score"],0)
        with self.assertRaises(PermissionError):reported(self.con,self.c,"overflow",0,now)
        with self.assertRaises(PermissionError):reported(self.con,self.c,"f0",0,"2025-12-31T23:59:59+00:00")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_decision_feedback_receipts").fetchone()[0],128)

    def test_feedback_cannot_predate_observation(self):
        o=self.observation("unknown")
        with self.assertRaises(ValueError):
            observed(self.con,self.c,o,"2025-12-31T23:59:59+00:00")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_decision_feedback_receipts").fetchone()[0],0)
