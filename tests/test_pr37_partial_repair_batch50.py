"""PR37 partial repairs 114–177: targeted failure/rollback regressions.

Isolated native SQLite receipts, not external dispatch or live host proof.
"""
import json
import unittest
from datetime import timedelta
from unittest.mock import patch

from services.fabric import (
    msc_autonomy_attempts as attempts,
    msc_autonomy_conflict_locks as conflicts,
    msc_autonomy_modes as modes,
    msc_autonomy_resource_admission as resources,
    msc_autonomy_resume as resume,
    msc_autonomy_pause as pause,
    msc_autonomy_scheduler as scheduler,
    msc_autonomy_retry_backoff as backoff,
    msc_deferred_decisions as deferred,
    msc_plan_checkpoints as checkpoints,
    msc_planning_horizon as horizon,
    msc_selective_replanning as replanning,
    msc_decision_timeline as timeline,
    msc_plan_rollback as rollback,
)
from services.fabric.msc_goal_normalization import digest
from tests import (
    test_pr37_autonomy_attempts as af,
    test_pr37_autonomy_modes as mf,
    test_pr37_autonomy_resume as rf,
    test_pr37_autonomy_scheduler as sf,
    test_pr37_autonomy_review_leases as lf,
    test_pr37_deferred_decisions as df,
    test_pr37_resource_reservations as resf,
    test_pr37_plan_checkpoints as cf,
    test_pr37_plan_cancellation as cancel_fixtures,
)


class QueueExpiryFaultTests(unittest.TestCase):
    setUp=df.QueueTests.setUp

    def test_corrupt_due_dependency_rolls_back_entire_sweep(self):
        deferred.enqueue(self.con,self.old,self.review,df.NOW)
        deferred.enqueue(self.con,self.new,self.new_review,df.NOW)
        self.con.execute("UPDATE cognitive_deferred_dependencies SET projection_sha256='bad' WHERE cycle_id='old'")
        with self.assertRaises(ValueError):
            deferred.expire(self.con,df.NOW+timedelta(seconds=60))
        self.assertEqual([r[0] for r in self.con.execute("SELECT status FROM cognitive_deferred_decisions")],["waiting","waiting"])


class ReservationFaultTests(unittest.TestCase):
    setUp=resf.ReservationTests.setUp
    reserve=resf.ReservationTests.reserve

    def test_created_timestamp_trigger_rolls_back_reservation(self):
        self.con.execute("""CREATE TRIGGER change_reservation_created AFTER INSERT ON cognitive_resource_reservations
            BEGIN UPDATE cognitive_resource_reservations SET created_at='2026-01-01T00:00:01.000000+00:00'; END""")
        with self.assertRaises(ValueError):
            self.reserve("a")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_resource_reservations").fetchone()[0],0)


class AttemptFaultTests(unittest.TestCase):
    setUp=af.AttemptTests.setUp
    claim=af.AttemptTests.claim
    start=af.AttemptTests.start
    ack=af.AttemptTests.ack
    release=af.AttemptTests.release

    def test_resealed_start_after_reservation_end_rejected(self):
        claim=self.claim()
        start=self.start(claim)
        self.ack(claim,start)
        self.release(claim)
        start["recorded_at"]=(self.now+timedelta(seconds=1)).isoformat()
        start=attempts.seal({k:v for k,v in start.items() if k!="receipt_sha256"})
        self.con.execute("UPDATE cognitive_autonomy_attempts SET receipt_json=?",(json.dumps(start),))
        with self.assertRaisesRegex(ValueError,"start_after_reservation_end"):
            attempts.load(self.con,start["attempt_id"])

    def test_resource_clock_cannot_precede_retained_reservation(self):
        self.claim()
        with self.assertRaisesRegex(PermissionError,"resource_clock_regressed"):
            resources.inspect(self.con,self.now-timedelta(seconds=1),sample=lf.RESOURCE_SAMPLE)

    def test_corrupt_conflict_resource_index_fails_closed(self):
        claim=self.claim()
        self.con.execute("UPDATE cognitive_autonomy_conflict_locks SET resource_key=?",("0"*64,))
        with self.assertRaisesRegex(ValueError,"conflict_lock_invalid"):
            conflicts.require_available(self.con,claim["task"])


class ModeFaultTests(unittest.TestCase):
    setUp=mf.AutonomyModeTests.setUp

    def test_resealed_extra_mode_field_does_not_enable_review(self):
        self.con.execute("BEGIN IMMEDIATE")
        grant=mf.grant()
        receipt=mf.change(self.con,grant)
        receipt["new_permission"]="unrecognized"
        receipt["mode_sha256"]=digest({k:v for k,v in receipt.items() if k!="mode_sha256"})
        self.con.execute("UPDATE cognitive_autonomy_modes SET receipt_json=?",(json.dumps(receipt),))
        self.assertEqual(modes.status(self.con,environ=mf.env(grant),now=mf.NOW)["effective_mode"],"OFF")


