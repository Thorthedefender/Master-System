import json
import unittest
from datetime import timedelta
from services.fabric import msc_autonomy_idle_catalog as i
from services.fabric import msc_autonomy_scheduler as s
from services.fabric import msc_autonomy_tasks as t
from services.fabric import msc_autonomy_runs as runs
from services.fabric import msc_autonomy_budget as budget
from services.fabric.msc_goal_normalization import digest
from tests.test_pr37_autonomy_scheduler import SchedulerTests,definition,NOW

class IdleCatalogTests(unittest.TestCase):
    policy=SchedulerTests.policy
    apply=SchedulerTests.apply
    nominate=SchedulerTests.nominate
    def setUp(self):
        SchedulerTests.setUp(self)
        self.con.commit()
        self.con.executescript("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY);"+budget.DDL+runs.DDL+t.DDL)
        self.con.execute("BEGIN IMMEDIATE")
        self.d=definition(idle_only=True)
        self.apply([self.d])
        self.now=NOW+timedelta(seconds=60)
        self.gi={"grant_id":"idle-one","schedule_id":"schedule-one","owner":"operator-one","definition_sha256":digest(self.d),"expires_at":(NOW+timedelta(seconds=200)).isoformat()}
        self.e={**self.policy(self.d),i.ENV:json.dumps([self.gi])}
    def test_empty_catalog_remains_idle(self):
        self.assertIsNone(i.preview(self.con,self.now,environ=self.policy(self.d))["selected"])
        with self.assertRaises(PermissionError):self.nominate(environ=self.policy(self.d))
    def test_approved_candidate_only(self):
        p=i.preview(self.con,self.now,environ=self.e)
        self.assertEqual(p["selected"]["schedule_id"],"schedule-one")
        self.assertEqual(p["generated_objectives"],0)
        n=self.nominate(environ=self.e)
        self.assertEqual(n["idle_catalog"]["grant_id"],"idle-one")
        task=t.materialize(self.con,n,self.now,environ=self.e)
        self.assertEqual(task["action"],self.d["action"])
        self.assertFalse(task["execution_allowed"])
    def test_revoked_expired_wrong_owner_grants_denied(self):
        for g,now in (({**self.gi,"owner":"other"},self.now),(self.gi,NOW+timedelta(seconds=200))):
            with self.assertRaises(PermissionError):self.nominate(now=now,environ={**self.e,i.ENV:json.dumps([g])})
    def test_definition_change_denies_old_catalog_pin(self):
        with self.assertRaises(PermissionError):i.grant({**self.d,"interval_seconds":120},self.now,environ=self.e)
    def test_no_second_idle_task_while_first_retained(self):
        n=self.nominate(environ=self.e);t.materialize(self.con,n,self.now,environ=self.e)
        later=self.now+timedelta(seconds=60)
        self.assertIsNone(i.preview(self.con,later,environ=self.e)["selected"])
        with self.assertRaises(PermissionError):self.nominate(now=later,environ=self.e)
    def test_revoked_catalog_blocks_new_task_admission(self):
        n=self.nominate(environ=self.e);task=t.materialize(self.con,n,self.now,environ=self.e)
        with self.assertRaises(PermissionError):t.require_current(self.con,task,self.now,self.policy(self.d))
    def test_non_read_only_idle_definition_rejected(self):
        with self.assertRaises(ValueError):s.validate_rows([definition(action="propose_candidate_review",interval_seconds=300,idle_only=True)])
    def test_ordinary_due_work_takes_precedence(self):
        other=definition(schedule_id="ordinary",action="inspect_feature_matrix")
        s.reconcile(self.con,1,NOW,environ=self.policy(self.d,other))
        e={**self.policy(self.d,other),i.ENV:json.dumps([self.gi])}
        self.assertIsNone(i.preview(self.con,self.now,environ=e)["selected"])
        with self.assertRaises(PermissionError):self.nominate(environ=e)
    def test_replacement_grant_cannot_refresh_old_task(self):
        n=self.nominate(environ=self.e);task=t.materialize(self.con,n,self.now,environ=self.e)
        replacement={**self.gi,"grant_id":"replacement"}
        with self.assertRaises(PermissionError):
            t.require_current(self.con,task,self.now,{**self.e,i.ENV:json.dumps([replacement])})
    def test_revocation_does_not_prevent_clean_reservation_release(self):
        from services.fabric import msc_autonomy_review_leases as leases
        from tests.test_pr37_autonomy_review_leases import RESOURCE_SAMPLE
        self.con.commit();self.con.executescript(leases.DDL);self.con.execute("BEGIN IMMEDIATE")
        n=self.nominate(environ=self.e);task=t.materialize(self.con,n,self.now,environ=self.e)
        claim=leases.claim(self.con,task["task_id"],task["revision"],task["task_sha256"],"review-one",30,self.now,environ=self.e,resource_sample=RESOURCE_SAMPLE)
        q=leases.release(self.con,task["task_id"],claim["lease"]["generation"],"review-one",claim["token"],self.now,environ=self.policy(self.d))
        self.assertEqual(q["state"],"QUEUED")

    def test_idle_denies_stale_policy_even_with_valid_catalog_grant(self):
        other=definition(schedule_id="other",action="inspect_feature_matrix")
        changed={**self.e,s.ENV:json.dumps([self.d,other])}
        with self.assertRaises(PermissionError):i.require_idle(self.con,self.d,self.now,environ=changed)

    def test_unmaterialized_ordinary_nomination_blocks_idle(self):
        other=definition(schedule_id="ordinary",action="inspect_feature_matrix")
        s.reconcile(self.con,1,NOW,environ=self.policy(self.d,other))
        e={**self.policy(self.d,other),i.ENV:json.dumps([self.gi])}
        head=s.schedule_row(self.con,"ordinary")[0]
        s.nominate(self.con,"ordinary",2,head["schedule_sha256"],self.now,environ=e)
        with self.assertRaisesRegex(PermissionError,"ordinary_nomination_pending"):
            i.require_idle(self.con,self.d,self.now,environ=e)
        self.assertIsNone(i.preview(self.con,self.now,environ=e)["selected"])
