import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

from services.system.msc_master_readiness import BootReadiness, check_local_stores


class MasterReadinessTests(unittest.TestCase):
    def test_missing_empty_valid_and_corrupt_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "master.db"
            gate = BootReadiness("server", tmp)
            gate.start()
            self.assertFalse(gate.allows_local_mutation())
            self.assertEqual(gate.snapshot()["stores"][0]["status"], "missing")
            self.assertFalse(path.exists())
            path.touch()
            self.assertEqual(check_local_stores("server", tmp)[0]["status"], "empty_schema")
            with sqlite3.connect(path) as con:
                con.execute("CREATE TABLE fixture(id INTEGER)")
            good = BootReadiness("server", tmp)
            good.start()
            self.assertTrue(good.allows_local_mutation())
            self.assertFalse(good.report()["full_readiness_verified"])
            good.stop()
            self.assertFalse(good.allows_local_mutation())
            path.write_bytes(b"not a database")
            self.assertEqual(check_local_stores("server", tmp)[0]["status"], "unavailable")

    def test_timeout_late_result_cannot_open_gate(self):
        entered, release = threading.Event(), threading.Event()
        def check(*args):
            entered.set()
            release.wait(2)
            return [{"store": "master.db", "status": "schema_readable"}]
        gate = BootReadiness("server", ".", checker=check)
        gate.start(timeout=.05)
        try:
            self.assertTrue(entered.wait(1))
            self.assertEqual(gate.snapshot()["reason"], "local_store_check_timeout")
            self.assertFalse(gate.allows_local_mutation())
        finally:
            release.set()
        self.assertFalse(gate.allows_local_mutation())

    def test_missing_required_external_dependency_not_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            gate = BootReadiness("server_runtime", tmp)
            gate.start()
            report = gate.report(environ={"MASTER_INGEST_URL": "", "MASTER_SANDBOX_URL": "",
                                          "MSC_CONNECTOR_INTERNAL_URL": ""})
            self.assertFalse(report["required_dependencies_healthy"])
            self.assertFalse(report["external_dispatch_verified"])
            self.assertEqual({row["id"] for row in report["dependency_concerns"]},
                             {"msc-ingest-node", "msc-receipt-sandbox"})
