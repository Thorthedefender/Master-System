import sqlite3
import json
from services.fabric.msc_goal_normalization import digest
from datetime import timedelta
from services.fabric import msc_autonomy_review_leases as l
from services.fabric import msc_autonomy_tasks as t
import unittest

RESOURCE_SAMPLE={"cpu_capacity_milli":4000,"cpu_load_milli":100,"memory_available_bytes":2**30,"disk_free_bytes":2**30}
from tests import test_pr37_autonomy_tasks as fixtures

class LeaseTests(unittest.TestCase):
    def setUp(self):
        fixtures.TaskTests.setUp(self)
        self.con.commit()
        self.con.executescript(l.DDL)
        self.con.execute("BEGIN IMMEDIATE")
    transition=fixtures.TaskTests.transition
    def claim(self,task=None,seconds=30):
        p=task or self.task
        return l.claim(self.con,p["task_id"],p["revision"],p["task_sha256"],"review-one",seconds,self.now,environ=self.e,resource_sample=RESOURCE_SAMPLE)
    def release(self,r,now=None,token=None):
        return l.release(self.con,r["task"]["task_id"],r["lease"]["generation"],"review-one",
            r["token"] if token is None else token,now or self.now,environ=self.e)
    def test_exclusive_claim_and_no_native_authority(self):
        r=self.claim()
        self.assertFalse(r["execution_allowed"])
        self.assertFalse(r["task"]["native_worker_claimed"])
        with self.assertRaises(PermissionError):self.claim()
        self.assertNotIn(r["token"],str(l.load(self.con,self.task["task_id"])))
    def test_token_and_generation_fence(self):
        r=self.claim()
        with self.assertRaises(PermissionError):self.release(r,token="0"*64)
        q=self.release(r);n=self.claim(q)
        self.assertEqual(n["lease"]["generation"],2)
        with self.assertRaises(PermissionError):self.release(r)
    def test_expiry_and_explicit_recovery(self):
        r=self.claim(seconds=1);p=r["task"]
        with self.assertRaises(PermissionError):
            l.recover(self.con,p["task_id"],p["revision"],p["task_sha256"],self.now,environ=self.e)
        later=self.now+timedelta(seconds=1)
        with self.assertRaises(PermissionError):self.release(r,later)
        held=l.recover(self.con,p["task_id"],p["revision"],p["task_sha256"],later,environ=self.e)
        self.assertEqual(held["state"],"HELD")
    def test_peer_sees_persisted_claim(self):
        r=self.claim();self.con.commit()
        with sqlite3.connect(self.path) as peer:
            peer.execute("BEGIN IMMEDIATE")
            with self.assertRaises(PermissionError):
                l.claim(peer,self.task["task_id"],self.task["revision"],self.task["task_sha256"],"review-two",30,self.now,environ=self.e,resource_sample=RESOURCE_SAMPLE)
            self.assertEqual(l.load(peer,self.task["task_id"]),r["lease"])
    def test_cancel_fences_old_token(self):
        r=self.claim()
        self.transition("CANCELLED","operator_cancelled",r["task"])
        with self.assertRaises(PermissionError):self.release(r)
    def test_resealed_lease_window_or_event_pin_denied(self):
        original=self.claim()['lease']
        for change in ({'expires_at':(self.now+timedelta(seconds=31)).isoformat()},{'task_revision':1},{'generation':True}):
            r={**original,**change};r['lease_sha256']=digest({k:v for k,v in r.items() if k!='lease_sha256'})
            self.con.execute('UPDATE cognitive_autonomy_review_leases SET receipt_json=?',(json.dumps(r),))
            with self.assertRaises(ValueError):l.load(self.con,self.task['task_id'])
    def test_legacy_reservation_recovery(self):
        p=self.transition("RESERVED","review_reservation")
        self.assertEqual(l.recover(self.con,p["task_id"],p["revision"],p["task_sha256"],self.now,environ=self.e)["state"],"HELD")

    def test_failed_lease_write_rolls_back_reservation(self):
        self.con.execute("CREATE TRIGGER reject_lease BEFORE INSERT ON cognitive_autonomy_review_leases BEGIN SELECT RAISE(ABORT,'fixture'); END")
        with self.assertRaises(sqlite3.IntegrityError):self.claim()
        self.assertEqual(t.load(self.con,self.task["task_id"]),self.task)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_autonomy_conflict_locks").fetchone()[0],0)

    def test_deleted_lease_cannot_reset_generation(self):
        first=self.claim()
        queued=self.release(first)
        self.con.execute("DELETE FROM cognitive_autonomy_review_leases")
        with self.assertRaises(PermissionError):self.claim(queued)
        self.assertEqual(t.load(self.con,queued["task_id"]),queued)

    def test_resealed_generation_cannot_skip_reservation_history(self):
        receipt=self.claim()["lease"]
        receipt["generation"]=2
        receipt["lease_sha256"]=digest({k:v for k,v in receipt.items() if k!="lease_sha256"})
        self.con.execute("UPDATE cognitive_autonomy_review_leases SET generation=2,receipt_json=?",(json.dumps(receipt),))
        with self.assertRaisesRegex(ValueError,"generation_history_invalid"):l.load(self.con,self.task["task_id"])

    def test_direct_lease_recovery_requires_attempt_reconciliation(self):
        from services.fabric import msc_autonomy_attempts as attempts
        claim=self.claim(seconds=1);task=claim["task"]
        attempts.start(self.con,task["task_id"],1,"review-one",claim["token"],self.now,environ=self.e)
        later=self.now+timedelta(seconds=1)
        with self.assertRaisesRegex(PermissionError,"attempt_recovery_required"):
            l.recover(self.con,task["task_id"],task["revision"],task["task_sha256"],later,environ=self.e)
        self.assertEqual(attempts.recover(self.con,task["task_id"],task["revision"],task["task_sha256"],later,environ=self.e)["state"],"HELD")
