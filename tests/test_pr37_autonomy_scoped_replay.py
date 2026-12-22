import hashlib
from services.fabric.msc_goal_normalization import digest
import json
import sqlite3
import unittest
from datetime import timedelta
from services.fabric import msc_autonomy_scoped_replay as r
from services.fabric import msc_autonomy_tasks as t
from services.fabric import msc_autonomy_retry_backoff as b
from tests import test_pr37_autonomy_dead_letters as fixtures

TOKEN="fixture-replay-token-"+"x"*32
class ScopedReplayTests(unittest.TestCase):
    setUp=fixtures.DeadLetterTests.setUp
    transition=fixtures.DeadLetterTests.transition
    def grant(self,p):
        g={"grant_id":"replay-one","operator":"operator-one","task_id":p["task_id"],
           "preview_sha256":p["preview_sha256"],"idempotency_key":"request-one",
           "token_sha256":hashlib.sha256(TOKEN.encode()).hexdigest(),
           "expires_at":(self.now+timedelta(seconds=20)).isoformat()}
        return {**self.e,r.ENV:json.dumps([g])}
    def stopped(self):
        task=self.transition("CANCELLED","operator_cancelled")
        return task,r.preview(self.con,task["task_id"],self.now,environ=self.e)
    def request(self,p,e,token=TOKEN,key="request-one",now=None):
        return r.request(self.con,p["task_id"],p["preview_sha256"],key,token,now or self.now,environ=e)
    def test_healthy_task_rejected(self):
        with self.assertRaises(PermissionError):r.preview(self.con,self.task["task_id"],self.now,environ=self.e)
    def test_exact_grant_and_idempotent_receipt(self):
        task,p=self.stopped();e=self.grant(p)
        a=self.request(p,e);self.assertEqual(self.request(p,e),a)
        self.assertFalse(a["execution_allowed"]);self.assertFalse(a["reopen_allowed"])
        self.assertEqual(t.load(self.con,task["task_id"]),task)
        self.assertEqual(b.inspect(self.con,task["schedule_id"],self.now)["remaining_failure_budget"],4)
        self.assertNotIn(TOKEN,str(a))
    def test_wrong_token_key_or_pin_denied(self):
        task,p=self.stopped();e=self.grant(p)
        for pin,token,key in ((p,"z"*40,"request-one"),(p,TOKEN,"other"),({**p,"preview_sha256":"0"*64},TOKEN,"request-one")):
            with self.assertRaises(PermissionError):self.request(pin,e,token,key)
    def test_expiry_and_revocation_deny_even_replay(self):
        task,p=self.stopped();e=self.grant(p);self.request(p,e)
        with self.assertRaises(PermissionError):self.request(p,e,now=self.now+timedelta(seconds=20))
        with self.assertRaises(PermissionError):self.request(p,self.e)
        with self.assertRaises(PermissionError):self.request(p,{r.ENV:e[r.ENV]})
    def test_state_change_invalidates_preview(self):
        task=self.transition("HELD","review_hold")
        p=r.preview(self.con,task["task_id"],self.now,environ=self.e);e=self.grant(p)
        self.transition("CANCELLED","operator_cancelled",task)
        with self.assertRaises(PermissionError):self.request(p,e)
    def test_restart_retains_receipt(self):
        task,p=self.stopped();e=self.grant(p);saved=self.request(p,e);self.con.commit()
        with sqlite3.connect(self.path) as peer:
            peer.execute("BEGIN IMMEDIATE")
            self.assertEqual(r.request(peer,p["task_id"],p["preview_sha256"],"request-one",TOKEN,self.now,environ=e),saved)
    def test_resealed_receipt_operator_status_or_extra_claim_denied(self):
        task,p=self.stopped();e=self.grant(p);original=self.request(p,e)
        for change in ({'operator':'other'},{'status':'EXECUTED'},{'dispatch_performed':True},{'grant_id':'other'}):
            saved={**original,**change};saved['receipt_sha256']=digest({k:v for k,v in saved.items() if k!='receipt_sha256'})
            self.con.execute('UPDATE cognitive_autonomy_replay_reviews SET receipt_json=?',(json.dumps(saved),))
            with self.assertRaises(PermissionError):self.request(p,e)
    def test_duplicate_request_key_policy_denied(self):
        task,p=self.stopped();e=self.grant(p);rows=json.loads(e[r.ENV]);rows.append({**rows[0],'grant_id':'replay-two','token_sha256':'0'*64})
        with self.assertRaises(PermissionError):self.request(p,{**e,r.ENV:json.dumps(rows)})
    def test_corruption_denies_replay(self):
        task,p=self.stopped();e=self.grant(p);self.request(p,e)
        self.con.execute("UPDATE cognitive_autonomy_replay_reviews SET receipt_json='{}'")
        with self.assertRaises(PermissionError):self.request(p,e)

    def test_corrupt_insert_rolls_back_review_without_consuming_grant(self):
        task,p=self.stopped();e=self.grant(p)
        self.con.execute("CREATE TRIGGER corrupt_replay AFTER INSERT ON cognitive_autonomy_replay_reviews BEGIN UPDATE cognitive_autonomy_replay_reviews SET receipt_json='{}'; END")
        with self.assertRaises(ValueError):self.request(p,e)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_autonomy_replay_reviews").fetchone()[0],0)
        self.assertEqual(t.load(self.con,task["task_id"]),task)
        self.con.execute("DROP TRIGGER corrupt_replay")
        self.assertEqual(self.request(p,e)["status"],"REVIEW_RECORDED")

    def test_stop_resume_epoch_invalidates_prior_replay_grant(self):
        from services.fabric import msc_autonomy_pause as pause, msc_autonomy_resume as resume
        from tests.test_pr37_autonomy_resume import ResumeTests,TOKEN as RESUME_TOKEN
        task,old=self.stopped();grant=self.grant(old)
        pause.pause(self.con,0,0,self.now)
        ready=resume.preview(self.con,self.now,environ=self.e)
        resume.resume(self.con,ready["control_revision"],ready["preview_sha256"],RESUME_TOKEN,self.now,
            environ=ResumeTests.resume_grant(self,ready))
        fresh=r.preview(self.con,task["task_id"],self.now,environ=self.e)
        self.assertNotEqual(old["preview_sha256"],fresh["preview_sha256"])
        with self.assertRaisesRegex(PermissionError,"preview_changed"):self.request(old,grant)
        self.assertEqual(self.request(fresh,self.grant(fresh))["status"],"REVIEW_RECORDED")
