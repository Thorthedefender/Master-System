"""Disposable native journal review; no real runtime or repair."""
from contextlib import closing
import sqlite3
import unittest
from services.system.msc_master_lifecycle import LifecycleCoordinator, unmanaged_lifecycle
import test_pr51_lifecycle_fault_correlation as fixture

class LifecycleEscalationReviewTests(unittest.TestCase):
    setUp = fixture.LifecycleFaultCorrelationTests.setUp
    fault = fixture.LifecycleFaultCorrelationTests.fault

    def review(self, life):
        return life.snapshot()["timeline"]["escalation_review"]

    def assert_held(self, report):
        self.assertFalse(report["complete_history"])
        self.assertFalse(report["live_status_verified"])
        self.assertIsNone(report["repair_attempts"])
        self.assertFalse(report["recovery_authorized"])
        self.assertFalse(report["execution_performed"])
        self.assertFalse(report["grants_authority"])
        for op in report["operations"] or []:
            self.assertIsNone(op["repair_attempts"])
            self.assertFalse(op["recovery_verified"])
            self.assertIsNone(op["recovery_preview"]["selected_action"])
            self.assertEqual(op["recovery_preview"]["status"], "held")

    def test_native_fault_has_exact_blocker_steps_and_prerequisite(self):
        life=self.fault()
        before=self.path.read_bytes()
        report=self.review(life)
        op=report["operations"][0]
        self.assertEqual(op["generation"],life.generation)
        self.assertEqual(op["latest_sampled_stage"],"interrupted")
        self.assertEqual([r["reason"] for r in op["blocker_receipts"]],["serve_failed","serve_failed"])
        self.assertEqual([r["stage"] for r in op["recorded_lifecycle_steps"]],["interrupted","draining","running","booting"])
        self.assertEqual(op["unverified_prerequisites"],["service_diagnostic_review_required"])
        self.assertEqual(self.path.read_bytes(),before)
        self.assert_held(report)

    def test_degraded_then_clean_stop_is_historical_not_recovered(self):
        life=LifecycleCoordinator(self.root,"server")
        life.start(False,reason="required_local_store_unavailable")
        op=self.review(life)["operations"][0]
        self.assertEqual(op["latest_sampled_stage"],"degraded")
        self.assertEqual(op["unverified_prerequisites"],["required_store_availability_review_required"])
        life.begin_drain()
        life.finish(worker_stopped=True,timeout=0)
        report=self.review(life)
        op=report["operations"][0]
        self.assertEqual(op["latest_sampled_stage"],"stopped")
        self.assertEqual(op["review_disposition"],"historical_review_required")
        self.assert_held(report)

    def test_combined_timeout_has_distinct_evidence_requirements(self):
        life=LifecycleCoordinator(self.root,"server")
        life.start(True)
        self.assertTrue(life.admit())
        life.begin_drain()
        life.finish(worker_stopped=False,timeout=0)
        report=self.review(life)
        op=report["operations"][0]
        self.assertEqual(op["unverified_prerequisites"],["request_drain_evidence_required","worker_stop_evidence_required"])
        self.assertEqual(op["blocker_receipts"][0]["reason"],"request_and_worker_timeout")
        self.assert_held(report)

    def test_separate_generation_and_corrupt_rows_not_conflated(self):
        first=self.fault("bind_failed")
        second=self.fault("serve_failed")
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute("UPDATE master_lifecycle_journal SET reason='private marker' WHERE generation=? AND stage='draining'",(second.generation,))
        report=self.review(second)
        self.assertEqual(report["status"],"partial")
        self.assertEqual([o["generation"] for o in report["operations"]],[second.generation,first.generation])
        self.assertNotIn("private marker",str(report))
        self.assertEqual(len(report["operations"][0]["recorded_lifecycle_steps"]),3)
        self.assert_held(report)

    def test_unmanaged_missing_and_observed_empty_are_distinct(self):
        life=LifecycleCoordinator(self.root,"server")
        report=self.review(life)
        self.assertEqual(report["status"],"sampled")
        self.assertEqual(report["operations"],[])
        self.path.rename(self.root/"retained.db")
        report=self.review(life)
        self.assertEqual(report["status"],"unavailable")
        self.assertIsNone(report["operations"])
        self.assertFalse(self.path.exists())
        self.assertEqual(unmanaged_lifecycle("server")["timeline"]["escalation_review"]["status"],"unavailable")
        self.assert_held(report)

    def test_recovered_unclean_generation_provides_evidence_gate_not_claim(self):
        self.fault()
        life=LifecycleCoordinator(self.root,"server")
        report=self.review(life)
        op=report["operations"][0]
        self.assertEqual(op["latest_sampled_stage"],"booting")
        self.assertEqual(op["unverified_prerequisites"],["prior_generation_reconciliation_evidence_required"])
        self.assert_held(report)
