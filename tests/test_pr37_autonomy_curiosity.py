import unittest
import json
from datetime import timedelta
from unittest.mock import patch
from services.fabric import msc_autonomy_curiosity as q
from services.fabric import msc_autonomy_tasks as t
from services.fabric import msc_autonomy_pause as p
from tests.test_pr37_autonomy_scheduler import SchedulerTests,definition,NOW
from tests.test_pr37_autonomy_modes import grant,change,env
from services.fabric import msc_autonomy_scheduler as s
from services.fabric import msc_autonomy_modes as m

class CuriosityTests(unittest.TestCase):
    def setUp(self):
        SchedulerTests.setUp(self)
        self.con.commit();self.con.executescript(t.DDL+q.DDL);self.con.execute("BEGIN IMMEDIATE")
        self.g=grant(revision=1,mode="PROPOSE");change(self.con,self.g)
        self.e={**env(self.g),s.ENV:json.dumps([definition()])}
        s.reconcile(self.con,0,NOW,environ=self.e)
        self.now=NOW+timedelta(seconds=60)
        pin=s.schedule_row(self.con,"schedule-one")[0]
        self.task=t.materialize(self.con,s.nominate(self.con,"schedule-one",1,pin["schedule_sha256"],self.now,environ=self.e),self.now)
    def propose(self,kind="contract_review",pin=None):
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
        with patch.object(q,"status",return_value={"effective_mode":"OBSERVE"}):
            with self.assertRaises(PermissionError):self.propose("runtime_review")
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
    def test_historical_proposal_keeps_original_event_pin(self):
        r=self.propose()
        t.transition(self.con,self.task["task_id"],self.task["revision"],self.task["task_sha256"],"HELD","review_hold",self.now,environ=self.e)
        self.assertEqual(q.load(self.con,r["proposal_id"]),r)
        with self.assertRaises(PermissionError):self.propose()

    def test_discovery_does_not_invent_review_evidence(self):
        result=q.discover(self.con,self.now,environ=self.e)
        self.assertEqual(result["proposals"],[])
        self.assertFalse(result["task_created"])

    def test_resealed_evidence_digest_denied(self):
        from services.fabric.msc_goal_normalization import digest
        r=self.propose()
        r["evidence_sha256"]="0"*64
        r["proposal_id"]=digest([q.SCHEMA,r["task_id"],r["kind"],r["evidence_sha256"]])
        r["receipt_sha256"]=digest({k:v for k,v in r.items() if k!="receipt_sha256"})
        self.con.execute("UPDATE cognitive_autonomy_curiosity SET proposal_id=?,receipt_json=?",(r["proposal_id"],json.dumps(r)))
        with self.assertRaises(ValueError):q.load(self.con,r["proposal_id"])

    def test_discovery_uses_actual_retained_review_ack(self):
        from services.fabric import msc_autonomy_review_leases as leases
        from services.fabric import msc_autonomy_attempts as attempts
        from tests.test_pr37_autonomy_review_leases import RESOURCE_SAMPLE
        self.con.execute(leases.DDL)
        task=self.task
        l=leases.claim(self.con,task["task_id"],task["revision"],task["task_sha256"],"review-one",30,self.now,environ=self.e,resource_sample=RESOURCE_SAMPLE)
        args=(self.con,task["task_id"],l["lease"]["generation"],"review-one",l["token"])
        start=attempts.start(*args,self.now,environ=self.e)
        attempts.acknowledge(*args,start["receipt_sha256"],"review_recorded",self.now,environ=self.e)
        queued=leases.release(*args,self.now,environ=self.e)
        result=q.discover(self.con,self.now,environ=self.e)
        self.assertEqual(len(result["proposals"]),1)
        self.assertEqual(result["proposals"][0]["kind"],"contract_review")
        self.assertEqual(result["proposals"][0]["evidence_sha256"],queued["task_sha256"])
        self.assertEqual(q.discover(self.con,self.now,environ=self.e),result)
        self.assertEqual(t.load(self.con,task["task_id"]),queued)
        proposal=result["proposals"][0]
        self.assertEqual(proposal["source_review"]["attempt_id"],start["attempt_id"])
        self.con.execute("DELETE FROM cognitive_autonomy_attempt_acks WHERE attempt_id=?",(start["attempt_id"],))
        with self.assertRaisesRegex(ValueError,"review_evidence_invalid"):
            q.load(self.con,proposal["proposal_id"])

    def test_terminal_task_cannot_supply_new_curiosity_proposal(self):
        from services.fabric import msc_autonomy_review_leases as leases
        self.con.execute(leases.DDL)
        self.task=t.transition(self.con,self.task["task_id"],self.task["revision"],self.task["task_sha256"],"CANCELLED","operator_cancelled",self.now,environ=self.e)
        with self.assertRaises(PermissionError):self.propose()
