import sqlite3
import unittest
from datetime import timedelta
from services.fabric import msc_autonomy_scheduler as s
from services.fabric import msc_autonomy_missed_runs as m
from services.fabric import msc_autonomy_tasks as t
from tests.test_pr37_autonomy_scheduler import SchedulerTests,definition,NOW

class MissedRunTests(unittest.TestCase):
    setUp=SchedulerTests.setUp
    policy=SchedulerTests.policy
    apply=SchedulerTests.apply
    nominate=SchedulerTests.nominate
    def test_default_coalesces_one_after_outage(self):
        self.apply([definition()])
        now=NOW+timedelta(seconds=180)
        r=self.nominate(now=now)
        self.assertEqual(r["nomination_disposition"],"NOMINATED")
        self.assertEqual(r["due_slot_count"],3)
        self.assertEqual(r["skipped_slot_count"],2)
        self.assertEqual(r["catch_up_count"],0)
        self.assertEqual(s.schedule_row(self.con,"schedule-one")[0]["next_due"],s.stamp(now+timedelta(seconds=60)))
        with self.assertRaises(PermissionError):self.nominate(now=now)
    def test_skip_missed_has_no_materializable_task(self):
        d=definition(missed_run_policy="skip_missed")
        self.apply([d]);now=NOW+timedelta(seconds=180)
        r=self.nominate(now=now,environ=self.policy(d))
        self.assertEqual(r["nomination_disposition"],"SKIPPED_MISSED")
        self.assertEqual(r["skipped_slot_count"],3)
        self.assertEqual(s.historical_nomination(self.con,"schedule-one",1),r)
        with self.assertRaises(PermissionError):t.materialize(self.con,r,now)
        with self.assertRaises(PermissionError):self.nominate(now=now,environ=self.policy(d))
    def test_skip_policy_runs_on_next_normal_tick(self):
        d=definition(missed_run_policy="skip_missed")
        self.apply([d])
        self.nominate(now=NOW+timedelta(seconds=180),environ=self.policy(d))
        r=self.nominate(now=NOW+timedelta(seconds=240),environ=self.policy(d))
        self.assertEqual(r["nomination_disposition"],"NOMINATED")
        self.assertEqual(r["sequence"],2)
        self.assertEqual(r["skipped_slot_count"],0)
    def test_exact_interval_and_microsecond_boundary(self):
        d=definition(missed_run_policy="skip_missed");due=s.stamp(NOW)
        self.assertEqual(m.assess(d,due,NOW+timedelta(seconds=60,microseconds=-1))["nomination_disposition"],"NOMINATED")
        self.assertEqual(m.assess(d,due,NOW+timedelta(seconds=60))["nomination_disposition"],"SKIPPED_MISSED")
    def test_long_outage_is_constant_work(self):
        r=m.assess(definition(),s.stamp(NOW),NOW+timedelta(days=365))
        self.assertEqual(r["elapsed_full_intervals"],525600)
        self.assertEqual(r["catch_up_count"],0)
    def test_invalid_policy_rejected(self):
        for v in (True,"unlimited",None):
            with self.assertRaises(PermissionError):self.apply([definition(missed_run_policy=v)])
    def test_restart_retains_skip_decision(self):
        d=definition(missed_run_policy="skip_missed")
        self.apply([d]);r=self.nominate(now=NOW+timedelta(seconds=180),environ=self.policy(d));self.con.commit()
        with sqlite3.connect(self.path) as peer:
            self.assertEqual(s.historical_nomination(peer,"schedule-one",1),r)
    def test_policy_change_does_not_rewrite_old_decision(self):
        self.apply([definition()]);r=self.nominate(now=NOW+timedelta(seconds=180))
        self.apply([definition(missed_run_policy="skip_missed")],1,NOW+timedelta(seconds=181))
        self.assertEqual(s.historical_nomination(self.con,"schedule-one",1),r)

    def test_skip_sweep_consumes_only_configured_missed_slots(self):
        d=definition(missed_run_policy="skip_missed")
        self.apply([d]);now=NOW+timedelta(seconds=180)
        result=s.settle_missed(self.con,now,environ=self.policy(d))
        self.assertEqual(result["skipped"][0]["skipped_slot_count"],3)
        self.assertFalse(result["task_created"])
        self.assertEqual(s.settle_missed(self.con,now,environ=self.policy(d))["skipped"],[])

    def test_resealed_skip_cannot_be_reinterpreted_as_nomination(self):
        import json
        d=definition(missed_run_policy="skip_missed")
        self.apply([d]);now=NOW+timedelta(seconds=180)
        receipt=self.nominate(now=now,environ=self.policy(d))
        receipt["nomination_disposition"]="NOMINATED"
        receipt=s.seal({k:v for k,v in receipt.items() if k!="nomination_sha256"},"nomination_sha256")
        head=s.schedule_row(self.con,"schedule-one")[0]
        head["last_nomination_sha256"]=receipt["nomination_sha256"]
        head=s.seal({k:v for k,v in head.items() if k!="schedule_sha256"},"schedule_sha256")
        self.con.execute("UPDATE cognitive_autonomy_nomination_history SET receipt_json=?",(json.dumps(receipt,sort_keys=True),))
        self.con.execute("UPDATE cognitive_autonomy_schedules SET last_nomination_json=?,receipt_json=?",
            (json.dumps(receipt,sort_keys=True),json.dumps(head,sort_keys=True)))
        with self.assertRaisesRegex(ValueError,"missed_receipt_mismatch"):
            t.materialize(self.con,receipt,now,environ=self.policy(d))

    def test_missed_receipt_rejects_boolean_integer_and_partial_fields(self):
        d=definition();receipt={"due_at":s.stamp(NOW),"nominated_at":s.stamp(NOW),**m.assess(d,s.stamp(NOW),NOW)}
        self.assertTrue(m.verify_retained(d,receipt))
        with self.assertRaises(ValueError):m.verify_retained(d,{**receipt,"catch_up_count":False})
        receipt.pop("skipped_slot_count")
        with self.assertRaises(ValueError):m.verify_retained(d,receipt)
