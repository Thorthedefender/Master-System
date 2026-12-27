"""Disposable telemetry-only privacy and retention; no reasoning execution."""
import unittest
from unittest.mock import patch
from services.fabric import msc_private_reasoning_telemetry as t


class PrivacyRetentionTests(unittest.TestCase):
    def setUp(self):
        with t._LOCK:
            t._SAMPLES.clear()

    def tearDown(self):
        with t._LOCK:
            t._SAMPLES.clear()

    def sample(self, stamp):
        return (stamp,"core",{stage:0 for stage in t.STAGES},"incomplete")

    def test_out_of_order_expired_sample_not_retained(self):
        now=t.TTL_SECONDS+10
        with t._LOCK:
            t._SAMPLES.extend([self.sample(now-1),self.sample(0)])
        with patch.object(t.time,"monotonic",return_value=now):
            self.assertEqual(t.summary()["lanes"]["core"]["samples"],1)
        self.assertEqual(len(t._SAMPLES),1)

    def test_future_sample_held_when_clock_regresses(self):
        with t._LOCK:
            t._SAMPLES.extend([self.sample(100),self.sample(1)])
        with patch.object(t.time,"monotonic",return_value=50):
            self.assertEqual(t.summary()["lanes"]["core"]["samples"],1)
        self.assertEqual(t._SAMPLES[0][0],1)

    def test_unknown_clock_cannot_extend_retention(self):
        with t._LOCK:
            t._SAMPLES.append(self.sample(1))
        with patch.object(t.time,"monotonic",return_value=float("nan")):
            self.assertEqual(t.summary()["lanes"]["core"]["samples"],0)
        self.assertFalse(t._SAMPLES)

    def test_nonplain_lane_rejected_before_any_sample(self):
        class Label(str):
            pass
        with self.assertRaises(ValueError):
            with t.measure(Label("core")):
                pass
        self.assertFalse(t._SAMPLES)

    def test_nonplain_stage_not_retained_in_aggregate(self):
        class Label(str):
            pass
        with patch.object(t.time,"monotonic",return_value=10):
            with t.measure("core"):
                t.stage_started(Label("context"))
                stage=t._ACTIVE.get()["stage"]
                t.stage_started("synthetic-private-marker")
            report=t.summary()
        self.assertIsNone(stage)
        self.assertNotIn("synthetic-private-marker",str(report))
        self.assertNotIn("synthetic-private-marker",str(t._SAMPLES))
        self.assertFalse(report["raw_input_retained"])

    def test_existing_retention_boundary_and_capacity_remain(self):
        with patch.object(t.time,"monotonic",return_value=0):
            for _ in range(t.MAX_SAMPLES+3):
                with t.measure("core"):
                    pass
            self.assertEqual(t.summary()["lanes"]["core"]["samples"],t.MAX_SAMPLES)
        with patch.object(t.time,"monotonic",return_value=t.TTL_SECONDS):
            self.assertEqual(t.summary()["lanes"]["core"]["samples"],0)
