"""Adversarial checks for the next partial-repair pass."""
import json
import unittest
from unittest.mock import patch
from services.fabric import (
    msc_autonomy_budget as budget,
    msc_autonomy_modes as modes,
    msc_autonomy_pause as admission,
    msc_autonomy_review_leases as leases,
    msc_autonomy_resource_admission as resources,
    msc_autonomy_health_diagnosis as health,
    msc_decision_feedback as feedback,
    msc_deferred_decisions as queue,
    msc_source_withdrawal as withdrawal,
    msc_priority_policy as priority,
    msc_plan_resources as plan_resources,
    msc_reasoning_acceptance as reasoning,
    msc_evidence_sufficiency as evidence,
)
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_context_manifest import ContextHold
from tests import (
    test_pr37_autonomy_budget as budget_fixture,
    test_pr37_autonomy_modes as mode_fixture,
    test_pr37_autonomy_emergency_stop as emergency_fixture,
    test_pr37_autonomy_review_leases as lease_fixture,
    test_pr37_autonomy_resource_admission as resources_fixture,
    test_pr37_autonomy_health_diagnosis as health_fixture,
    test_pr37_decision_feedback as feedback_fixture,
    test_pr37_deferred_decisions as queue_fixture,
    test_pr37_source_withdrawal_batch as withdrawal_fixture,
    test_pr37_reasoning_acceptance as reasoning_fixture,
    test_pr37_priority_policy as priority_fixture,
    test_pr37_plan_resources as plan_fixture,
)


class BudgetReceiptTests(unittest.TestCase):
    setUp = budget_fixture.BudgetTests.setUp
    open = budget_fixture.BudgetTests.open
    charge = budget_fixture.BudgetTests.charge

    def test_resealed_extra_budget_authority_rejected(self):
        receipt = self.open()
        receipt["worker_claim_allowed"] = True
        receipt["budget_sha256"] = digest({k: v for k, v in receipt.items() if k != "budget_sha256"})
        self.con.execute("UPDATE cognitive_autonomy_budgets SET receipt_json=?", (json.dumps(receipt),))
        with self.assertRaisesRegex(ValueError, "receipt_invalid"):
            budget.load(self.con, "run")

    def test_duplicate_debit_key_rejected(self):
        self.open()
        receipt = self.charge("a")["receipt"]
        raw = '{"refundable":true,' + json.dumps(receipt)[1:]
        self.con.execute("UPDATE cognitive_autonomy_budget_debits SET receipt_json=?", (raw,))
        with self.assertRaises(ValueError):
            budget.load(self.con, "run")


class ModeReceiptTests(unittest.TestCase):
    setUp = mode_fixture.AutonomyModeTests.setUp

    def test_duplicate_mode_fields_fail_closed(self):
        self.con.execute("BEGIN IMMEDIATE")
        g = mode_fixture.grant()
        receipt = mode_fixture.change(self.con, g)
        raw = '{"mode":"SCOPED_EXECUTE",' + json.dumps(receipt)[1:]
        self.con.execute("UPDATE cognitive_autonomy_modes SET receipt_json=?", (raw,))
        self.assertEqual(modes.status(self.con, environ=mode_fixture.env(g), now=mode_fixture.NOW)["effective_mode"], "OFF")
        with self.assertRaises(ValueError):
            modes.stored(self.con)


class AdmissionTests(unittest.TestCase):
    setUp = emergency_fixture.EmergencyStopTests.setUp
    grant = emergency_fixture.EmergencyStopTests.grant
    engage = emergency_fixture.EmergencyStopTests.engage

    def test_duplicate_admission_field_cannot_hide_stop_state(self):
        receipt = admission.pause(self.con, 0, 0, self.now)
        raw = '{"state":"OPEN",' + json.dumps(receipt)[1:]
        self.con.execute("UPDATE cognitive_autonomy_admission_controls SET receipt_json=?", (raw,))
        with self.assertRaises(ValueError):
            admission.load(self.con)

    def test_policy_loss_during_stop_write_rolls_back(self):
        g, env = self.grant()
        from services.fabric import msc_autonomy_emergency_stop as emergency
        real = emergency.policy
        calls = 0
        def changed(environ):
            nonlocal calls
            calls += 1
            return real(environ) if calls == 1 else []
        with patch.object(emergency, "policy", side_effect=changed):
            with self.assertRaisesRegex(PermissionError, "grant_changed"):
                self.engage(g, env)
        self.assertEqual(admission.load(self.con)["state"], "OPEN")
        self.assertIsNone(self.con.execute("SELECT revision FROM cognitive_autonomy_emergency_latch").fetchone())


