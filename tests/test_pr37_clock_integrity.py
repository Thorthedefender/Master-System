import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from services.system.msc_clock_integrity import utc_timestamp, peer_clock_report
from services.fabric.msc_observation_freshness import ObservationFreshness
from services.fabric.msc_cognitive_cycle import CognitiveCycleEngine
from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
from services.fabric.msc_logic_rules import LogicRuleStore


class ClockIntegrityTests(unittest.TestCase):
    def test_peer_skew_and_naive_time(self):
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.assertEqual(utc_timestamp("2026-01-01T01:00:00+01:00"), start)
        with self.assertRaises(ValueError):
            utc_timestamp("2026-01-01T00:00:00")
        report = peer_clock_report("Thu, 01 Jan 2026 00:01:00 GMT", start,
                                   start + timedelta(seconds=1), 1)
        self.assertEqual(report["status"], "skew_suspected")
        self.assertFalse(report["peer_identity_verified"])
        self.assertEqual(peer_clock_report(None, start, start, 0)["status"], "unknown")

    def test_backward_wall_clock_holds_receipt(self):
        wall = [datetime(2026, 1, 1, tzinfo=timezone.utc)]
        mono = [0.]
        cache = ObservationFreshness(monotonic=lambda: mono[0], wall=lambda: wall[0])
        row = {"updated_at": (wall[0] - timedelta(seconds=30)).isoformat()}
        cache.record("x", row)
        wall[0] -= timedelta(seconds=1)
        mono[0] += 1
        self.assertEqual(cache.classify("x", row, "service")["status"], "clock_discontinuity")

    def test_native_order_ignores_equal_and_backward_timestamps(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            engine = CognitiveCycleEngine(root / "cycles.db",
                ExpandedCognitiveFabricStore(root / "fabric.db"), LogicRuleStore(root / "logic.db"))
            with patch("services.fabric.msc_cognitive_cycle._now", return_value="2026-01-02T00:00:00+00:00"):
                first = engine.run(goal="first")["cycle"]
                second = engine.run(goal="second")["cycle"]
            with patch("services.fabric.msc_cognitive_cycle._now", return_value="2026-01-01T00:00:00+00:00"):
                third = engine.run(goal="third")["cycle"]
                feedback = engine.feedback(cycle_id=third["cycle_id"], outcome="fixture", score=0)
            self.assertEqual([row["cycle_id"] for row in engine.recent(3)],
                             [third["cycle_id"], second["cycle_id"], first["cycle_id"]])
            self.assertGreater(feedback["causal_order"]["sequence"], third["causal_order"]["sequence"])
            self.assertEqual([x["phase_sequence"] for x in third["trace"]], list(range(1, len(third["trace"])+1)))
