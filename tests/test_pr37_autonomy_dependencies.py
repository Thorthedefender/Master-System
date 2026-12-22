import json
import sqlite3
import unittest
from unittest.mock import patch
from datetime import timedelta
from services.fabric import msc_autonomy_dependencies as d
from services.fabric import msc_autonomy_tasks as t
from services.fabric import msc_autonomy_scheduler as s
from services.fabric import msc_autonomy_task_fairness as f
from tests import test_pr37_autonomy_attempts as fixtures
from tests.test_pr37_autonomy_scheduler import definition
from tests.test_pr37_autonomy_modes import NOW,env,change

class DependencyTests(unittest.TestCase):
    claim=fixtures.AttemptTests.claim
    start=fixtures.AttemptTests.start
    ack=fixtures.AttemptTests.ack
    release=fixtures.AttemptTests.release
    transition=fixtures.AttemptTests.transition
    def setUp(self):
        fixtures.AttemptTests.setUp(self)
        # The lease fixture commits the original task. Build a separate
        # second schedule with the same owner and a later nomination.
        self.e={**self.e,s.ENV:json.dumps([definition(),definition(schedule_id="schedule-two",action="inspect_component_contracts")])}
        s.reconcile(self.con,1,self.now,environ=self.e)
        self.now+=timedelta(seconds=60)
        # Original task is expired and config-stale; nominate a fresh parent.
        pin=s.schedule_row(self.con,"schedule-one")[0]
        self.parent=t.materialize(self.con,s.nominate(self.con,"schedule-one",2,pin["schedule_sha256"],self.now,environ=self.e),self.now)
        self.now+=timedelta(seconds=1)
        pin=s.schedule_row(self.con,"schedule-two")[0]
        self.child=t.materialize(self.con,s.nominate(self.con,"schedule-two",2,pin["schedule_sha256"],self.now,environ=self.e),self.now)
    def declare(self,kind="LOCAL_REVIEW_RECORDED"):
        p=self.child
        return d.declare(self.con,p["task_id"],p["revision"],p["task_sha256"],
            [{"parent_task_id":self.parent["task_id"],"required_outcome":kind}],self.now,environ=self.e)["task"]
    def ready(self,p):
        return d.inspect(self.con,p,self.now)
    def complete_parent(self):
        l=self.claim(self.parent);p=self.start(l);self.ack(l,p)
        q=self.release(l)
        # Keep the older reviewed parent out of the owner-fair queue.
        return self.transition("HELD","review_hold",q)
    def test_child_held_until_local_ack(self):
        child=self.declare()
        self.assertEqual(child["state"],"HELD")
        self.assertFalse(self.ready(child)["all_satisfied"])
        with self.assertRaises(PermissionError):self.transition("QUEUED","review_revalidated",child)
        self.complete_parent()
        self.assertTrue(self.ready(child)["all_satisfied"])
        q=self.transition("QUEUED","review_revalidated",child)
        self.assertEqual(self.claim(q)["task"]["state"],"RESERVED")
    def test_actual_outcome_never_inferred_from_local_ack(self):
        child=self.declare("VERIFIED_OUTCOME")
        self.complete_parent()
        self.assertEqual(self.ready(child)["prerequisites"][0]["status"],"INDEPENDENT_VERIFIER_UNAVAILABLE")
        with self.assertRaises(PermissionError):self.transition("QUEUED","review_revalidated",child)
    def test_parent_cancel_blocks_revalidated_child(self):
        child=self.declare();parent=self.complete_parent()
        q=self.transition("QUEUED","review_revalidated",child)
        self.transition("CANCELLED","operator_cancelled",parent)
        self.assertFalse(self.ready(q)["all_satisfied"])
        self.assertIsNone(f.inspect(self.con,self.now,environ=self.e)["selected"])
    def test_parent_cancel_after_claim_blocks_start(self):
        child=self.declare();parent=self.complete_parent()
        q=self.transition("QUEUED","review_revalidated",child);l=self.claim(q)
        self.transition("CANCELLED","operator_cancelled",parent)
        with self.assertRaises(PermissionError):self.start(l)
    def test_self_or_future_parent_denied(self):
        with self.assertRaises(PermissionError):d.declare(self.con,self.child["task_id"],1,self.child["task_sha256"],
            [{"parent_task_id":self.child["task_id"],"required_outcome":"LOCAL_REVIEW_RECORDED"}],self.now,environ=self.e)
        with self.assertRaises(PermissionError):d.declare(self.con,self.parent["task_id"],1,self.parent["task_sha256"],
            [{"parent_task_id":self.child["task_id"],"required_outcome":"LOCAL_REVIEW_RECORDED"}],self.now,environ=self.e)
    def test_missing_manifest_is_not_clearance(self):
        child=self.declare()
        self.con.execute("DELETE FROM cognitive_autonomy_dependencies WHERE child_task_id=?",(child["task_id"],))
        with self.assertRaises(ValueError):self.transition("QUEUED","review_revalidated",child)
    def test_restart_retains_manifest(self):
        child=self.declare();saved=self.ready(child);self.con.commit()
        with sqlite3.connect(self.path) as peer:
            peer.execute("BEGIN")
            self.assertEqual(d.inspect(peer,t.load(peer,child["task_id"]),self.now),saved)
    def test_failed_transition_rolls_back_manifest(self):
        with patch.object(t,'transition',side_effect=ValueError('transition failed')):
            with self.assertRaises(ValueError):self.declare()
        self.assertIsNone(d.load(self.con,self.child))
        self.assertEqual(t.load(self.con,self.child['task_id']),self.child)
    def test_stale_child_cannot_bypass_manifest(self):
        self.declare()
        with self.assertRaises(PermissionError):self.ready(self.child)
    def test_duplicate_parent_denied(self):
        spec={"parent_task_id":self.parent["task_id"],"required_outcome":"LOCAL_REVIEW_RECORDED"}
        with self.assertRaises(ValueError):d.declare(self.con,self.child["task_id"],1,self.child["task_sha256"],[spec,spec],self.now,environ=self.e)

    def test_progress_only_requeues_after_local_prerequisite(self):
        child=self.declare()
        first=d.progress(self.con,self.now,environ=self.e)
        self.assertEqual(first["progressed"],[])
        self.assertEqual(first["held"][0]["task_id"],child["task_id"])
        self.complete_parent()
        second=d.progress(self.con,self.now,environ=self.e)
        self.assertEqual(second["progressed"][0]["task_id"],child["task_id"])
        self.assertEqual(t.load(self.con,child["task_id"])["state"],"QUEUED")
        self.assertFalse(second["worker_claimed"])
        self.assertEqual(d.progress(self.con,self.now,environ=self.e)["progressed"],[])

    def test_progress_never_substitutes_local_ack_for_verified_outcome(self):
        child=self.declare("VERIFIED_OUTCOME")
        self.complete_parent()
        result=d.progress(self.con,self.now,environ=self.e)
        self.assertEqual(result["progressed"],[])
        self.assertEqual(t.load(self.con,child["task_id"]),child)

    def test_missing_older_ack_blocks_latest_parent_review(self):
        child=self.declare()
        first=self.claim(self.parent);start=self.start(first);self.ack(first,start)
        queued=self.release(first)
        second=self.claim(queued);latest=self.start(second);self.ack(second,latest)
        self.release(second)
        self.assertTrue(self.ready(child)["all_satisfied"])
        self.con.execute("DELETE FROM cognitive_autonomy_attempt_acks WHERE attempt_id=?",(start["attempt_id"],))
        result=self.ready(child)
        self.assertFalse(result["all_satisfied"])
        self.assertEqual(result["prerequisites"][0]["status"],"PARENT_EFFECT_UNCERTAIN")
