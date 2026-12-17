import unittest
from unittest.mock import patch
from services.fabric import msc_autonomy_curiosity as q
from services.fabric import msc_autonomy_tasks as t
from services.fabric import msc_autonomy_pause as p
from tests.test_pr37_autonomy_tasks import TaskTests

class CuriosityTests(unittest.TestCase):
    def setUp(self):
        TaskTests.setUp(self)
        self.con.commit();self.con.executescript(q.DDL);self.con.execute("BEGIN IMMEDIATE")
    def propose(self,kind="contract_review",pin=None):
        with patch.object(q,"status",return_value={"effective_mode":"PROPOSE","mode_sha256":self.task["mode_sha256"]}):
            return q.propose(self.con,self.task["task_id"],pin or self.task["task_sha256"],kind,self.now,environ=self.e)
    def test_only_suggestion_and_idempotent(self):
        r=self.propose()
        self.assertEqual(self.propose(),r)
        self.assertFalse(r["data_access_allowed"]);self.assertFalse(r["task_created"])
        self.assertEqual(t.load(self.con,self.task["task_id"]),self.task)
        self.assertEqual(len(q.page(self.con)["items"]),1)
    def test_export_suggestion_rejected(self):
        with self.assertRaises(PermissionError):self.propose("export_data")
        self.assertEqual(q.page(self.con)["items"],[])
    def test_wrong_digest_rejected(self):
        with self.assertRaises(PermissionError):self.propose(pin="0"*64)
    def test_observe_mode_cannot_propose(self):
        with self.assertRaises(PermissionError):
            q.propose(self.con,self.task["task_id"],self.task["task_sha256"],"runtime_review",self.now,environ=self.e)
    def test_pause_blocks_new_suggestion(self):
        p.pause(self.con,0,0,self.now)
        with self.assertRaises(PermissionError):self.propose()
    def test_rate_cap(self):
        with patch.object(q,"MAX_PER_HOUR",1):
            self.propose()
            with self.assertRaises(PermissionError):self.propose("runtime_review")
    def test_corrupt_receipt_denied(self):
        self.propose()
        self.con.execute("UPDATE cognitive_autonomy_curiosity SET receipt_json='{}'")
        with self.assertRaises(ValueError):q.page(self.con)
