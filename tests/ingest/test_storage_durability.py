import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from services.generation.msc_generation_store import GenerationStore  # noqa: E402
from services.identity.msc_identity_store import HumanIdentityStore  # noqa: E402
from services.learning.msc_learning_store import LearningFabricStore  # noqa: E402
from services.medical.msc_medical_store import MedicalStore  # noqa: E402
from services.migrations.msc_migration_store import MigrationStore  # noqa: E402
from services.fabric.msc_memory_fabric import MemoryFabricStore  # noqa: E402
from services.storage.msc_sqlite import sqlite_health, verify_connection_policy  # noqa: E402
import server_runtime  # noqa: E402


class DurableSqlitePolicyTests(unittest.TestCase):
    def test_master_durable_stores_share_full_sqlite_policy(self):
        with tempfile.TemporaryDirectory(prefix="msc-sqlite-policy-") as td:
            root = Path(td)
            stores = [
                HumanIdentityStore(root / "identity.sqlite3"),
                LearningFabricStore(root / "learning.sqlite3"),
                MedicalStore(root / "medical.sqlite3"),
                GenerationStore(root / "generation.sqlite3"),
                MigrationStore(root / "migration.sqlite3"),
                MemoryFabricStore(root / "memory.sqlite3"),
            ]

            for store in stores:
                with self.subTest(store=store.__class__.__name__):
                    connect = getattr(store, "connect", None) or getattr(store, "_connect")
                    con = connect()
                    try:
                        policy = verify_connection_policy(con)
                    finally:
                        con.close()
                    self.assertTrue(policy["ok"], policy)
                    self.assertEqual(policy["journal_mode"], "wal")
                    self.assertEqual(policy["synchronous"], 2)
                    self.assertTrue(policy["foreign_keys"])
                    self.assertGreaterEqual(policy["busy_timeout_ms"], 30000)

                    health = sqlite_health(store.db_path)
                    self.assertTrue(health["ok"], health)
                    self.assertEqual(health["quick_check"], ["ok"])
                    self.assertEqual(health["journal_mode"], "wal")
                    self.assertTrue(health["foreign_keys"])
                    self.assertGreater(len(health["tables"]), 0)

    def test_master_storage_health_registry_is_inspectable(self):
        report = server_runtime.storage_health_state()
        self.assertEqual(report["schema"], "MSC-STORAGE-HEALTH-1.0")
        self.assertTrue(report["read_only"])
        self.assertGreaterEqual(report["summary"]["stores"], 10)
        self.assertEqual(set(report["stores"]) >= {
            "identity",
            "learning",
            "medical",
            "generation",
            "migration",
            "memory",
            "world",
            "cognitive_fabric",
            "logic",
            "cycles",
        }, True)
        for name, item in report["stores"].items():
            with self.subTest(store=name):
                self.assertTrue(item["exists"], item)
                self.assertEqual(item["quick_check"], ["ok"], item)
                self.assertEqual(item["journal_mode"], "wal", item)

    def test_missing_database_health_fails_closed(self):
        with tempfile.TemporaryDirectory(prefix="msc-sqlite-health-") as td:
            report = sqlite_health(Path(td) / "missing.sqlite3")
            self.assertFalse(report["ok"])
            self.assertFalse(report["exists"])
            self.assertEqual(report["error"], "database_missing")


if __name__ == "__main__":
    unittest.main()
