"""PR37-158: malformed and misleading task lifecycle evidence fails closed."""
import json
import unittest
from services.fabric import msc_autonomy_tasks as tasks
from tests import test_pr37_autonomy_tasks as fixtures

class TaskIntegrityTests(unittest.TestCase):
    setUp=fixtures.TaskTests.setUp
    transition=fixtures.TaskTests.transition

    def update_task(self,task):
        self.con.execute("UPDATE cognitive_autonomy_tasks SET receipt_json=?",(json.dumps(task,sort_keys=True),))

    def reseal_task(self,**updates):
        material={**self.task,**updates}
        material.pop("task_sha256")
        r=tasks.seal(material,"task_sha256")
        self.update_task(r)
        return r

    def test_duplicate_task_authority_flag_denied(self):
        raw=self.con.execute("SELECT receipt_json FROM cognitive_autonomy_tasks").fetchone()[0]
        self.con.execute("UPDATE cognitive_autonomy_tasks SET receipt_json=?",('{"execution_allowed":true,'+raw[1:],))
        with self.assertRaises(ValueError):tasks.load(self.con,self.task["task_id"])

    def test_unknown_resealed_task_claim_denied_before_transition(self):
        task=self.reseal_task(dispatch_performed=True,actual_worker_started=True)
        with self.assertRaises(ValueError):self.transition("RESERVED","review_reservation",task)
        self.assertEqual(self.con.execute("SELECT count(*) FROM cognitive_autonomy_task_events").fetchone()[0],1)
        self.assertEqual(self.con.execute("SELECT count(*) FROM cognitive_autonomy_conflict_locks").fetchone()[0],0)

    def test_duplicate_event_authority_flag_denied(self):
        raw=self.con.execute("SELECT receipt_json FROM cognitive_autonomy_task_events").fetchone()[0]
        self.con.execute("UPDATE cognitive_autonomy_task_events SET receipt_json=?",('{"grants_authority":true,'+raw[1:],))
        with self.assertRaises(ValueError):tasks.load(self.con,self.task["task_id"])

    def test_unknown_resealed_event_claim_denied(self):
        raw=self.con.execute("SELECT receipt_json FROM cognitive_autonomy_task_events").fetchone()[0]
        event=json.loads(raw);event.pop("event_sha256");event["native_effect_verified"]=True
        sealed=tasks.seal(event,"event_sha256")
        self.con.execute("UPDATE cognitive_autonomy_task_events SET receipt_json=?",(json.dumps(sealed,sort_keys=True),))
        self.reseal_task(last_event_sha256=sealed["event_sha256"])
        with self.assertRaises(ValueError):tasks.load(self.con,self.task["task_id"])

    def test_oversized_task_and_event_receipts_denied(self):
        raw=self.con.execute("SELECT receipt_json FROM cognitive_autonomy_tasks").fetchone()[0]
        self.con.execute("UPDATE cognitive_autonomy_tasks SET receipt_json=?",(" "*65537+raw,))
        with self.assertRaises(ValueError):tasks.load(self.con,self.task["task_id"])
        self.con.execute("UPDATE cognitive_autonomy_tasks SET receipt_json=?",(raw,))
        event=self.con.execute("SELECT receipt_json FROM cognitive_autonomy_task_events").fetchone()[0]
        self.con.execute("UPDATE cognitive_autonomy_task_events SET receipt_json=?",(" "*65537+event,))
        with self.assertRaises(ValueError):tasks.load(self.con,self.task["task_id"])

    def test_nonfinite_or_blob_task_receipt_denied(self):
        raw=self.con.execute("SELECT receipt_json FROM cognitive_autonomy_tasks").fetchone()[0]
        for poisoned in ('{"native_worker_claimed":NaN,'+raw[1:],raw.encode("utf-8")):
            self.con.execute("UPDATE cognitive_autonomy_tasks SET receipt_json=?",(poisoned,))
            with self.assertRaises(ValueError):tasks.load(self.con,self.task["task_id"])

    def test_task_historical_revision_survives_legal_transition(self):
        held=self.transition("HELD","review_hold")
        self.assertEqual(tasks.at_revision(self.con,self.task["task_id"],1),self.task)
        self.assertEqual(tasks.at_revision(self.con,self.task["task_id"],2),held)
        self.assertFalse(held["native_worker_claimed"])
        self.assertFalse(held["execution_allowed"])
