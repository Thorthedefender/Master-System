import sqlite3
import json
from services.fabric.msc_goal_normalization import digest
import unittest
from datetime import timedelta
from services.fabric import msc_autonomy_attempts as a
from services.fabric import msc_autonomy_tasks as t
from services.fabric import msc_autonomy_dispatch_uncertainty as u
from tests import test_pr37_autonomy_review_leases as fixtures

class AttemptTests(unittest.TestCase):
    setUp=fixtures.LeaseTests.setUp
    claim=fixtures.LeaseTests.claim
    release=fixtures.LeaseTests.release
    transition=fixtures.LeaseTests.transition
    def start(self,r):
        return a.start(self.con,r["task"]["task_id"],r["lease"]["generation"],"review-one",r["token"],self.now,environ=self.e)
    def ack(self,r,start,reason="review_recorded",now=None):
        return a.acknowledge(self.con,r["task"]["task_id"],r["lease"]["generation"],"review-one",r["token"],
            start["receipt_sha256"],reason,now or self.now,environ=self.e)
    def test_replay_and_conflict(self):
        r=self.claim();p=self.start(r)
        self.assertEqual(self.start(r),p)
        with self.assertRaises(PermissionError):self.release(r)
        ack=self.ack(r,p)
        self.assertEqual(self.ack(r,p),ack)
        self.assertEqual(self.start(r),p)
        self.assertFalse(ack["external_effect_verified"])
        with self.assertRaises(PermissionError):self.ack(r,p,"abandoned_before_dispatch")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_autonomy_attempts").fetchone()[0],1)
        self.assertEqual(self.release(r)["state"],"QUEUED")
    def test_new_generation_new_attempt(self):
        r=self.claim();p=self.start(r);self.ack(r,p)
        q=self.release(r);n=self.claim(q)
        self.assertNotEqual(self.start(n)["attempt_id"],p["attempt_id"])
        with self.assertRaises(PermissionError):self.ack(r,p)
    def test_bad_start_pin_rejected(self):
        r=self.claim();p=self.start(r)
        with self.assertRaises(PermissionError):self.ack(r,{**p,"receipt_sha256":"0"*64})
    def test_expired_open_attempt_recovers_to_uncertainty(self):
        r=self.claim(seconds=1);p=self.start(r);task=r["task"]
        later=self.now+timedelta(seconds=1)
        with self.assertRaises(PermissionError):self.ack(r,p,now=later)
        held=a.recover(self.con,task["task_id"],task["revision"],task["task_sha256"],later,environ=self.e)
        self.assertEqual(held["state"],"HELD")
        self.assertEqual(a.load(self.con,p["attempt_id"])["ack"]["reason"],"lease_expired")
        self.assertFalse(u.load(self.con,task["task_id"])["retry_allowed"])
    def test_uncertain_ack_is_durable_after_expiry(self):
        r=self.claim(seconds=1);p=self.start(r);later=self.now+timedelta(seconds=1)
        ack=self.ack(r,p,"dispatch_uncertain",later)
        self.assertEqual(self.ack(r,p,"dispatch_uncertain",later),ack)
        self.assertEqual(a.load(self.con,p["attempt_id"])["ack"],ack)
        self.assertFalse(ack["execution_allowed"])
    def test_restart_persists_pending_attempt(self):
        r=self.claim();p=self.start(r);self.con.commit()
        with sqlite3.connect(self.path) as peer:
            self.assertEqual(a.load(peer,p["attempt_id"])["start"],p)
            with self.assertRaises(PermissionError):t.require_no_pending_attempt(peer,self.task["schedule_id"])
    def test_cancel_does_not_clear_pending_attempt(self):
        r=self.claim(seconds=1);p=self.start(r)
        task=self.transition("CANCELLED","operator_cancelled",r["task"])
        with self.assertRaises(PermissionError):t.require_no_pending_attempt(self.con,task["schedule_id"])
        later=self.now+timedelta(seconds=1)
        self.assertEqual(a.recover(self.con,task["task_id"],task["revision"],task["task_sha256"],later,environ=self.e)["state"],"CANCELLED")
        self.assertIsNotNone(u.load(self.con,task["task_id"]))
    def test_resealed_start_reservation_pin_denied(self):
        p=self.start(self.claim());p['task_revision']=1;p['receipt_sha256']=digest({k:v for k,v in p.items() if k!='receipt_sha256'})
        self.con.execute('UPDATE cognitive_autonomy_attempts SET receipt_json=?',(json.dumps(p),))
        with self.assertRaises(ValueError):a.load(self.con,p['attempt_id'])
    def test_ack_replay_clock_regression_denied(self):
        r=self.claim();p=self.start(r);self.ack(r,p,now=self.now+timedelta(seconds=1))
        with self.assertRaises(PermissionError):self.ack(r,p)
        with self.assertRaises(PermissionError):self.start(r)
    def test_corrupt_ack_detected(self):
        r=self.claim();p=self.start(r);self.ack(r,p)
        self.con.execute("UPDATE cognitive_autonomy_attempt_acks SET receipt_json='{}'")
        with self.assertRaises(ValueError):a.load(self.con,p["attempt_id"])
        with self.assertRaises(ValueError):self.release(r)

    def test_failed_uncertain_ack_rolls_back_hold_and_transition(self):
        r=self.claim();p=self.start(r)
        self.con.execute("CREATE TRIGGER reject_ack BEFORE INSERT ON cognitive_autonomy_attempt_acks BEGIN SELECT RAISE(ABORT,'fixture'); END")
        with self.assertRaises(sqlite3.IntegrityError):self.ack(r,p,"dispatch_uncertain")
        self.assertEqual(t.load(self.con,p["task_id"]),r["task"])
        self.assertIsNone(u.load(self.con,p["task_id"]))
        self.assertIsNone(a.load(self.con,p["attempt_id"])["ack"])

    def test_resealed_ack_after_reservation_end_denied(self):
        claim=self.claim();start=self.start(claim);ack=self.ack(claim,start)
        self.release(claim)
        ack["recorded_at"]=(self.now+timedelta(seconds=1)).isoformat()
        ack=a.seal({k:v for k,v in ack.items() if k!="receipt_sha256"})
        self.con.execute("UPDATE cognitive_autonomy_attempt_acks SET receipt_json=?",(json.dumps(ack),))
        with self.assertRaisesRegex(ValueError,"ack_after_reservation_end"):a.load(self.con,start["attempt_id"])

    def test_orphan_ack_cannot_become_unused_attempt_identity(self):
        r=self.claim();started=self.start(r);self.ack(r,started)
        self.con.execute("PRAGMA defer_foreign_keys=ON")
        self.con.execute("DELETE FROM cognitive_autonomy_attempts WHERE attempt_id=?",(started["attempt_id"],))
        with self.assertRaises(ValueError):a.load(self.con,started["attempt_id"])
