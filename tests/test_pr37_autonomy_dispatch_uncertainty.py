import sqlite3
import json
from services.fabric.msc_goal_normalization import digest
import unittest
from datetime import timedelta
from services.fabric import msc_autonomy_dispatch_uncertainty as u
from services.fabric import msc_autonomy_tasks as t
from services.fabric import msc_autonomy_scheduler as s
from tests import test_pr37_autonomy_review_leases as fixtures

class UncertaintyTests(unittest.TestCase):
    setUp=fixtures.LeaseTests.setUp
    claim=fixtures.LeaseTests.claim
    release=fixtures.LeaseTests.release
    transition=fixtures.LeaseTests.transition
    def report(self,r,reason="transport_timeout",now=None,token=None):
        return u.report(self.con,r["task"]["task_id"],r["lease"]["generation"],"review-one",
                        r["token"] if token is None else token,reason,now or self.now)
    def test_hold_no_retry_and_idempotent_report(self):
        r=self.claim();receipt=self.report(r)
        p=t.load(self.con,r["task"]["task_id"])
        self.assertEqual(p["state"],"HELD");self.assertFalse(receipt["retry_allowed"])
        self.assertFalse(receipt["external_effect_verified"])
        self.assertEqual(self.report(r),receipt)
        with self.assertRaises(PermissionError):self.transition("QUEUED","review_revalidated",p)
        with self.assertRaises(PermissionError):self.release(r)
    def test_expired_token_can_report_not_execute(self):
        r=self.claim(seconds=1);later=self.now+timedelta(seconds=1)
        self.assertEqual(self.report(r,now=later)["phase"],"UNCERTAIN")
    def test_conflicting_report_and_bad_token_denied(self):
        r=self.claim()
        with self.assertRaises(PermissionError):self.report(r,token="0"*64)
        self.report(r)
        with self.assertRaises(PermissionError):self.report(r,"connection_lost")
    def test_late_report_after_local_cancel(self):
        r=self.claim()
        self.transition("CANCELLED","operator_cancelled",r["task"])
        receipt=self.report(r)
        self.assertEqual(receipt["held_task_state"],"CANCELLED")
        with self.assertRaises(PermissionError):t.require_no_dispatch_hold(self.con,self.task["schedule_id"])
    def test_new_nomination_cannot_materialize_while_held(self):
        r=self.claim();self.report(r)
        pin=s.schedule_row(self.con,self.task["schedule_id"])[0]
        now=self.now+timedelta(seconds=60)
        self.con.commit();self.con.execute("BEGIN IMMEDIATE")
        nom=s.nominate(self.con,self.task["schedule_id"],1,pin["schedule_sha256"],now,environ=self.e)
        with self.assertRaises(PermissionError):t.materialize(self.con,nom,now)
        self.con.rollback()
        self.assertEqual(s.schedule_row(self.con,self.task["schedule_id"])[0],pin)
    def test_restart_preserves_queue(self):
        r=self.claim();receipt=self.report(r);self.con.commit()
        with sqlite3.connect(self.path) as peer:
            peer.execute("BEGIN")
            self.assertEqual(u.inventory(peer)["holds"],[receipt])
    def test_corrupt_receipt_is_not_clearance(self):
        r=self.claim();self.report(r)
        self.con.execute("UPDATE cognitive_autonomy_dispatch_holds SET receipt_json='{}'")
        with self.assertRaises(ValueError):u.inventory(self.con)
        with self.assertRaises(PermissionError):t.require_no_dispatch_hold(self.con,self.task["schedule_id"])
    def test_resealed_hold_phase_or_generation_denied(self):
        original=self.report(self.claim())
        for change in ({'phase':'CLEARED'},{'generation':True},{'nomination_sha256':'0'*64}):
            r={**original,**change};r['receipt_sha256']=digest({k:v for k,v in r.items() if k!='receipt_sha256'})
            self.con.execute('UPDATE cognitive_autonomy_dispatch_holds SET receipt_json=?',(json.dumps(r),))
            with self.assertRaises(ValueError):u.load(self.con,self.task['task_id'])
    def test_report_replay_clock_regression_denied(self):
        r=self.claim();self.report(r,now=self.now+timedelta(seconds=1))
        with self.assertRaises(PermissionError):self.report(r)
    def test_task_event_fences_even_if_hold_row_removed(self):
        r=self.claim();self.report(r);p=t.load(self.con,r["task"]["task_id"])
        self.con.execute("DELETE FROM cognitive_autonomy_dispatch_holds")
        with self.assertRaises(PermissionError):t.require_no_dispatch_hold(self.con,self.task['schedule_id'])
        with self.assertRaises(PermissionError):self.transition("QUEUED","review_revalidated",p)

    def test_failed_hold_write_preserves_reservation(self):
        r=self.claim()
        self.con.execute("CREATE TRIGGER reject_hold BEFORE INSERT ON cognitive_autonomy_dispatch_holds BEGIN SELECT RAISE(ABORT,'fixture'); END")
        with self.assertRaises(sqlite3.IntegrityError):self.report(r)
        self.assertEqual(t.load(self.con,r["task"]["task_id"]),r["task"])
        self.assertIsNone(u.load(self.con,r["task"]["task_id"]))

    def test_resealed_historical_hold_hash_denied_after_cancellation(self):
        claim=self.claim();receipt=self.report(claim)
        held=t.load(self.con,claim["task"]["task_id"])
        self.transition("CANCELLED","operator_cancelled",held)
        self.assertEqual(u.load(self.con,held["task_id"]),receipt)
        receipt["observed_task_sha256"]="0"*64
        receipt["receipt_sha256"]=digest({k:v for k,v in receipt.items() if k!="receipt_sha256"})
        self.con.execute("UPDATE cognitive_autonomy_dispatch_holds SET receipt_json=?",(json.dumps(receipt),))
        with self.assertRaisesRegex(ValueError,"historical_binding_invalid"):u.load(self.con,held["task_id"])
