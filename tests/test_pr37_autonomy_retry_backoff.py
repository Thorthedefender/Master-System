import sqlite3
from unittest.mock import patch
import unittest
from datetime import timedelta
from services.fabric import msc_autonomy_retry_backoff as b
from services.fabric import msc_autonomy_tasks as t
from services.fabric import msc_autonomy_task_fairness as f
from services.fabric import msc_autonomy_scheduler as s
from services.fabric.msc_plan_approval import expiry
from tests import test_pr37_autonomy_retry_classification as fixtures

class BackoffTests(unittest.TestCase):
    setUp=fixtures.RetryClassificationTests.setUp
    claim=fixtures.RetryClassificationTests.claim
    start=fixtures.RetryClassificationTests.start
    ack=fixtures.RetryClassificationTests.ack
    release=fixtures.RetryClassificationTests.release
    report=fixtures.RetryClassificationTests.report
    transition=fixtures.RetryClassificationTests.transition
    def status(self):
        return b.inspect(self.con,self.task["schedule_id"],self.now)
    def failure(self,task=None):
        l=self.claim(task);p=self.start(l);self.report(l,p,"local_store_busy")
        return self.release(l)
    def advance(self):
        self.now=expiry(self.status()["not_before"])
    def test_equal_timestamp_violates_retained_backoff(self):
        rows=[{'attempt_id':'a','recorded_at':s.stamp(self.now)},{'attempt_id':'z','recorded_at':s.stamp(self.now)}]
        journal={'ordered_attempt_ids':['z','a'],'head_sha256':'head','remaining':2}
        with patch.object(t,'require_no_pending_attempt',return_value=rows),patch.object(b.budget,'validate',return_value=journal),patch("services.fabric.msc_autonomy_attempts.load",return_value={"start":{"recorded_at":s.stamp(self.now)}}):
            with self.assertRaisesRegex(ValueError,"started_before_backoff"):
                self.status()
    def test_retained_debit_order_sets_second_delay(self):
        q=self.failure();self.advance();self.failure(q)
        result=self.status()
        rows=t.require_no_pending_attempt(self.con,self.task["schedule_id"])
        journal=b.budget.validate(self.con,self.task["schedule_id"],rows,self.now)
        self.assertEqual(result["last_delay_seconds"],b.delay(self.task["schedule_id"],journal["ordered_attempt_ids"][-1],2))
    def test_initial_state_has_no_delay(self):
        r=self.status()
        self.assertTrue(r["local_review_eligible"]);self.assertIsNone(r["not_before"])
    def test_exclusive_backoff_and_exact_boundary(self):
        q=self.failure();r=self.status()
        self.assertFalse(r["local_review_eligible"]);self.assertFalse(r["automatic_retry"])
        self.assertIsNone(f.inspect(self.con,self.now,environ=self.e)["selected"])
        with self.assertRaises(PermissionError):self.claim(q)
        self.now=expiry(r["not_before"])-timedelta(microseconds=1)
        with self.assertRaises(PermissionError):self.claim(q)
        self.now+=timedelta(microseconds=1)
        self.assertEqual(self.claim(q)["task"]["state"],"RESERVED")
    def test_delay_bands_and_stable_jitter(self):
        sid="schedule-one"
        for n in range(1,5):
            ds=[b.delay(sid,str(i),n) for i in range(64)]
            self.assertTrue(all(min(30,4*2**(n-1))<=d<=30 for d in ds))
            self.assertEqual(ds,[b.delay(sid,str(i),n) for i in range(64)])
            if n<4:self.assertGreater(len(set(ds)),1)
        with self.assertRaises(ValueError):b.delay(sid,"a",True)
    def test_retained_failures_exhaust_budget(self):
        q=None
        for n in range(1,5):
            q=self.failure(q)
            r=self.status()
            self.assertEqual(r["transient_failure_count"],n)
            if n<4:self.advance()
        self.assertTrue(self.status()["budget_exhausted"])
        self.now+=timedelta(seconds=30)
        with self.assertRaises(PermissionError):b.require_admission(self.con,self.task["schedule_id"],self.now)
    def test_restart_and_backward_clock(self):
        self.failure();r=self.status();self.con.commit()
        with sqlite3.connect(self.path) as peer:
            peer.execute("BEGIN")
            self.assertEqual(b.inspect(peer,self.task["schedule_id"],self.now),r)
            with self.assertRaises(PermissionError):
                b.inspect(peer,self.task["schedule_id"],self.now-timedelta(seconds=1))
    def test_success_does_not_reset_history(self):
        q=self.failure();self.advance()
        l=self.claim(q);p=self.start(l);self.ack(l,p);self.release(l)
        self.assertEqual(self.status()["transient_failure_count"],1)
    def test_new_nomination_retains_schedule_backoff(self):
        # Record a failure shortly before the first task's window expires.
        self.now+=timedelta(seconds=59)
        self.failure();r=self.status()
        self.now+=timedelta(seconds=1)
        pin=s.schedule_row(self.con,self.task["schedule_id"])[0]
        self.con.commit();self.con.execute("BEGIN IMMEDIATE")
        nom=s.nominate(self.con,self.task["schedule_id"],1,pin["schedule_sha256"],self.now,environ=self.e)
        with self.assertRaises(PermissionError):t.materialize(self.con,nom,self.now)
        self.con.rollback();self.con.execute("BEGIN IMMEDIATE")
        self.now=expiry(r["not_before"])
        nom=s.nominate(self.con,self.task["schedule_id"],1,pin["schedule_sha256"],self.now,environ=self.e)
        q=t.materialize(self.con,nom,self.now)
        self.assertNotEqual(q["task_id"],self.task["task_id"])
        self.assertEqual(self.status()["transient_failure_count"],1)

    def test_native_due_inventory_excludes_backoff_until_boundary(self):
        from services.fabric import msc_autonomy_due_inventory as due
        self.con.execute(due.DDL)
        self.now+=timedelta(seconds=59)
        self.failure();timing=self.status()
        self.now+=timedelta(seconds=1)
        p=due.page(self.con,0,self.now,environ=self.e,check_retry=True)
        self.assertEqual(p["items"],[])
        self.now=expiry(timing["not_before"])
        p=due.page(self.con,1,self.now,environ=self.e,check_retry=True)
        self.assertEqual(p["items"][0]["schedule_id"],self.task["schedule_id"])
        self.assertTrue(p["items"][0]["retry_timing"]["local_review_eligible"])

    def test_next_nomination_boundary_respects_due_and_backoff(self):
        self.now+=timedelta(seconds=59)
        self.failure()
        result=self.status()
        self.assertEqual(result["earliest_next_nomination_at"],result["not_before"])
        self.assertFalse(result["automatic_retry"])
        self.assertFalse(result["execution_allowed"])
