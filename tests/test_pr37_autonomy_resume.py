import hashlib
import json
import sqlite3
import unittest
from unittest.mock import patch
from datetime import timedelta
from services.fabric import msc_autonomy_resume as r
from services.fabric import msc_autonomy_pause as p
from tests import test_pr37_autonomy_emergency_stop as fixtures

TOKEN="fixture-resume-token-"+"x"*32
class ResumeTests(unittest.TestCase):
    setUp=fixtures.EmergencyStopTests.setUp
    claim=fixtures.EmergencyStopTests.claim
    start=fixtures.EmergencyStopTests.start
    ack=fixtures.EmergencyStopTests.ack
    release=fixtures.EmergencyStopTests.release
    transition=fixtures.EmergencyStopTests.transition
    grant=fixtures.EmergencyStopTests.grant
    engage=fixtures.EmergencyStopTests.engage
    def stop(self):
        g,env=self.grant();return self.engage(g,env)
    def resume_grant(self,preview):
        g={"grant_id":"resume-one","operator":"operator-one","token_sha256":hashlib.sha256(TOKEN.encode()).hexdigest(),
           "expected_revision":preview["control_revision"],"preview_sha256":preview["preview_sha256"],
           "expires_at":(self.now+timedelta(seconds=20)).isoformat()}
        return {**self.e,r.ENV:json.dumps([g])}
    def apply(self,pin,env,token=TOKEN,now=None):
        return r.resume(self.con,pin["control_revision"],pin["preview_sha256"],token,now or self.now,environ=env)
    def test_separate_grant_resumes_only_local_admission(self):
        self.stop();pin=r.preview(self.con,self.now,environ=self.e)
        self.assertTrue(pin["local_resume_ready"])
        result=self.apply(pin,self.resume_grant(pin))
        self.assertEqual(result["state"],"OPEN");self.assertFalse(result["execution_allowed"])
        self.assertFalse(result["native_worker_quiescence_verified"])
        self.assertEqual(self.claim()["task"]["state"],"RESERVED")
    def test_unresolved_attempt_blocks_even_valid_grant(self):
        l=self.claim();self.start(l);self.stop();pin=r.preview(self.con,self.now,environ=self.e)
        self.assertFalse(pin["local_resume_ready"])
        with self.assertRaises(PermissionError):self.apply(pin,self.resume_grant(pin))
        self.assertEqual(p.load(self.con)["state"],"EMERGENCY_STOPPED")
    def test_uncertainty_blocks_resume(self):
        l=self.claim();a=self.start(l);self.stop();self.ack(l,a,"dispatch_uncertain")
        pin=r.preview(self.con,self.now,environ=self.e)
        self.assertIn("unresolved_local_work",pin["blockers"])
        with self.assertRaises(PermissionError):self.apply(pin,self.resume_grant(pin))
    def test_stale_preview_after_task_change(self):
        self.stop();pin=r.preview(self.con,self.now,environ=self.e);env=self.resume_grant(pin)
        self.transition("CANCELLED","operator_cancelled")
        with self.assertRaises(PermissionError):self.apply(pin,env)
    def test_expired_revoked_or_wrong_grant(self):
        self.stop();pin=r.preview(self.con,self.now,environ=self.e);env=self.resume_grant(pin)
        with self.assertRaises(PermissionError):self.apply(pin,env,"z"*40)
        with self.assertRaises(PermissionError):self.apply(pin,self.e)
        with self.assertRaises(PermissionError):self.apply(pin,env,now=self.now+timedelta(seconds=20))
    def test_restart_and_second_stop_preserve_history(self):
        self.stop();pin=r.preview(self.con,self.now,environ=self.e)
        result=self.apply(pin,self.resume_grant(pin));self.con.commit()
        with sqlite3.connect(self.path) as peer:
            self.assertEqual(p.load(peer),result)
        self.con.execute("BEGIN IMMEDIATE")
        self.assertEqual(self.stop()["revision"],3)
        self.assertEqual(p.load(self.con)["state"],"EMERGENCY_STOPPED")
    def test_pause_resume_uses_same_authorization(self):
        p.pause(self.con,0,30,self.now);pin=r.preview(self.con,self.now,environ=self.e)
        self.assertTrue(pin["local_resume_ready"])
        self.assertEqual(self.apply(pin,self.resume_grant(pin))["state"],"OPEN")
    def test_failed_resume_postcondition_rolls_back_open(self):
        self.stop();pin=r.preview(self.con,self.now,environ=self.e);env=self.resume_grant(pin)
        original=p.load
        def fail_open(con):
            result=original(con)
            if result['state']=='OPEN':raise ValueError('postcondition failed')
            return result
        with patch.object(p,'load',side_effect=fail_open):
            with self.assertRaises(ValueError):self.apply(pin,env)
        self.assertEqual(p.load(self.con)['state'],'EMERGENCY_STOPPED')
        self.assertTrue(self.con.in_transaction)
    def test_resume_is_not_automatic_or_reusable(self):
        self.stop();pin=r.preview(self.con,self.now,environ=self.e);env=self.resume_grant(pin)
        self.apply(pin,env)
        with self.assertRaises(PermissionError):self.apply(pin,env)

    def test_native_resume_pins_review_run_inventory(self):
        from services.fabric import msc_autonomy_runs as runs
        self.stop()
        active={"active_count":1,"active_run_ids":["run"],"more_active_runs":False,"run_heads_sha256":"a"*64,"external_workers_stopped_verified":False}
        with patch.object(runs,"stop_inventory",return_value=active):
            pin=r.preview(self.con,self.now,environ=self.e,include_review_runs=True)
            self.assertFalse(pin["local_resume_ready"])
            self.assertIn("unresolved_local_work",pin["blockers"])
        closed={**active,"active_count":0,"active_run_ids":[],"run_heads_sha256":"b"*64}
        with patch.object(runs,"stop_inventory",return_value=closed):
            fresh=r.preview(self.con,self.now,environ=self.e,include_review_runs=True)
            self.assertTrue(fresh["local_resume_ready"])
            self.assertNotEqual(fresh["preview_sha256"],pin["preview_sha256"])
            with self.assertRaises(PermissionError):
                r.resume(self.con,pin["control_revision"],pin["preview_sha256"],TOKEN,self.now,environ=self.resume_grant(pin),include_review_runs=True)
            result=r.resume(self.con,fresh["control_revision"],fresh["preview_sha256"],TOKEN,self.now,environ=self.resume_grant(fresh),include_review_runs=True)
            self.assertEqual(result["state"],"OPEN")

    def test_installed_review_run_inventory_cannot_be_omitted(self):
        from services.fabric import msc_autonomy_runs as runs
        self.con.execute("CREATE TABLE cognitive_autonomy_runs(run_id TEXT PRIMARY KEY)")
        self.stop()
        active={"active_count":1,"active_run_ids":["run"],"more_active_runs":False,
                "run_heads_sha256":"a"*64,"external_workers_stopped_verified":False}
        with patch.object(runs,"stop_inventory",return_value=active):
            pin=r.preview(self.con,self.now,environ=self.e,include_review_runs=False)
            self.assertFalse(pin["local_resume_ready"])
            self.assertEqual(pin["review_run_inventory"],active)
            with self.assertRaises(PermissionError):self.apply(pin,self.resume_grant(pin))

    def test_native_row_factory_stop_resume_with_nonempty_task_evidence(self):
        self.con.row_factory=sqlite3.Row
        self.stop()
        pin=r.preview(self.con,self.now,environ=self.e)
        self.assertTrue(pin["local_resume_ready"])
        result=self.apply(pin,self.resume_grant(pin))
        self.assertEqual(result["state"],"OPEN")
        self.assertEqual(p.load(self.con),result)
