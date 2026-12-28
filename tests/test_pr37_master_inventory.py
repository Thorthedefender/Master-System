import tempfile
import threading
import time
import unittest
from pathlib import Path

from services.system.msc_master_inventory import ProbeCache, component_inventory


class MasterInventoryTests(unittest.TestCase):
    def test_missing_disabled_placeholder_and_present_are_distinct(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "master.db").touch()
            report = component_inventory("server_runtime", root, environ={
                "MASTER_INGEST_URL": "", "MASTER_SANDBOX_URL": "", "MSC_CONNECTOR_INTERNAL_URL": ""})
            rows = {row["id"]: row for row in report["components"]}
            self.assertEqual(rows["master.db"]["storage"], "present")
            self.assertEqual(rows["master.db"]["health"], "unknown")
            self.assertEqual(rows["world-model.sqlite3"]["storage"], "missing")
            self.assertEqual(rows["msc-ingest-node"]["reachability"], "disabled")
            self.assertFalse(rows["ai-lab-future"]["implemented"])
            self.assertFalse(report["grants_authority"])

    def test_single_flight_and_stale_evidence(self):
        calls = []
        started = threading.Event()
        release = threading.Event()
        now = [0.0]
        def probe(base):
            calls.append(base)
            started.set()
            release.wait(2)
            return "unreachable", "unknown"
        cache = ProbeCache(probe, lambda: now[0])
        name = "msc-ingest-node"
        base = "http://fixture"
        self.assertEqual(cache.observe(name, base)["reachability"], "unknown")
        self.assertTrue(started.wait(1))
        for _ in range(20):
            cache.observe(name, base)
        self.assertEqual(calls, [base])
        release.set()
        deadline = time.monotonic() + 2
        while cache.observe(name, base)["reachability"] == "unknown" and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertEqual(cache.observe(name, base)["reachability"], "unreachable")
        now[0] = 31
        self.assertEqual(cache.observe(name, base)["reachability"], "unknown")
        self.assertEqual(cache.observe(name, "http://changed")["health"], "unknown")