class LeaseReceiptTests(unittest.TestCase):
    setUp = lease_fixture.LeaseTests.setUp
    claim = lease_fixture.LeaseTests.claim

    def test_resealed_extra_lease_authority_rejected(self):
        r = self.claim()["lease"]
        r["dispatch_authorized"] = True
        r["lease_sha256"] = digest({k: v for k, v in r.items() if k != "lease_sha256"})
        self.con.execute("UPDATE cognitive_autonomy_review_leases SET receipt_json=?", (json.dumps(r),))
        with self.assertRaises(ValueError):
            leases.load(self.con, r["task_id"])


class CapacityTests(unittest.TestCase):
    setUp = resources_fixture.ResourceTests.setUp

    def test_measurement_cannot_hide_changed_occupied_inventory(self):
        with patch.object(resources, "occupied", side_effect=[set(), {"unexpected"}]), patch.object(resources, "measure", return_value=resources_fixture.RESOURCE_SAMPLE):
            with self.assertRaisesRegex(PermissionError, "inventory_changed"):
                resources.inspect(self.con, self.now)


class HealthTests(unittest.TestCase):
    setUp = health_fixture.HealthDiagnosisTests.setUp
    record = health_fixture.HealthDiagnosisTests.record

    def test_measurement_cannot_change_control_mid_probe(self):
        def mutate(con):
            admission.pause(con, 0, 0, self.now)
            return self.bad
        with patch.object(health.resources, "measure", side_effect=mutate):
            with self.assertRaises(PermissionError):
                health.record(self.con, self.now, environ=self.e)
        self.assertEqual(admission.load(self.con)["state"], "OPEN")
        self.assertIsNone(health.load(self.con))


class FeedbackTests(unittest.TestCase):
    setUp = feedback_fixture.FeedbackTests.setUp
    observation = feedback_fixture.FeedbackTests.observation

    def test_feedback_write_cannot_erase_native_observation(self):
        original = self.observation("unknown")
        self.con.execute("CREATE TRIGGER erase_observation AFTER INSERT ON cognitive_decision_feedback_receipts BEGIN DELETE FROM cognitive_effect_divergences; END")
        with self.assertRaisesRegex(ValueError, "source_changed"):
            feedback.observed(self.con, self.c, original, "2026-01-01T00:00:00+00:00")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_effect_divergences").fetchone()[0], 1)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_decision_feedback_receipts").fetchone()[0], 0)


class QueueReadbackTests(unittest.TestCase):
    setUp = queue_fixture.QueueTests.setUp

    def test_event_write_cannot_erase_prior_wake(self):
        queue.enqueue(self.con, self.old, self.review, queue_fixture.NOW)
        self.con.execute("CREATE TRIGGER corrupt_wake AFTER INSERT ON cognitive_deferred_native_wake_events BEGIN UPDATE cognitive_deferred_decisions SET status='waiting',wake_json=NULL; END")
        with self.assertRaisesRegex(ValueError, "result_changed"):
            queue.native_wake_batch(self.con, self.new, self.new_review, queue_fixture.NOW)
        self.assertEqual(self.con.execute("SELECT count(*) FROM cognitive_deferred_native_wake_events").fetchone()[0], 0)
        self.assertEqual(self.con.execute("SELECT status FROM cognitive_deferred_decisions").fetchone()[0], "waiting")


class SourceRegistryTests(unittest.TestCase):
    setUp = withdrawal_fixture.WithdrawalBatchTests.setUp

    def test_unrelated_missing_tombstone_blocks_new_withdrawal(self):
        withdrawal.withdraw(self.con, **self.entries[0], now=self.now, environ=self.env)
        self.con.execute("DELETE FROM cognitive_source_withdrawal_tombstones")
        with self.assertRaises(ContextHold):
            withdrawal.withdraw(self.con, **self.entries[1], now=self.now, environ=self.env)
        self.assertIsNone(withdrawal.load(self.con, self.keys[1]))


class ReasoningLatencyTests(unittest.TestCase):
    setUp = reasoning_fixture.ReasoningAcceptanceTests.setUp

    def test_single_slow_tail_does_not_pass_fast_median(self):
        row = self.b["rows"][0]
        row["max_ms"] = 7
        receipt = reasoning.compare(self.c, self.a, self.b)
        self.assertIn(row["id"], receipt["case_latency_regressions"])
        self.assertFalse(receipt["synthetic_gate_passed"])


class InputValidationTests(unittest.TestCase):
    def test_nested_metrics_cannot_claim_dispatch_authority(self):
        row = priority_fixture.row("bounded_plan", .5)
        row["metrics"]["dispatch_allowed"] = True
        with self.assertRaises(ValueError):
            priority.ordered([row])

    def test_empty_resource_aggregate_is_held(self):
        receipt = plan_resources.aggregate([], plan_fixture.v(10), {})
        self.assertFalse(receipt["fits_reported_envelope"])
        self.assertTrue(receipt["review_hold"])

    def test_invalid_provenance_row_not_silently_ignored(self):
        with self.assertRaises(ValueError):
            evidence.source_diversity({"items": [None]})
