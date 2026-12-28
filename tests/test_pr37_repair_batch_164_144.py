"""Adversarial readback, chronology and acceptance checks for the 50-repair batch."""
import json
import sqlite3
import unittest
from datetime import timedelta
from unittest.mock import patch

from services.fabric import msc_autonomy_resume as resume
from services.fabric import msc_autonomy_pause as admission
from services.fabric import msc_autonomy_curiosity as curiosity
from services.fabric import msc_autonomy_health_diagnosis as health
from services.fabric import msc_deferred_decisions as queue
from services.fabric import msc_plan_pause as plan_pause
from services.fabric import msc_planning_fairness as fairness
from services.fabric import msc_plan_resources as resources
from services.fabric import msc_priority_policy as priority
from services.fabric import msc_reasoning_acceptance as reasoning
from services.fabric import msc_goal_normalization as normalization
from tests import test_pr37_autonomy_resume as resume_fixture
from tests import test_pr37_autonomy_curiosity as curiosity_fixture
from tests import test_pr37_autonomy_health_diagnosis as health_fixture
from tests import test_pr37_source_withdrawal_batch as withdrawal_fixture
from tests import test_pr37_reasoning_acceptance as reasoning_fixture
from tests import test_pr37_priority_policy as priority_fixture
from tests import test_pr37_plan_resources as resource_fixture
from tests import test_pr37_plan_pause as pause_fixture
from tests import test_pr37_deferred_decisions as queue_fixture
from tests import test_pr37_planning_fairness as fairness_fixture


class ResumeReadbackTests(unittest.TestCase):
    setUp = resume_fixture.ResumeTests.setUp
    grant = resume_fixture.ResumeTests.grant
    engage = resume_fixture.ResumeTests.engage
    stop = resume_fixture.ResumeTests.stop
    resume_grant = resume_fixture.ResumeTests.resume_grant
    apply = resume_fixture.ResumeTests.apply

    def test_same_drain_count_changed_inventory_rolls_back_resume(self):
        self.stop()
        pin = resume.preview(self.con, self.now, environ=self.e)
        original = resume._preview

        def drift(*args, **kwargs):
            result = original(*args, **kwargs)
            if admission.load(self.con)["state"] == "OPEN":
                result["task_heads_sha256"] = "f" * 64
            return result

        with patch.object(resume, "_preview", side_effect=drift):
            with self.assertRaisesRegex(PermissionError, "drain_changed"):
                self.apply(pin, self.resume_grant(pin))
        self.assertEqual(admission.load(self.con)["state"], "EMERGENCY_STOPPED")


class WithdrawalReadbackTests(unittest.TestCase):
    setUp = withdrawal_fixture.WithdrawalBatchTests.setUp
    batch = withdrawal_fixture.WithdrawalBatchTests.batch
    assert_unwithdrawn = withdrawal_fixture.WithdrawalBatchTests.assert_unwithdrawn

    def test_later_insert_cannot_erase_prior_tombstone(self):
        self.con.execute(
            "CREATE TEMP TRIGGER erase_first AFTER INSERT ON cognitive_source_withdrawal_tombstones "
            "WHEN NEW.source_key='" + self.keys[1] + "' BEGIN "
            "DELETE FROM cognitive_source_withdrawal_tombstones WHERE source_key='" + self.keys[0] + "'; "
            "DELETE FROM cognitive_source_withdrawals WHERE source_key='" + self.keys[0] + "'; END"
        )
        with self.assertRaisesRegex(ValueError, "batch_postcondition"):
            self.batch()
        self.assert_unwithdrawn()


class ReasoningCaseTests(unittest.TestCase):
    setUp = reasoning_fixture.ReasoningAcceptanceTests.setUp

    def test_single_slow_case_cannot_hide_in_fast_aggregate(self):
        for row in self.b["rows"]:
            row["median_ms"] = row["max_ms"] = 0
        row = self.b["rows"][0]
        row["median_ms"] = row["max_ms"] = 6
        result = reasoning.compare(self.c, self.a, self.b)
        self.assertEqual(result["case_latency_regressions"], [row["id"]])
        self.assertFalse(result["latency_passed"])
        self.assertFalse(result["synthetic_gate_passed"])


