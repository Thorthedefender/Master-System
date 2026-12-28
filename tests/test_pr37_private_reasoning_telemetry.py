import unittest
from unittest.mock import patch
from services.fabric import msc_private_reasoning_telemetry as t
from services.fabric.msc_reasoning_deadline import ReasoningTimeout

def fixture():
    return {"cycle":{"contradiction_graph":{"count":0},"evidence":{"multi_goal_context":{"conflicts":[]},
        "missing_information":{"prerequisites_unresolved":False},"abstention":{"candidate_review_permitted":True}}}}

class PrivateTelemetryTests(unittest.TestCase):
    def setUp(self):
        with t._LOCK:
            t._SAMPLES.clear()
    def tearDown(self):
        with t._LOCK:
            t._SAMPLES.clear()
    def test_stage_durations_and_success(self):
        with patch.object(t.time,"monotonic",side_effect=[0,1,3,6,7]):
            with t.measure("core"):
                t.stage_started("context")
                t.stage_started("inference")
                t.completed(fixture())
            s=t.summary()["lanes"]["core"]
        self.assertEqual(s["stage_durations"]["context"]["total_ms"],2000)
        self.assertEqual(s["stage_durations"]["inference"]["total_ms"],3000)
        self.assertEqual(s["outcome_counts"],{"candidate_review_only":1})
    def test_secret_exception_and_invalid_stage_not_echoed(self):
        marker="private-marker-099"
        with self.assertRaises(ValueError):
            with t.measure("core"):
                t.stage_started(marker)
                raise ValueError(marker)
        self.assertNotIn(marker,str(t.summary()))
        self.assertNotIn(marker,str(t._SAMPLES))
        self.assertEqual(t.summary()["lanes"]["core"]["outcome_counts"],{"verification_failed":1})
    def test_nested_lanes_restore_parent(self):
        with t.measure("executive"):
            t.stage_started("context")
            with t.measure("core"):
                t.stage_started("inference")
                t.completed(fixture())
            t.stage_started("verification")
            t.completed(fixture())
        self.assertEqual(t.summary()["lanes"]["core"]["samples"],1)
        self.assertEqual(t.summary()["lanes"]["executive"]["samples"],1)
    def test_timeout_classified_without_details(self):
        with self.assertRaises(ReasoningTimeout):
            with t.measure("core"):
                raise ReasoningTimeout("verification")
        self.assertEqual(t.summary()["lanes"]["core"]["outcome_counts"],{"timeout":1})
    def test_retention_expiry(self):
        with patch.object(t.time,"monotonic",return_value=0):
            with t.measure("core"):
                pass
        with patch.object(t.time,"monotonic",return_value=t.TTL_SECONDS):
            self.assertEqual(t.summary()["lanes"]["core"]["samples"],0)
    def test_bounded_samples(self):
        for _ in range(t.MAX_SAMPLES+3):
            with t.measure("core"):
                pass
        self.assertEqual(t.summary()["lanes"]["core"]["samples"],t.MAX_SAMPLES)
