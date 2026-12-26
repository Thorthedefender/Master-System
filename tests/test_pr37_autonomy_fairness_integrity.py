"""A stored acknowledgment is not capacity clearance until verified."""
import json
import unittest
from datetime import timedelta
from services.fabric import msc_autonomy_task_fairness as fairness
from services.fabric import msc_autonomy_resource_admission as resources
from services.fabric import msc_autonomy_tasks as tasks
from services.fabric import msc_autonomy_scheduler as scheduler
from tests import test_pr37_autonomy_resource_admission as fixtures
from tests.test_pr37_autonomy_scheduler import definition

class FairnessIntegrityTests(unittest.TestCase):
    setUp=fixtures.ResourceTests.setUp
    claim=fixtures.ResourceTests.claim
    start=fixtures.ResourceTests.start
    ack=fixtures.ResourceTests.ack
    release=fixtures.ResourceTests.release
    transition=fixtures.ResourceTests.transition

    def settled(self):
        claim=self.claim();start=self.start(claim);self.ack(claim,start)
        queued=self.release(claim)
        self.transition("CANCELLED","operator_cancelled",queued)
        self.assertEqual(resources.occupied(self.con),set())
        return start

    def test_corrupt_ack_does_not_clear_global_capacity(self):
        start=self.settled()
        self.con.execute("UPDATE cognitive_autonomy_attempt_acks SET receipt_json='{}' WHERE attempt_id=?",(start["attempt_id"],))
        with self.assertRaises(ValueError):resources.occupied(self.con)

    def test_corrupt_other_schedule_ack_blocks_fair_selection(self):
        start=self.settled()
        second=definition(schedule_id="schedule-two",owner="operator-two",action="inspect_feature_matrix")
        self.e={**self.e,scheduler.ENV:json.dumps([definition(),second])}
        scheduler.reconcile(self.con,1,self.now,environ=self.e)
        now=self.now+timedelta(seconds=60)
        pin=scheduler.schedule_row(self.con,"schedule-two")[0]
        nom=scheduler.nominate(self.con,"schedule-two",2,pin["schedule_sha256"],now,environ=self.e)
        other=tasks.materialize(self.con,nom,now,environ=self.e)
        self.assertEqual(fairness.inspect(self.con,now,environ=self.e)["selected"],other)
        self.con.execute("UPDATE cognitive_autonomy_attempt_acks SET receipt_json='{}' WHERE attempt_id=?",(start["attempt_id"],))
        with self.assertRaises(ValueError):fairness.inspect(self.con,now,environ=self.e)
        from services.fabric import msc_autonomy_review_leases as leases
        from tests.test_pr37_autonomy_review_leases import RESOURCE_SAMPLE
        with self.assertRaises(ValueError):
            leases.claim(self.con,other["task_id"],other["revision"],other["task_sha256"],"review-two",30,now,environ=self.e,resource_sample=RESOURCE_SAMPLE)
        self.assertEqual(tasks.load(self.con,other["task_id"]),other)
        self.assertIsNone(leases.load(self.con,other["task_id"]))

    def test_duplicate_ack_authority_flag_not_capacity_clearance(self):
        start=self.settled()
        raw=self.con.execute("SELECT receipt_json FROM cognitive_autonomy_attempt_acks WHERE attempt_id=?",(start["attempt_id"],)).fetchone()[0]
        self.con.execute("UPDATE cognitive_autonomy_attempt_acks SET receipt_json=? WHERE attempt_id=?",('{"execution_allowed":true,'+raw[1:],start["attempt_id"]))
        with self.assertRaises(ValueError):resources.occupied(self.con)

    def test_orphan_ack_not_capacity_clearance(self):
        start=self.settled()
        self.con.execute("PRAGMA defer_foreign_keys=ON")
        self.con.execute("DELETE FROM cognitive_autonomy_attempts WHERE attempt_id=?",(start["attempt_id"],))
        with self.assertRaisesRegex(ValueError,"orphan_ack"):resources.occupied(self.con)

    def test_future_ack_does_not_clear_earlier_capacity(self):
        claim=self.claim();start=self.start(claim)
        self.ack(claim,start,now=self.now+timedelta(seconds=1))
        self.now+=timedelta(seconds=1)
        self.release(claim)
        with self.assertRaises(PermissionError):resources.occupied(self.con,now=self.now-timedelta(seconds=1))
