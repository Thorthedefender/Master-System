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
