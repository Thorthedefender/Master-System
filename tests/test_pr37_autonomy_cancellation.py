import sqlite3
import json
from services.fabric.msc_goal_normalization import digest
import unittest
from datetime import timedelta
from services.fabric import msc_autonomy_cancellation as c
from services.fabric import msc_autonomy_tasks as t
from services.fabric import msc_autonomy_attempts as a
from services.fabric import msc_autonomy_dispatch_uncertainty as u
from tests import test_pr37_autonomy_attempts as fixtures

class CancellationTests(unittest.TestCase):
    setUp=fixtures.AttemptTests.setUp
    transition=fixtures.AttemptTests.transition
    claim=fixtures.AttemptTests.claim
    start=fixtures.AttemptTests.start
    ack=fixtures.AttemptTests.ack
    release=fixtures.AttemptTests.release
    def cancel(self,p=None):
        return self.transition("CANCELLED","operator_cancelled",p)
    def test_cancel_before_claim_fences_future_work(self):
        task=self.cancel()
        s=c.status(self.con,task["task_id"])
        self.assertFalse(s["future_work_allowed"]);self.assertFalse(s["external_worker_stopped"])
        self.assertFalse(s["reconciliation_required"])
        with self.assertRaises(PermissionError):self.claim(task)
        with self.assertRaises(PermissionError):self.transition("QUEUED","review_revalidated",task)
    def test_cancel_after_claim_before_attempt(self):
        l=self.claim();task=self.cancel(l["task"])
        with self.assertRaises(PermissionError):self.start(l)
        with self.assertRaises(PermissionError):self.release(l)
        self.assertFalse(c.status(self.con,task["task_id"])["reconciliation_required"])
    def test_cancel_after_attempt_preserves_unresolved(self):
        l=self.claim();p=self.start(l);task=self.cancel(l["task"])
        s=c.status(self.con,task["task_id"])
        self.assertEqual(s["unresolved_attempt_ids"],[p["attempt_id"]])
        self.assertTrue(s["reconciliation_required"])
        with self.assertRaises(PermissionError):self.start(l)
        with self.assertRaises(PermissionError):self.ack(l,p)
        with self.assertRaises(PermissionError):t.require_no_pending_attempt(self.con,task["schedule_id"])
    def test_late_uncertain_ack_preserves_terminal_and_hold(self):
        l=self.claim();p=self.start(l);task=self.cancel(l["task"])
        self.ack(l,p,"dispatch_uncertain")
        s=c.status(self.con,task["task_id"])
        self.assertEqual(s["unresolved_attempt_ids"],[])
        self.assertTrue(s["reconciliation_required"])
        self.assertEqual(t.load(self.con,task["task_id"]),task)
        self.assertIsNotNone(u.load(self.con,task["task_id"]))
    def test_restart_persists_fence(self):
        task=self.cancel();s=c.status(self.con,task["task_id"]);self.con.commit()
        with sqlite3.connect(self.path) as peer:
            peer.execute("BEGIN")
            self.assertEqual(c.status(peer,task["task_id"]),s)
    def test_rollback_is_atomic(self):
        self.con.commit();self.con.execute("BEGIN IMMEDIATE")
        self.cancel();self.con.rollback();self.con.execute("BEGIN IMMEDIATE")
        self.assertEqual(t.load(self.con,self.task["task_id"]),self.task)
        self.assertIsNone(c.load(self.con,self.task["task_id"]))
    def test_corrupted_fence_cannot_restore_work(self):
        task=self.cancel()
        self.con.execute("UPDATE cognitive_autonomy_cancellations SET receipt_json='{}'")
        with self.assertRaises(ValueError):c.status(self.con,task["task_id"])
        with self.assertRaises(PermissionError):self.claim(task)
    def test_legacy_cancelled_state_remains_fenced(self):
        task=self.cancel();self.con.execute("DELETE FROM cognitive_autonomy_cancellations")
        self.assertTrue(c.status(self.con,task["task_id"])["legacy_cancellation"])
        with self.assertRaises(PermissionError):self.claim(task)
    def test_resealed_snapshot_flags_and_duplicate_attempts_denied(self):
        l=self.claim();self.start(l);task=self.cancel(l['task']);original=c.load(self.con,task['task_id'])
        for change in ({'reconciliation_required_at_cancellation':False},{'pending_at_cancellation':original['pending_at_cancellation']*2},{'task_revision':True}):
            r={**original,**change};r['receipt_sha256']=digest({k:v for k,v in r.items() if k!='receipt_sha256'})
            self.con.execute('UPDATE cognitive_autonomy_cancellations SET receipt_json=?',(json.dumps(r),))
            with self.assertRaises(ValueError):c.status(self.con,task['task_id'])
    def test_missing_cancelled_attempt_evidence_blocks_schedule(self):
        l=self.claim();p=self.start(l);task=self.cancel(l["task"])
        self.con.execute("DELETE FROM cognitive_autonomy_attempts WHERE attempt_id=?",(p["attempt_id"],))
        with self.assertRaises(ValueError):t.require_no_pending_attempt(self.con,task["schedule_id"])

    def test_resealed_previous_task_pin_denied(self):
        l=self.claim();task=self.cancel(l["task"])
        self.assertEqual(t.at_revision(self.con,task["task_id"],l["task"]["revision"]),l["task"])
        r=c.load(self.con,task["task_id"]);r["previous_task_sha256"]="0"*64
        r["receipt_sha256"]=digest({k:v for k,v in r.items() if k!="receipt_sha256"})
        self.con.execute("UPDATE cognitive_autonomy_cancellations SET receipt_json=?",(json.dumps(r),))
        with self.assertRaises(ValueError):c.status(self.con,task["task_id"])

    def test_omitted_earlier_pending_attempt_denied(self):
        l=self.claim();self.start(l)
        self.now+=timedelta(seconds=1)
        task=self.cancel(l["task"])
        r=c.load(self.con,task["task_id"]);r["pending_at_cancellation"]=[]
        r["reconciliation_required_at_cancellation"]=False
        r["receipt_sha256"]=digest({k:v for k,v in r.items() if k!="receipt_sha256"})
        self.con.execute("UPDATE cognitive_autonomy_cancellations SET receipt_json=?",(json.dumps(r),))
        with self.assertRaises(ValueError):c.status(self.con,task["task_id"])

    def test_equal_time_pending_attempt_cannot_be_omitted(self):
        lease=self.claim();self.start(lease);task=self.cancel(lease["task"])
        receipt=c.load(self.con,task["task_id"])
        receipt["pending_at_cancellation"]=[]
        receipt["reconciliation_required_at_cancellation"]=False
        receipt["receipt_sha256"]=digest({k:v for k,v in receipt.items() if k!="receipt_sha256"})
        self.con.execute("UPDATE cognitive_autonomy_cancellations SET receipt_json=?",(json.dumps(receipt),))
        with self.assertRaisesRegex(ValueError,"pending_evidence_omitted"):c.status(self.con,task["task_id"])

    def test_legacy_cancellation_missing_receipt_holds_reconciliation(self):
        task=self.transition("CANCELLED","operator_cancelled")
        self.con.execute("DELETE FROM cognitive_autonomy_cancellations")
        self.assertTrue(c.status(self.con,task["task_id"])["reconciliation_required"])
