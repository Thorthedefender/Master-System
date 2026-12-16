import json
from datetime import timedelta
from services.fabric import msc_autonomy_task_fairness as f
from services.fabric import msc_autonomy_tasks as t
from services.fabric import msc_autonomy_scheduler as s
from tests.test_pr37_autonomy_tasks import TaskTests
from tests.test_pr37_autonomy_scheduler import definition
from tests.test_pr37_autonomy_modes import NOW,env

class FairnessTests(TaskTests):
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