class ScheduleFaultTests(unittest.TestCase):
    setUp=sf.SchedulerTests.setUp
    policy=sf.SchedulerTests.policy
    apply=sf.SchedulerTests.apply

    def test_schedule_revision_compare_swap_rolls_back_config(self):
        old=self.apply([sf.definition()])
        before=scheduler.schedule_row(self.con,"schedule-one")
        self.con.execute("""CREATE TRIGGER drift_schedule AFTER INSERT ON cognitive_autonomy_schedule_config
            BEGIN UPDATE cognitive_autonomy_schedules SET receipt_json='{}'; END""")
        with self.assertRaisesRegex(PermissionError,"reconcile_schedule_conflict"):
            self.apply([sf.definition(interval_seconds=120)],rev=1)
        self.assertEqual(scheduler.config(self.con),old)
        self.assertEqual(scheduler.schedule_row(self.con,"schedule-one"),before)


class ResumeFaultTests(unittest.TestCase):
    setUp=rf.ResumeTests.setUp
    grant=rf.ResumeTests.grant
    engage=rf.ResumeTests.engage
    stop=rf.ResumeTests.stop
    resume_grant=rf.ResumeTests.resume_grant
    apply=rf.ResumeTests.apply

    def test_final_drain_drift_rolls_back_resume(self):
        self.stop()
        preview=resume.preview(self.con,self.now,environ=self.e)
        env=self.resume_grant(preview)
        real=pause.drain
        def drift(con,*args,**kwargs):
            result=real(con,*args,**kwargs)
            if pause.load(con)["state"]=="OPEN":
                result={**result,"unresolved_count":1}
            return result
        with patch.object(pause,"drain",side_effect=drift):
            with self.assertRaisesRegex(PermissionError,"drain_changed"):
                self.apply(preview,env)
        self.assertEqual(pause.load(self.con)["state"],"EMERGENCY_STOPPED")


class CheckpointFaultTests(unittest.TestCase):
    setUp=cf.CheckpointsTests.setUp

    def test_baseline_postcondition_failure_rolls_back_inside_caller(self):
        # Inject a real same-database mutation after the baseline write.
        initialize=checkpoints._initialize
        def lose_row(con,cycle,now):
            receipt=initialize(con,cycle,now)
            con.execute("DELETE FROM cognitive_plan_checkpoints WHERE step_id='a'")
            return receipt
        with patch.object(checkpoints,"_initialize",side_effect=lose_row):
            with self.assertRaises(ValueError):
                checkpoints.initialize(self.con,self.c,cf.NOW)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_plan_checkpoints").fetchone()[0],0)


class PureBoundaryTests(unittest.TestCase):
    def test_review_horizon_cannot_change_at_finish(self):
        old={"declared":True,"limits":{"max_elapsed_ms":10}}
        with patch.object(horizon,"verify_cycle_horizon",side_effect=[old,{**old,"limits":{"max_elapsed_ms":100}}]):
            budget=horizon.ReviewBudget({},0,clock=lambda:1)
            with self.assertRaisesRegex(ValueError,"horizon_changed"):
                budget.finish({})

    def test_replan_rejects_duplicate_dependency_inventory(self):
        dependency={"lane":"world","reference":"target","projection_sha256":"a"*64}
        c={"evidence":{"source_dependencies":{"dependencies":[dependency,dependency],"world_revision":1,"rule_revision":"r"}}}
        with self.assertRaisesRegex(ValueError,"duplicate_dependency"):
            replanning.dependency_material(c)

    def test_retry_delay_identity_is_bounded(self):
        for value in (None,[],True,"","a"*161):
            with self.assertRaises(ValueError):backoff.delay(value,"attempt",1)

    def test_timeline_resealed_authority_claim_rejected(self):
        receipt={"execution_allowed":False,"grants_authority":True}
        receipt["pin"]=digest(receipt)
        with self.assertRaises(ValueError):timeline.sealed(json.dumps(receipt),"pin")

    def test_rollback_cas_does_not_accept_bool_or_out_of_range(self):
        operation={"expected":0,"replacement":1}
        for value in (True,rollback.MAX_VALUE+1):
            with self.assertRaises(ValueError):rollback.cas(value,operation)


class CancellationFaultTests(unittest.TestCase):
    setUp=cancel_fixtures.CancellationTests.setUp
    wake=staticmethod(cancel_fixtures.CancellationTests.wake)
    cancel=cancel_fixtures.CancellationTests.cancel

    def test_explicit_no_linked_run_cannot_adopt_a_late_terminal(self):
        from services.fabric import msc_autonomy_runs as runs
        receipt=self.cancel()
        self.assertIsNone(receipt["local_review_run_terminal_sha256"])
        self.con.execute("CREATE TABLE cognitive_autonomy_runs(run_id TEXT,cycle_id TEXT)")
        self.con.execute("INSERT INTO cognitive_autonomy_runs VALUES('late','c')")
        run={"binding":{"revision_sha256":"r"}}
        with patch.object(runs,"load",return_value=(run,{},{"terminal_sha256":"late"},{})):
            with self.assertRaisesRegex(ValueError,"review_run_binding"):
                self.cancel()
