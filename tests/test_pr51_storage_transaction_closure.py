"""PR37-031/034 declared local storage acceptance: synthetic SQLite only.

Native server/cognitive source is parsed as text, never imported or executed.
No real host, account, external I/O, or deployment is involved.
"""
import ast
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from services.system.msc_cross_store_snapshot import CORE, EXECUTIVE, capture, partial_read, store_available
from services.system.msc_master_startup_migrations import BASE, LIFECYCLE, PROXY, MigrationError, apply_startup_migrations

ROOT = Path(__file__).resolve().parents[1]


def tree(path):
    return ast.parse((ROOT / path).read_text(encoding="utf-8"))


def methods(path, class_name, method):
    cls = next(n for n in tree(path).body if isinstance(n, ast.ClassDef) and n.name == class_name)
    return next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == method)


def calls(node, name):
    return [n for n in ast.walk(node) if isinstance(n, ast.Call)
            and isinstance(n.func, ast.Name) and n.func.id == name]


def state_method(path):
    classes = [n for n in tree(path).body if isinstance(n, ast.ClassDef)]
    matches = [n for cls in classes for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "state"]
    return next(n for n in matches if calls(n, "partial_read"))


def seed(root, names=CORE):
    for name in names:
        with closing(sqlite3.connect(root / name)) as connection, connection:
            connection.execute("CREATE TABLE fixture (value INTEGER)")
            connection.execute("INSERT INTO fixture VALUES (1)")
            if name == "world-model.sqlite3":
                connection.execute("CREATE TABLE world_snapshot_revision(singleton INTEGER PRIMARY KEY, revision INTEGER)")
                connection.execute("INSERT INTO world_snapshot_revision VALUES (1,7)")


def checkpoints(path):
    with closing(sqlite3.connect(path)) as connection:
        return connection.execute("SELECT * FROM master_startup_migration ORDER BY migration_id").fetchall()


