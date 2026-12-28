import sqlite3
import json
from datetime import timedelta
from services.fabric.msc_goal_normalization import digest
import unittest
from datetime import datetime,timezone
from unittest.mock import patch
from services.fabric.msc_plan_pause import DDL,pause,resume,require_unpaused
from services.fabric.msc_plan_cancellation import DDL as CANCEL

NOW=datetime(2026,1,1,tzinfo=timezone.utc)
class PauseTests(unittest.TestCase):
    def setUp(self):
        self.con=sqlite3.connect(":memory:");self.addCleanup(self.con.close)
        self.con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
        self.con.execute(CANCEL);self.con.execute(DDL);self.con.execute("BEGIN IMMEDIATE")
        self.c={"cycle_id":"c"}
        self.rev={"declared":True,"scope_admitted":True,"revision_sha256":"r","scope_sha256":"s"}
        self.review={"cycle_id":"c","revision_sha256":"r","scope_sha256":"s","receipt_sha256":"review","operator_review_attested":True,"execution_approval":False}
        self.state={"uncertainties":[],"reconciliation_held_steps":[]}
        for name,value in (("verify_cycle_plan_revision",self.rev),("initialize",self.state),("recovery",self.state)):
            p=patch("services.fabric.msc_plan_pause."+name,return_value=value);p.start();self.addCleanup(p.stop)
    def pause(self):return pause(self.con,self.c,self.review,NOW)
    def resume(self,p):return resume(self.con,self.c,self.review,p["pause_sha256"],NOW)
    def test_pause_fences_and_resume_review_only(self):
        p=self.pause()
        with self.assertRaises(PermissionError):require_unpaused(self.con,"c")
        r=self.resume(p)
        require_unpaused(self.con,"c")
        self.assertFalse(r["external_execution_resumed"])
    def test_duplicate_pause_resume(self):
        p=self.pause();self.assertEqual(self.pause(),p)
        r=self.resume(p);self.assertEqual(self.resume(p),r)
    def test_second_pause_generation(self):
        p=self.pause();r=self.resume(p);q=self.pause()
        self.assertEqual(q["generation"],2);self.assertEqual(q["previous_resume_sha256"],r["resume_sha256"])
        with self.assertRaises(PermissionError):self.resume(p)
    def test_changed_checkpoint_denies_resume(self):
        p=self.pause();self.state["uncertainties"]=[{"step_id":"a"}]
        with self.assertRaises(PermissionError):self.resume(p)
    def test_changed_revision_denies_resume(self):
        p=self.pause();self.rev["revision_sha256"]="other";self.review["revision_sha256"]="other"
        with self.assertRaises(PermissionError):self.resume(p)
    def test_wrong_scope_denies_resume(self):
        p=self.pause();self.review["scope_sha256"]="other"
        with self.assertRaises(PermissionError):self.resume(p)
    def test_bad_pin_denies_resume(self):
        self.pause()
        with self.assertRaises(PermissionError):resume(self.con,self.c,self.review,"other",NOW)
    def test_resealed_resume_execution_claim_denied(self):
        p=self.pause();r=self.resume(p);r['external_execution_resumed']=True;r['resume_sha256']=digest({k:v for k,v in r.items() if k!='resume_sha256'})
        self.con.execute('UPDATE cognitive_plan_pauses SET resume_json=?',(json.dumps(r),))
        with self.assertRaises(ValueError):require_unpaused(self.con,'c')
    def test_clock_regression_denied(self):
        p=self.pause()
        with self.assertRaises(PermissionError):resume(self.con,self.c,self.review,p['pause_sha256'],NOW-timedelta(seconds=1))
        self.resume(p)
        with self.assertRaises(PermissionError):pause(self.con,self.c,self.review,NOW-timedelta(seconds=1))
    def test_tamper_fails_closed(self):
        self.pause();self.con.execute("UPDATE cognitive_plan_pauses SET pause_json='{}'")
        with self.assertRaises(ValueError):require_unpaused(self.con,"c")

    def test_resume_readback_failure_retains_pause(self):
        p=self.pause()
        self.con.execute("CREATE TRIGGER corrupt_resume AFTER UPDATE ON cognitive_plan_pauses BEGIN UPDATE cognitive_plan_pauses SET resume_json='{}'; END")
        with self.assertRaises(ValueError):self.resume(p)
        with self.assertRaises(PermissionError):require_unpaused(self.con,"c")
        self.assertIsNone(self.con.execute("SELECT resume_json FROM cognitive_plan_pauses").fetchone()[0])

    def test_duplicate_pause_does_not_return_stale_checkpoint(self):
        self.pause()
        self.state["uncertainties"].append({"step_id":"a"})
        with self.assertRaisesRegex(PermissionError,"checkpoint_changed"):self.pause()
        with self.assertRaises(PermissionError):require_unpaused(self.con,"c")
