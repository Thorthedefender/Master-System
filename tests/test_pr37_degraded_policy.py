import tempfile
import unittest
from pathlib import Path

from services.system.msc_master_degraded_policy import independent_world_read, proxy_write_held
from services.fabric.msc_world_model import WorldModelStore


class DegradedPolicyTests(unittest.TestCase):
    def test_independent_world_read_requires_known_schema_and_present_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            boot = {"stage": "degraded", "stores": [
                {"store": "world-model.sqlite3", "status": "schema_readable"},
                {"store": "master.db", "status": "unavailable"}]}
            self.assertFalse(independent_world_read("server_integrated", root, boot))
            world = WorldModelStore(root / "world-model.sqlite3")
            world.observe(kind="service", name="fixture", state={"ok": True})
            self.assertTrue(independent_world_read("server_integrated", root, boot))
            self.assertFalse(independent_world_read("server", root, boot))
            self.assertEqual(world.state()["summary"]["entities"], 1)
            boot["stage"] = "stopping"
            self.assertFalse(independent_world_read("server_integrated", root, boot))

    def test_failed_peer_does_not_block_other_peer_or_read(self):
        evidence = {"components": [
            {"id": "msc-ingest-node", "reachability": "unreachable", "health": "unknown"},
            {"id": "msc-receipt-sandbox", "reachability": "reachable", "health": "healthy"}]}
        self.assertTrue(proxy_write_held("POST", "ingest", evidence))
        self.assertTrue(proxy_write_held("DELETE", "ingest", evidence))
        self.assertFalse(proxy_write_held("GET", "ingest", evidence))
        self.assertFalse(proxy_write_held("POST", "sandbox", evidence))
        self.assertFalse(proxy_write_held("POST", "ingest", {"components": []}))
