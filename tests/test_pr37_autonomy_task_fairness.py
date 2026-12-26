import json
from datetime import timedelta
from services.fabric import msc_autonomy_task_fairness as f
from services.fabric import msc_autonomy_tasks as t
from services.fabric import msc_autonomy_scheduler as s
import unittest
from tests import test_pr37_autonomy_tasks as fixtures
from tests.test_pr37_autonomy_scheduler import definition
from tests.test_pr37_autonomy_modes import NOW,env,change

class FairnessTests(unittest.TestCase):
    setUp=fixtures.TaskTests.setUp
    transition=fixtures.TaskTests.transition
    def reserve(self,task=None):
        p=task or self.task
        return f.reserve(self.con,p["task_id"],p["revision"],p["task_sha256"],self.now,environ=self.e)
    def test_fair_selection_and_capacity(self):
        self.assertEqual(f.inspect(self.con,self.now,environ=self.e)["selected"],self.task)
        self.reserve()
        result=f.inspect(self.con,self.now,environ=self.e)
        self.assertEqual(result["reserved_count"],1)
        self.assertIsNone(result["selected"])
    def test_stale_pin_and_revoked_policy(self):
        with self.assertRaises(PermissionError):f.reserve(self.con,self.task["task_id"],99,self.task["task_sha256"],self.now,environ=self.e)
        self.assertIsNone(f.inspect(self.con,self.now,environ={})["selected"])
    def test_expired_task_not_eligible(self):
        self.assertIsNone(f.inspect(self.con,self.now+timedelta(seconds=60),environ=self.e)["selected"])
    def test_rollback_keeps_selection(self):
        self.con.commit();self.con.execute("BEGIN IMMEDIATE")
        self.reserve();self.con.rollback();self.con.execute("BEGIN IMMEDIATE")
        self.assertEqual(f.inspect(self.con,self.now,environ=self.e)["selected"],self.task)
    def test_three_tasks_two_owners_capacity_and_progress(self):
        self.con.rollback();self.con.execute("BEGIN IMMEDIATE")
        change(self.con,self.g)
        rows=[definition(),definition(schedule_id="schedule-two",action="inspect_component_contracts"),
              definition(schedule_id="schedule-three",owner="operator-two",action="inspect_feature_matrix")]
        self.e={**env(self.g),s.ENV:json.dumps(rows)}
        s.reconcile(self.con,0,NOW,environ=self.e)
        for row in rows:
            sid=row["schedule_id"];pin=s.schedule_row(self.con,sid)[0]
            nom=s.nominate(self.con,sid,1,pin["schedule_sha256"],self.now,environ=self.e)
            t.materialize(self.con,nom,self.now)
        a=f.inspect(self.con,self.now,environ=self.e)["selected"]
        first=self.reserve(a)
        b=f.inspect(self.con,self.now,environ=self.e)["selected"]
        self.assertNotEqual(a["owner"],b["owner"])
        second=self.reserve(b)
        self.assertIsNone(f.inspect(self.con,self.now,environ=self.e)["selected"])
        one=first if first["owner"]=="operator-one" else second
        self.transition("CANCELLED","operator_cancelled",one)
        next_task=f.inspect(self.con,self.now,environ=self.e)["selected"]
        self.assertEqual(next_task["owner"],"operator-one")
        self.assertNotEqual(next_task["task_id"],one["task_id"])
    def test_future_terminal_history_holds_selection(self):
        self.transition('CANCELLED','operator_cancelled',now=self.now+timedelta(seconds=1))
        with self.assertRaises(PermissionError):f.inspect(self.con,self.now,environ=self.e)
    def test_boolean_revision_denied(self):
        with self.assertRaises(PermissionError):f.reserve(self.con,self.task['task_id'],True,self.task['task_sha256'],self.now,environ=self.e)
    def test_corrupt_history_fails_closed(self):
        self.con.execute("DELETE FROM cognitive_autonomy_task_events")
        with self.assertRaises(ValueError):f.inspect(self.con,self.now,environ=self.e)

    def test_retained_uncertainty_consumes_capacity_after_reservation_ends(self):
        r=self.reserve()
        held=self.transition("HELD","dispatch_uncertain",r)
        self.assertEqual(held["state"],"HELD")
        result=f.inspect(self.con,self.now,environ=self.e)
        self.assertEqual(result["reserved_count"],0)
        self.assertEqual(result["occupied_capacity_count"],1)

    def test_direct_transition_cannot_bypass_owner_capacity(self):
        self.reserve()
        self.now+=timedelta(seconds=60)
        pin=s.schedule_row(self.con,self.task["schedule_id"])[0]
        nom=s.nominate(self.con,self.task["schedule_id"],1,pin["schedule_sha256"],self.now,environ=self.e)
        other=t.materialize(self.con,nom,self.now,environ=self.e)
        with self.assertRaisesRegex(PermissionError,"fairness_capacity_exhausted"):
            self.transition("RESERVED","review_reservation",other)
        self.assertEqual(t.load(self.con,other["task_id"]),other)
