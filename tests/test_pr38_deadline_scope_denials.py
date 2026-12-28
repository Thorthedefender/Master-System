import unittest
from unittest.mock import patch
from services.fabric.msc_reasoning_deadline import deadline_scope,enter_stage,remaining,active,STAGE_SECONDS

class DeadlineScopeDenials(unittest.TestCase):
    def test_invalid_deadline_rejected_before_scope(self):
        for seconds in (False,float("nan"),float("inf"),0,-1):
            with self.assertRaisesRegex(ValueError,"invalid_reasoning_deadline"):
                with deadline_scope(total_seconds=seconds):
                    self.fail("invalid scope admitted")
            self.assertFalse(active())

    def test_nested_scope_cannot_extend_active_stage(self):
        with patch("services.fabric.msc_reasoning_deadline.time.monotonic",return_value=0):
            with deadline_scope():
                enter_stage("context")
                with deadline_scope(total_seconds=90):
                    self.assertLessEqual(remaining(),20)

    def test_policy_caps_immutable_and_total_clamped(self):
        with self.assertRaises(TypeError):
            STAGE_SECONDS["context"]=120
        with patch("services.fabric.msc_reasoning_deadline.time.monotonic",return_value=0):
            with deadline_scope(total_seconds=120):
                self.assertLessEqual(remaining(),90)

    def test_repeated_stage_cannot_extend_existing_deadline(self):
        with patch("services.fabric.msc_reasoning_deadline.time.monotonic",return_value=0) as clock:
            with deadline_scope():
                enter_stage("context")
                clock.return_value=10
                enter_stage("context")
                self.assertLessEqual(remaining(),10)
