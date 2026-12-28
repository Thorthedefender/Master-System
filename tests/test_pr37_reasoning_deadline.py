import sys
import unittest
from unittest.mock import patch
from services.fabric.msc_reasoning_deadline import deadline_scope,enter_stage,checkpoint,remaining,ReasoningTimeout,run_worker,active
from services.fabric.msc_rule_revision_replay import pin,compute,_compute

class ReasoningDeadlineTests(unittest.TestCase):
    def test_expired_stage_incomplete_receipt(self):
        with patch("services.fabric.msc_reasoning_deadline.time.monotonic",side_effect=[0,0,31]):
            with deadline_scope():
                enter_stage("inference")
                with self.assertRaises(ReasoningTimeout) as ctx:
                    checkpoint()
        receipt=ctx.exception.receipt()
        self.assertEqual(receipt["stage"],"inference")
        self.assertFalse(receipt["automatic_retry_allowed"])
        self.assertFalse(receipt["candidate_completed"])

    def test_nested_scope_cannot_extend_total(self):
        with deadline_scope(total_seconds=2):
            with deadline_scope(total_seconds=100):
                self.assertLessEqual(remaining(),2)
        self.assertFalse(active())

    def test_slow_worker_killed_and_reaped(self):
        with deadline_scope(total_seconds=.1):
            enter_stage("inference")
            with self.assertRaises(ReasoningTimeout):
                run_worker([sys.executable,"-c","import time; time.sleep(5)"],b"")

    def test_worker_failure_is_not_fallback(self):
        with deadline_scope(total_seconds=5):
            enter_stage("verification")
            with self.assertRaisesRegex(ValueError,"reasoning_worker_failed"):
                run_worker([sys.executable,"-c","raise SystemExit(2)"],b"")

    def test_real_worker_matches_local_pure_replay(self):
        s=pin({"a":True},[],8,{"a"},None,True)
        expected=_compute(s)
        with deadline_scope(total_seconds=10):
            enter_stage("inference")
            self.assertEqual(compute(s),expected)

    def test_scope_restored_after_error(self):
        with self.assertRaises(RuntimeError):
            with deadline_scope():
                raise RuntimeError("test")
        self.assertFalse(active())
