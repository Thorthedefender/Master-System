"""Targeted negative regressions for the 178–184 / 096–163 repair pass."""
import json
import unittest
from datetime import timedelta
from unittest.mock import patch
from services.fabric.msc_goal_normalization import digest
from services.fabric import msc_plan_rollback as rollback
from services.fabric import msc_priority_policy as priority
from services.fabric import msc_planning_fairness as fairness
from services.fabric import msc_plan_resources as resources
from tests import test_pr37_planning_fairness as fairness_fixtures
from tests import test_pr37_deferred_decisions as deferred
from tests import test_pr37_autonomy_scheduler as scheduler
from tests import test_pr37_autonomy_budget as budget
from tests import test_pr37_autonomy_health_diagnosis as health
from tests import test_pr37_autonomy_task_fairness as task_fairness

class RepairInputTests(unittest.TestCase):
    def test_109_empty_matrix_cursor(self):
        with self.assertRaises(ValueError):
            priority.fair_queue([{"matrix_id":"empty","candidates":[]}],after_matrix="empty")

    def test_111_resource_identifier_bound(self):
        limits={k:1 for k in resources.DIMENSIONS}
        with self.assertRaises(ValueError):
            resources.aggregate(["x"*161],limits,{"x"*161:limits})

    def test_120_non_integer_model_fails_closed(self):
        with self.assertRaises(ValueError):
            rollback.verify_model({"initial":True,"forward":{"expected":1,"replacement":2},
                                  "compensation":{"expected":2,"replacement":1}})

    def test_144_non_text_cursor_identity(self):
        with self.assertRaises(ValueError):
            fairness.choose([fairness_fixtures.row("a",1)],{42:1})

class DeferredRepairTests(unittest.TestCase):
    setUp=deferred.QueueTests.setUp
    def test_124_corrupt_wake_trigger_rolls_back(self):
        deferred.enqueue(self.con,self.old,self.review,deferred.NOW)
        self.con.execute("""CREATE TRIGGER malformed_wake AFTER UPDATE ON cognitive_deferred_decisions
            WHEN NEW.status='review_requested' BEGIN
            UPDATE cognitive_deferred_decisions SET wake_json='{}' WHERE cycle_id=NEW.cycle_id;
            END""")
        with self.assertRaises(ValueError):
            deferred.wake(self.con,"old",self.new,self.new_review,deferred.NOW)
        self.assertEqual(self.con.execute("SELECT status,wake_json FROM cognitive_deferred_decisions WHERE cycle_id='old'").fetchone(),("waiting",None))

class SchedulerRepairTests(unittest.TestCase):
    setUp=scheduler.SchedulerTests.setUp
    policy=scheduler.SchedulerTests.policy
    apply=scheduler.SchedulerTests.apply
    def test_178_future_index_cannot_hide_corrupt_schedule(self):
        row=scheduler.definition()
        self.apply([row])
        self.con.execute("UPDATE cognitive_autonomy_schedules SET next_due='2099-01-01T00:00:00.000000+00:00'")
        with self.assertRaises(ValueError):
            scheduler.s.settle_missed(self.con,scheduler.NOW+timedelta(seconds=120),environ=self.policy(row))

    def test_151_non_off_final_slot_fails_historical_check(self):
        with patch.object(scheduler.m,"MAX_TRANSITIONS",1):
            with self.assertRaises(ValueError):
                scheduler.m.stored(self.con)

class BudgetRepairTests(unittest.TestCase):
    setUp=budget.BudgetTests.setUp
    open=budget.BudgetTests.open
    def test_153_configuration_change_rolls_back_open(self):
        with patch.object(budget.b,"policy",side_effect=[budget.LIMIT,{**budget.LIMIT,"cpu_ms":49}]):
            with self.assertRaises(PermissionError):
                self.open()
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_autonomy_budgets").fetchone()[0],0)

class HealthRepairTests(unittest.TestCase):
    setUp=health.HealthDiagnosisTests.setUp
    record=health.HealthDiagnosisTests.record
    def test_182_unknown_resealed_control_pin_denied(self):
        r=self.record(0)
        r["control_sha256"]="a"*64
        r["sample_sha256"]=digest({k:v for k,v in r.items() if k!="sample_sha256"})
        self.con.execute("UPDATE cognitive_autonomy_health_samples SET receipt_json=?",(json.dumps(r),))
        with self.assertRaises(ValueError):
            health.h.load(self.con)

class TaskFairnessRepairTests(unittest.TestCase):
    setUp=task_fairness.FairnessTests.setUp
    def test_159_disagreeing_capacity_inventory_denied(self):
        with patch("services.fabric.msc_autonomy_resource_admission.occupied",return_value={"unknown"}):
            with self.assertRaises(ValueError):
                task_fairness.f.inspect(self.con,self.now,environ=self.e)
