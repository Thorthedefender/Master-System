import sqlite3
import json
import unittest
from unittest.mock import patch
from services.fabric.msc_decision_feedback import DDL,reported,observed
from services.fabric.msc_goal_normalization import digest

class FeedbackTests(unittest.TestCase):
    def setUp(self):
        self.con=sqlite3.connect(":memory:");self.addCleanup(self.con.close)
        self.con.executescript("""CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY);
            CREATE TABLE cognitive_effect_divergences(cycle_id TEXT,step_id TEXT,observation_sha256 TEXT,receipt_json TEXT);""")
        self.con.executescript(DDL);self.con.execute("BEGIN IMMEDIATE")
        self.c={"cycle_id":"c"}
        p=patch("services.fabric.msc_decision_feedback.verify_cycle_plan_revision",return_value={"declared":True,"scope_sha256":"s","revision_sha256":"r"})
        p.start();self.addCleanup(p.stop)
    def observation(self,status):
        r={"cycle_id":"c","step_id":"a","revision_sha256":"r","execution_confirmed":False,"postcondition_verified":False,
           "targets":[{"status":status}],"status":"matched_projection_only" if status=="matched_projection" else status}
        r["observation_sha256"]=digest(r)
        self.con.execute("INSERT INTO cognitive_effect_divergences VALUES(?,?,?,?)",("c","a",r["observation_sha256"],json.dumps(r)))
        return r
    def test_negative_report_proposal_only(self):
        r=reported(self.con,self.c,"f",-1,"now")
        self.assertIsNotNone(r["adjustment_proposal"]);self.assertFalse(r["policy_changed"])
        self.assertFalse(r["learning_dispatched"]);self.assertIsNone(r["verified_outcome"])
    def test_positive_report_not_verified(self):
        r=reported(self.con,self.c,"f",1,"now")
        self.assertIsNone(r["prediction_error"]);self.assertFalse(r["native_effect_verified"])
    def test_nonfinite_score_rejected(self):
        for n in (float("nan"),float("inf"),True):
            with self.assertRaises(ValueError):reported(self.con,self.c,"f",n,"now")
    def test_divergence_proposal_not_policy(self):
        r=observed(self.con,self.c,self.observation("diverged"),"now")
        self.assertEqual(r["diverged_projection_count"],1)
        self.assertIsNotNone(r["adjustment_proposal"]);self.assertFalse(r["policy_changed"])
    def test_match_not_actual_effect(self):
        r=observed(self.con,self.c,self.observation("matched_projection"),"now")
        self.assertIsNone(r["verified_outcome"]);self.assertIsNone(r["adjustment_proposal"])
    def test_repeated_observation_is_idempotent(self):
        o=self.observation("unknown")
        self.assertEqual(observed(self.con,self.c,o,"now"),observed(self.con,self.c,o,"later"))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_decision_feedback_receipts").fetchone()[0],1)
    def test_missing_backing_observation_denied(self):
        o=self.observation("unknown");self.con.execute("DELETE FROM cognitive_effect_divergences")
        with self.assertRaises(ValueError):observed(self.con,self.c,o,"now")