class CandidateInputTests(unittest.TestCase):
    def test_top_level_candidate_execution_claim_denied(self):
        row = priority_fixture.row("bounded_plan", 1)
        with self.assertRaises(ValueError):
            priority.ordered([{**row, "execution_allowed": True}])

    def test_empty_plan_does_not_establish_capacity(self):
        receipt = resources.pressure([], resource_fixture.v(10), {})
        self.assertTrue(receipt["reported_capacity_held"])
        self.assertFalse(receipt["live_capacity_verified"])


class CuriosityHistoryTests(unittest.TestCase):
    setUp = curiosity_fixture.CuriosityTests.setUp
    propose = curiosity_fixture.CuriosityTests.propose

    def test_missing_native_mode_history_invalidates_proposal(self):
        result = self.propose()
        self.con.execute("DELETE FROM cognitive_autonomy_modes")
        with self.assertRaises(ValueError):
            curiosity.load(self.con, result["proposal_id"])


class HealthChronologyTests(unittest.TestCase):
    setUp = health_fixture.HealthDiagnosisTests.setUp
    record = health_fixture.HealthDiagnosisTests.record

    def test_resealed_sample_before_mode_activation_rejected(self):
        receipt = self.record(0)
        receipt["observed_at"] = (self.now - timedelta(days=1)).isoformat()
        receipt["sample_sha256"] = normalization.digest(
            {k: v for k, v in receipt.items() if k != "sample_sha256"}
        )
        self.con.execute("UPDATE cognitive_autonomy_health_samples SET receipt_json=?", (json.dumps(receipt),))
        with self.assertRaisesRegex(ValueError, "context_clock_invalid"):
            health.load(self.con)


class PlanPauseShapeTests(unittest.TestCase):
    setUp = pause_fixture.PauseTests.setUp
    pause = pause_fixture.PauseTests.pause

    def test_resealed_extra_authority_field_rejected(self):
        receipt = self.pause()
        receipt["automatic_execution_allowed"] = True
        receipt["pause_sha256"] = normalization.digest(
            {k: v for k, v in receipt.items() if k != "pause_sha256"}
        )
        self.con.execute("UPDATE cognitive_plan_pauses SET pause_json=?", (json.dumps(receipt),))
        with self.assertRaises(ValueError):
            plan_pause.latest(self.con, "c")


class DeferredReadbackTests(unittest.TestCase):
    setUp = queue_fixture.QueueTests.setUp

    def test_supersession_readback_rolls_back_trigger_corruption(self):
        queue.enqueue(self.con, self.old, self.review, queue_fixture.NOW)
        self.con.execute("INSERT INTO cognitive_plan_supersessions VALUES('old')")
        self.con.execute(
            "CREATE TRIGGER undo_supersede AFTER UPDATE ON cognitive_deferred_decisions "
            "WHEN NEW.status='superseded' BEGIN UPDATE cognitive_deferred_decisions SET status='waiting'; END"
        )
        with self.assertRaisesRegex(ValueError, "terminal_postcondition"):
            queue.wake(self.con, "old", self.new, self.new_review, queue_fixture.NOW)
        self.assertEqual(self.con.execute("SELECT status FROM cognitive_deferred_decisions").fetchone()[0], "waiting")


class FairnessReadbackTests(unittest.TestCase):
    def test_later_nomination_cannot_modify_prior_history(self):
        with sqlite3.connect(":memory:") as con:
            con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
            con.executescript(fairness.DDL)
            con.execute("BEGIN IMMEDIATE")
            now = fairness_fixture.NOW
            fairness.nominate(con, [fairness_fixture.row("a", 1)], now)
            con.execute(
                "CREATE TRIGGER change_prior AFTER INSERT ON cognitive_fair_review_nominations "
                "WHEN NEW.cycle_id='b' BEGIN UPDATE cognitive_fair_review_nominations "
                "SET created_at='2025-12-31T23:59:59+00:00' WHERE cycle_id='a'; END"
            )
            with self.assertRaisesRegex(ValueError, "history_changed"):
                fairness.nominate(con, [fairness_fixture.row("b", 2)], now)
            self.assertEqual(con.execute("SELECT cycle_id,created_at FROM cognitive_fair_review_nominations").fetchall(),
                             [("a", now.isoformat())])