class Transaction031Tests(unittest.TestCase):
    def test_031_all_declared_executive_stores_have_bounded_observations(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            seed(root, CORE + EXECUTIVE)
            result = capture(root, lambda: {"ok": True, "summary": {"fixture": 9}}, executive=True)
            receipt = result["snapshot_consistency"]
            self.assertEqual([row["store"] for row in receipt["stores"]], list(CORE + EXECUTIVE))
            for row in receipt["stores"]:
                self.assertEqual(row["status"], "no_change_observed")
                self.assertEqual(row["before"], row["after"])
                self.assertIsInstance(row["before"]["data_version"], int)
                self.assertIsInstance(row["before"]["schema_version"], int)
            world = next(r for r in receipt["stores"] if r["store"] == "world-model.sqlite3")
            self.assertEqual(world["before"]["native_revision"], 7)
            self.assertFalse(receipt["cross_store_atomic"])
            self.assertFalse(receipt["global_revision_verified"])
            self.assertEqual(receipt["version_scope"], "same_connection_observation_window")
            self.assertFalse(receipt["automatic_retry_performed"])
            self.assertFalse(receipt["grants_authority"])

    def test_031_native_world_revision_and_schema_changes_require_reconciliation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            seed(root)
            def reader():
                with closing(sqlite3.connect(root / CORE[2])) as connection, connection:
                    connection.execute("UPDATE world_snapshot_revision SET revision=8")
                with closing(sqlite3.connect(root / CORE[0])) as connection, connection:
                    connection.execute("CREATE TABLE fixture_added (value INTEGER)")
                return {"ok": True}
            receipt = capture(root, reader)["snapshot_consistency"]
            world = next(r for r in receipt["stores"] if r["store"] == CORE[2])
            self.assertEqual(world["after"]["native_revision"], 8)
            self.assertNotEqual(receipt["stores"][0]["before"]["schema_version"],
                                receipt["stores"][0]["after"]["schema_version"])
            self.assertEqual(receipt["status"], "changed_during_read")
            self.assertTrue(receipt["reconciliation_required"])
            self.assertFalse(receipt["cross_store_atomic"])

    def test_031_replaced_fixture_file_marks_observation_changed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            seed(root)
            replacement = root / "replacement.sqlite3"
            with closing(sqlite3.connect(replacement)) as connection, connection:
                connection.execute("CREATE TABLE fixture(value INTEGER)")
            def reader():
                replacement.replace(root / CORE[0])
                return {"ok": True}
            receipt = capture(root, reader)["snapshot_consistency"]
            self.assertEqual(receipt["stores"][0]["status"], "store_replaced")
            self.assertTrue(receipt["change_observed"])
            self.assertTrue(receipt["reconciliation_required"])
            self.assertFalse(receipt["global_revision_verified"])

    def test_031_partial_and_changed_are_distinct_and_scope_resets(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            seed(root, CORE + EXECUTIVE)
            missing = root / EXECUTIVE[0]
            missing.unlink()
            def reader():
                failures = []
                self.assertFalse(store_available("attention"))
                self.assertIsNone(partial_read("attention", lambda: self.fail("missing reader called"), failures))
                with closing(sqlite3.connect(root/CORE[0])) as connection, connection:
                    connection.execute("INSERT INTO fixture VALUES (2)")
                return {"ok": True, "summary": {"available": 2}, "_snapshot_read_failures": failures}
            result = capture(root, reader, executive=True)
            receipt = result["snapshot_consistency"]
            self.assertTrue(receipt["partial"])
            self.assertTrue(receipt["change_observed"])
            self.assertEqual(receipt["status"], "partial")
            self.assertEqual(result["summary"], {"available": 2})
            self.assertFalse(missing.exists())
            self.assertTrue(store_available("attention"))

    def test_031_native_get_composition_is_wired_to_the_declared_receipt(self):
        integrated = methods("server_integrated.py", "H", "do_GET")
        executive = methods("server_attention_integrated.py", "H", "do_GET")
        self.assertIn("capture(master.STATE_DIR, CYCLE_ENGINE.state)", [ast.unparse(c) for c in calls(integrated, "capture")])
        self.assertIn("capture(integrated.master.STATE_DIR, COGNITIVE_RUNTIME.state, executive=True)",
                      [ast.unparse(c) for c in calls(executive, "capture")])
        cycle = state_method("services/fabric/msc_cognitive_cycle.py")
        runtime = state_method("services/fabric/msc_cognitive_runtime.py")
        self.assertIn("store_available('brain')", [ast.unparse(c) for c in calls(cycle, "store_available")])
        self.assertEqual({c.args[0].value for c in calls(cycle, "partial_read")}, {"memory_v2", "world_model"})
        self.assertEqual({c.args[0].value for c in calls(runtime, "partial_read")},
                         {"brain", "attention", "curiosity", "conflicts", "decisions", "homeostasis", "skills"})


class Transaction034Tests(unittest.TestCase):
    def test_034_subset_then_full_registry_keeps_prior_checkpoint_rows(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "master.db"
            first = apply_startup_migrations(path, (BASE,), allow_create=True)
            self.assertEqual(first["applied"], [BASE])
            second = apply_startup_migrations(path, (PROXY,))
            self.assertEqual(second["applied"], ["master.proxy-revision.v1", PROXY])
            previous = checkpoints(path)
            final = apply_startup_migrations(path, (LIFECYCLE, PROXY))
            self.assertEqual(final["applied"], ["master.lifecycle.v1", LIFECYCLE])
            self.assertEqual([r for r in checkpoints(path) if r[0] in {v[0] for v in previous}], previous)
            self.assertFalse(final["global_migrations_verified"])
            self.assertFalse(final["grants_authority"])

    def test_034_invalid_checkpoint_timestamp_fails_without_overwriting(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "master.db"
            apply_startup_migrations(path, (BASE,), allow_create=True)
            with closing(sqlite3.connect(path)) as connection, connection:
                connection.execute("UPDATE master_startup_migration SET applied_ms=-1")
            before = checkpoints(path)
            with self.assertRaisesRegex(MigrationError, "invalid_migration_checkpoint"):
                apply_startup_migrations(path, (LIFECYCLE,))
            self.assertEqual(checkpoints(path), before)
            with closing(sqlite3.connect(path)) as connection:
                self.assertIsNone(connection.execute("SELECT name FROM sqlite_master WHERE name='master_lifecycle'").fetchone())

    def test_034_missing_required_foreign_key_is_not_silently_adopted(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "master.db"
            apply_startup_migrations(path, (BASE,), allow_create=True)
            with closing(sqlite3.connect(path)) as connection, connection:
                connection.execute("CREATE TABLE master_proxy_config_active (profile TEXT PRIMARY KEY, revision INTEGER NOT NULL)")
                connection.execute("INSERT INTO master_proxy_config_active VALUES ('fixture',7)")
            before=path.read_bytes()
            with self.assertRaisesRegex(MigrationError, "migration_schema_mismatch:master_proxy_config_active"):
                apply_startup_migrations(path, (PROXY,))
            self.assertEqual(path.read_bytes(),before)
            self.assertEqual({row[0] for row in checkpoints(path)}, {BASE})
            with closing(sqlite3.connect(path)) as connection:
                self.assertEqual(connection.execute("SELECT * FROM master_proxy_config_active").fetchall(), [("fixture", 7)])

    def test_034_wrong_database_and_invalid_create_targets_fail_before_creation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            other = root / "other.db"
            with self.assertRaises(MigrationError):
                apply_startup_migrations(other, (BASE,), allow_create=True)
            self.assertFalse(other.exists())
            master = root / "master.db"
            with self.assertRaises(MigrationError):
                apply_startup_migrations(master, (BASE, PROXY), allow_create=True)
            self.assertFalse(master.exists())

    def test_034_native_initializers_reference_the_declared_migration_steps(self):
        base = tree("server.py")
        self.assertIn("apply_startup_migrations(DB, (BASE,), allow_create=True)",
                      [ast.unparse(n) for n in calls(base, "apply_startup_migrations")])
        lifecycle = methods("services/system/msc_master_lifecycle.py", "LifecycleCoordinator", "__init__")
        rollout = methods("services/system/msc_master_config_rollout.py", "ConfigRolloutStore", "__init__")
        self.assertEqual([ast.unparse(n) for n in calls(lifecycle, "apply_startup_migrations")],
                         ["apply_startup_migrations(self.path, (LIFECYCLE,))"])
        self.assertEqual([ast.unparse(n) for n in calls(rollout, "apply_startup_migrations")],
                         ["apply_startup_migrations(self.path, (PROXY,))"])


if __name__ == "__main__":
    unittest.main()
