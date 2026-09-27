import hashlib
import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

import server_runtime
from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
from services.fabric.msc_memory_fabric import MemoryFabricStore


class MemoryRuntimeApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.integrated = server_runtime.cognitive.integrated
        cls.original_memory = cls.integrated.MEMORY_STORE
        cls.temp = tempfile.TemporaryDirectory()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), server_runtime.H)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.host, cls.port = cls.server.server_address

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        cls.integrated.MEMORY_STORE = cls.original_memory
        cls.temp.cleanup()

    def setUp(self):
        root = Path(self.temp.name) / self._testMethodName
        root.mkdir(parents=True, exist_ok=True)
        self.fabric = ExpandedCognitiveFabricStore(root / "fabric.sqlite3")
        self.memory = MemoryFabricStore(root / "memory.sqlite3", self.fabric)
        self.integrated.MEMORY_STORE = self.memory

    def request(self, method, path, body=None):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        raw = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Content-Type": "application/json"} if raw is not None else {}
        conn.request(method, path, body=raw, headers=headers)
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8") or "{}")
        conn.close()
        return response.status, payload

    def test_memory_health_and_verified_backup_are_exposed_over_runtime_api(self):
        record = self.memory.encode(
            kind="semantic",
            subject="Runtime durability",
            content="Memory durability must be observable through the operator API.",
            source_kind="unit-test",
            source_ref="runtime-memory:1",
            importance=0.9,
            confidence=0.95,
        )["memory"]

        status, health = self.request("GET", "/api/memory/health?deep=true")
        self.assertEqual(status, 200, health)
        self.assertTrue(health["ok"])
        self.assertEqual(health["content_hashes_verified"], 1)
        self.assertEqual(health["content_hash_mismatches"], [])

        status, backup_result = self.request(
            "POST",
            "/api/memory/backup",
            {"label": "runtime-api"},
        )
        self.assertEqual(status, 200, backup_result)
        backup = backup_result["backup"]
        self.assertTrue(backup["verified"])
        self.assertTrue(backup["counts_match"])
        self.assertEqual(backup["content_hash_mismatches"], [])
        self.assertEqual(backup["source_counts"], backup["backup_counts"])
        self.assertEqual(
            hashlib.sha256(Path(backup["backup_path"]).read_bytes()).hexdigest(),
            backup["sha256"],
        )

        with self.memory._connect() as con:
            copied = con.execute(
                "SELECT content_sha256 FROM memories WHERE memory_id=?",
                (record["memory_id"],),
            ).fetchone()
        self.assertEqual(copied["content_sha256"], record["content_sha256"])

    def test_deep_memory_health_fails_closed_after_content_tampering(self):
        record = self.memory.encode(
            kind="episodic",
            subject="Tamper target",
            content="Original runtime API content.",
            source_kind="unit-test",
            source_ref="runtime-memory:tamper",
        )["memory"]

        with self.memory._connect() as con:
            con.execute(
                "UPDATE memories SET content=? WHERE memory_id=?",
                ("tampered without matching hash", record["memory_id"]),
            )

        status, health = self.request("GET", "/api/memory/health?deep=true")
        self.assertEqual(status, 503, health)
        self.assertFalse(health["ok"])
        self.assertEqual(health["status"], "failed")
        self.assertEqual(
            health["content_hash_mismatches"],
            [record["memory_id"]],
        )


if __name__ == "__main__":
    unittest.main()
