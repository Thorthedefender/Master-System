import sqlite3
import unittest
from datetime import timedelta
from services.fabric import msc_autonomy_task_expiry as e
from services.fabric import msc_autonomy_tasks as t
from services.fabric import msc_autonomy_attempts as a
from services.fabric import msc_autonomy_conflict_locks as c
from services.fabric import msc_autonomy_pause as p
from services.fabric.msc_plan_approval import expiry
from tests import test_pr37_autonomy_attempts as fixtures

class TaskExpiryTests(unittest.TestCase):
    setUp=fixtures.AttemptTests.setUp
    claim=fixtures.AttemptTests.claim
    start=fixtures.AttemptTests.start
    ack=fixtures.AttemptTests.ack
    release=fixtures.AttemptTests.release
    transition=fixtures.AttemptTests.transition
    def settle(self,task,now=None):
        return e.settle(self.con,task["task_id"],task["revision"],task["task_sha256"],now or self.now)
    def elapsed(self):
        self.now=expiry(self.task["expires_at"])
    def test_exact_deadline_fences_claim_and_explicit_expiry(self):
        with self.assertRaises(PermissionError):self.settle(self.task)
        self.elapsed()
        with self.assertRaises(PermissionError):self.claim()
        r=self.settle(self.task)
        self.assertEqual(r["task"]["state"],"EXPIRED")
        self.assertFalse(r["reopen_allowed"])
        self.assertEqual(self.settle(r["task"]),r)
    def test_expired_start_receipt_not_returned_as_new_start(self):
        l=self.claim();self.start(l);self.elapsed()
        with self.assertRaises(PermissionError):self.start(l)
    def test_expired_reserved_task_releases_clean_lock(self):
        l=self.claim();self.elapsed();r=self.settle(l["task"])
        self.assertFalse(r["reconciliation_required"])
        self.assertIsNone(c.load(self.con,self.task["task_id"]))
    def test_pending_attempt_expiry_retains_uncertainty(self):
        l=self.claim();attempt=self.start(l);self.elapsed()
        r=self.settle(l["task"])
        self.assertEqual(r["task"]["state"],"EXPIRED")
        self.assertTrue(r["reconciliation_required"])
        self.assertIsNotNone(r["hold_sha256"])
        self.assertEqual(a.load(self.con,attempt["attempt_id"])["ack"]["reason"],"lease_expired")
        self.assertIsNotNone(c.load(self.con,self.task["task_id"]))
        with self.assertRaises(PermissionError):t.require_no_dispatch_hold(self.con,self.task["schedule_id"])
    def test_stale_revision_does_not_expire_new_head(self):
        h=self.transition("HELD","review_hold");self.elapsed()
        with self.assertRaises(PermissionError):self.settle(self.task)
        self.assertEqual(self.settle(h)["task"]["state"],"EXPIRED")
    def test_sweep_operates_while_paused_and_never_reopens(self):
        p.pause(self.con,0,0,self.now);self.elapsed()
        r=e.sweep(self.con,self.now,limit=1)
        self.assertEqual(r["settled"][0]["task"]["state"],"EXPIRED")
        self.assertEqual(e.sweep(self.con,self.now)["settled"],[])
        self.assertFalse(r["automatic_replay"])
    def test_expiry_persists_restart(self):
        self.elapsed();r=self.settle(self.task);self.con.commit()
        with sqlite3.connect(self.path) as peer:
            self.assertEqual(t.load(peer,self.task["task_id"]),r["task"])
    def test_clock_regression_and_invalid_page(self):
        with self.assertRaises(PermissionError):e.require_live(self.task,self.now-timedelta(seconds=1))
        for kw in ({"limit":True},{"limit":33},{"after":"bad"}):
            with self.assertRaises(ValueError):e.sweep(self.con,self.now,**kw)
    def test_schedule_edit_cannot_extend_unmaterialized_nomination(self):
        import json
        from services.fabric import msc_autonomy_scheduler as s
        from tests.test_pr37_autonomy_scheduler import definition
        self.now=expiry(self.task["expires_at"])
        sid=self.task["schedule_id"]
        pin=s.schedule_row(self.con,sid)[0]
        nomination=s.nominate(self.con,sid,1,pin["schedule_sha256"],self.now,environ=self.e)
        revised={**self.e,s.ENV:json.dumps([definition(interval_seconds=120)])}
        s.reconcile(self.con,1,self.now,environ=revised)
        with self.assertRaises(PermissionError):t.materialize(self.con,nomination,self.now)

    def test_failed_pending_reconciliation_rolls_back_expiry(self):
        from unittest.mock import patch
        l=self.claim();self.start(l);self.elapsed()
        with patch.object(a,"recover",side_effect=ValueError("failed recovery")):
            with self.assertRaises(ValueError):self.settle(l["task"])
        self.assertEqual(t.load(self.con,self.task["task_id"]),l["task"])
        self.assertIsNotNone(c.load(self.con,self.task["task_id"]))
        self.assertTrue(self.con.in_transaction)

    def test_sweep_reconciles_previously_expired_pending_attempt(self):
        l=self.claim();attempt=self.start(l);self.elapsed()
        t.transition(self.con,l["task"]["task_id"],l["task"]["revision"],l["task"]["task_sha256"],"EXPIRED","schedule_window_expired",self.now)
        result=e.sweep(self.con,self.now)
        self.assertEqual(len(result["settled"]),1)
        self.assertEqual(a.load(self.con,attempt["attempt_id"])["ack"]["reason"],"lease_expired")

    def test_expiry_retains_uncertainty_even_after_hold_and_lock_deleted(self):
        from services.fabric import msc_autonomy_dispatch_uncertainty as u
        claim=self.claim()
        u.report(self.con,claim["task"]["task_id"],claim["lease"]["generation"],"review-one",claim["token"],"transport_timeout",self.now)
        self.con.execute("DELETE FROM cognitive_autonomy_dispatch_holds")
        self.con.execute("DELETE FROM cognitive_autonomy_conflict_locks")
        held=t.load(self.con,self.task["task_id"]);self.elapsed()
        result=self.settle(held)
        self.assertTrue(result["reconciliation_required"])
        self.assertEqual(result["retained_uncertainty_event_sha256"],[held["last_event_sha256"]])
        self.assertIsNone(result["hold_sha256"])
        self.assertFalse(result["external_effect_verified"])
