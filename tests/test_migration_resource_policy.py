import json
import unittest
from datetime import datetime, timezone

from services.migrations.msc_migration_resource_policy import (
    parse_resource_policy, resource_decision, scheduled_read_map,
)
from services.migrations.msc_migration_read_workers import ordered_read_map


class ResourcePolicyTests(unittest.TestCase):
    def setUp(self):
        self.config = {"timezone": "UTC", "start": "22:00", "end": "06:00",
                       "normal_workers": 1, "high_workers": 8,
                       "normal_ram_reserve_bytes": 128, "high_ram_reserve_bytes": 64,
                       "batch_size": 2}
        self.policy = parse_resource_policy(json.dumps(self.config))

    def at(self, hour, minute=0):
        return datetime(2026, 12, 15, hour, minute, tzinfo=timezone.utc)

    def decide(self, hour, minute=0, memory=1024, cpu=4):
        return resource_decision(self.policy, clock=self.at(hour, minute), items=10,
                                 bytes_per_worker=64, cpu_limit=cpu, memory_available=memory)

    def test_overnight_window_and_exclusive_end(self):
        self.assertEqual(self.decide(21, 59)["mode"], "NORMAL")
        self.assertEqual(self.decide(22)["mode"], "HIGH_POWER")
        self.assertEqual(self.decide(0)["mode"], "HIGH_POWER")
        self.assertEqual(self.decide(6)["mode"], "NORMAL")

    def test_cpu_and_ram_caps(self):
        self.assertEqual(self.decide(23, memory=192, cpu=8)["workers"], 2)
        self.assertEqual(self.decide(23, cpu=2)["workers"], 2)
        self.assertEqual(self.decide(12)["workers"], 1)

    def test_unknown_or_insufficient_ram_blocks(self):
        self.assertEqual(self.decide(23, memory=None)["workers"], 0)
        self.assertEqual(self.decide(23, memory=100)["workers"], 0)

    def test_no_gpu_or_reservation_claim(self):
        self.assertFalse(self.decide(23)["gpu_execution_enabled"])
        self.assertFalse(self.decide(23)["host_resources_reserved"])

    def test_disabled_policy_and_invalid_window(self):
        self.assertIsNone(parse_resource_policy(""))
        self.config["end"] = "22:00"
        with self.assertRaises(ValueError):
            parse_resource_policy(json.dumps(self.config))

    def test_rechecks_schedule_at_batch_boundary(self):
        times = iter([self.at(5, 59), self.at(6)])
        output, decisions = scheduled_read_map(lambda n: n*n, [1,2,3,4],
            policy=self.policy, clock=lambda: next(times), cpu_probe=lambda: 8,
            memory_probe=lambda: 1024, mapper=ordered_read_map, bytes_per_worker=64)
        self.assertEqual(output, [1,4,9,16])
        self.assertEqual([d["workers"] for d in decisions], [2,1])

    def test_rechecks_memory_before_next_batch(self):
        memory = iter([1024, 0])
        seen = []
        with self.assertRaisesRegex(ValueError, "blocked"):
            scheduled_read_map(lambda n: seen.append(n), [1,2,3,4],
                policy=self.policy, clock=lambda: self.at(12), cpu_probe=lambda: 4,
                memory_probe=lambda: next(memory), mapper=ordered_read_map, bytes_per_worker=64)
        self.assertEqual(seen, [1,2])


if __name__ == "__main__":
    unittest.main()
