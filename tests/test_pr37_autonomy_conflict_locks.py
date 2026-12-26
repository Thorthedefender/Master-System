import sqlite3
import unittest
from services.fabric import msc_autonomy_conflict_locks as c
from services.fabric import msc_autonomy_tasks as t
from tests import test_pr37_autonomy_attempts as fixtures

class ConflictTests(unittest.TestCase):
    setUp=fixtures.AttemptTests.setUp
    claim=fixtures.AttemptTests.claim
    start=fixtures.AttemptTests.start
    ack=fixtures.AttemptTests.ack
    release=fixtures.AttemptTests.release
    transition=fixtures.AttemptTests.transition
    def test_scope_is_target_not_owner(self):
        self.assertEqual(c.key(self.task),c.key({**self.task,"owner":"other"}))
        self.assertNotEqual(c.key(self.task),c.key({**self.task,"project":"other"}))
        self.assertNotEqual(c.key(self.task),c.key({**self.task,"action":"inspect_feature_matrix"}))
    def test_claim_persists_exact_lock_and_blocks_same_target(self):
        l=self.claim();r=c.require_fenced(self.con,l["task"])
        self.assertEqual(r["reservation_task_sha256"],l["task"]["task_sha256"])
        with self.assertRaises(PermissionError):c.require_available(self.con,self.task)
        c.require_available(self.con,{**self.task,"action":"inspect_feature_matrix"})
    def test_release_and_new_generation(self):
        l=self.claim();old=c.load(self.con,self.task["task_id"])
        q=self.release(l);self.assertIsNone(c.load(self.con,q["task_id"]))
        new=self.claim(q);self.assertNotEqual(c.require_fenced(self.con,new["task"])["lock_sha256"],old["lock_sha256"])
    def test_uncertain_attempt_retains_lock(self):
        l=self.claim();p=self.start(l);self.ack(l,p,"dispatch_uncertain")
        self.assertIsNotNone(c.load(self.con,self.task["task_id"]))
        with self.assertRaises(PermissionError):c.require_available(self.con,self.task)
    def test_cancel_pending_retains_lock(self):
        l=self.claim();self.start(l);self.transition("CANCELLED","operator_cancelled",l["task"])
        self.assertIsNotNone(c.load(self.con,self.task["task_id"]))
    def test_missing_lock_does_not_allow_attempt_or_conflict(self):
        l=self.claim();self.con.execute("DELETE FROM cognitive_autonomy_conflict_locks")
        with self.assertRaises(PermissionError):self.start(l)
        with self.assertRaises(PermissionError):c.require_available(self.con,self.task)
    def test_restart_preserves_lock(self):
        l=self.claim();r=c.load(self.con,self.task["task_id"]);self.con.commit()
        with sqlite3.connect(self.path) as peer:
            self.assertEqual(c.load(peer,self.task["task_id"]),r)
    def test_rollback_removes_reservation_and_lock(self):
        self.con.commit();self.con.execute("BEGIN IMMEDIATE")
        self.claim();self.con.rollback();self.con.execute("BEGIN IMMEDIATE")
        self.assertEqual(t.load(self.con,self.task["task_id"]),self.task)
        self.assertIsNone(c.load(self.con,self.task["task_id"]))
    def test_same_target_next_nomination_waits_for_old_reservation_recovery(self):
        from datetime import timedelta
        from services.fabric import msc_autonomy_scheduler as s
        from services.fabric import msc_autonomy_review_leases as leases
        old=self.claim()["task"]
        self.now+=timedelta(seconds=60)
        pin=s.schedule_row(self.con,old["schedule_id"])[0]
        nom=s.nominate(self.con,old["schedule_id"],1,pin["schedule_sha256"],self.now,environ=self.e)
        new=t.materialize(self.con,nom,self.now)
        with self.assertRaises(PermissionError):self.claim(new)
        leases.recover(self.con,old["task_id"],old["revision"],old["task_sha256"],self.now,environ=self.e)
        self.assertIsNone(c.load(self.con,old["task_id"]))
        self.assertEqual(self.claim(new)["task"]["state"],"RESERVED")

    def test_resealed_historical_reservation_pin_denied(self):
        import json
        from services.fabric.msc_goal_normalization import digest
        l=self.claim();r=c.load(self.con,l["task"]["task_id"])
        r["reservation_task_sha256"]="0"*64
        r["lock_sha256"]=digest({k:v for k,v in r.items() if k!="lock_sha256"})
        self.con.execute("UPDATE cognitive_autonomy_conflict_locks SET receipt_json=?",(json.dumps(r),))
        with self.assertRaises(ValueError):c.load(self.con,l["task"]["task_id"])

    def test_retained_uncertainty_event_blocks_target_after_rows_deleted(self):
        from services.fabric import msc_autonomy_dispatch_uncertainty as u
        l=self.claim()
        u.report(self.con,l["task"]["task_id"],l["lease"]["generation"],"review-one",l["token"],"transport_timeout",self.now)
        self.con.execute("DELETE FROM cognitive_autonomy_dispatch_holds")
        self.con.execute("DELETE FROM cognitive_autonomy_conflict_locks")
        with self.assertRaises(PermissionError):c.require_available(self.con,self.task)

    def test_forged_settlement_cannot_release_live_lock(self):
        claim=self.claim();before=claim["task"];lock=c.load(self.con,before["task_id"])
        fake={**before,"revision":before["revision"]+1,"state":"QUEUED","reason":"reservation_released"}
        with self.assertRaisesRegex(ValueError,"settlement_transition_invalid"):
            c.settle(self.con,before,fake,"reservation_released")
        self.assertEqual(c.load(self.con,before["task_id"]),lock)
        self.assertEqual(t.load(self.con,before["task_id"]),before)
