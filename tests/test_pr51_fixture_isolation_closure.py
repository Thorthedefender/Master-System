"""Local diagnostic fixture isolation, never an application runtime."""
import ast
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from services.system.msc_master_synthetic_dependencies import synthetic_dependencies
from services.system.msc_master_ownership import ENTRYPOINTS, STORES


class FixtureIsolationClosureTests(unittest.TestCase):
    def test_each_profile_has_only_declared_disposable_store_markers(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {"MASTER_DATA_DIR": tmp}):
            for index, profile in enumerate(ENTRYPOINTS):
                with self.subTest(profile=profile), synthetic_dependencies(profile) as fixture:
                    expected = {n for owner in ENTRYPOINTS[:index+1] for n in STORES[owner]}
                    fixture.seed_schema()
                    fixture.seed_schema()
                    self.assertEqual({p.name for p in fixture.root.iterdir()}, expected)
                    for name in expected:
                        con = sqlite3.connect((fixture.root / name).as_uri()+"?mode=ro", uri=True)
                        try:
                            self.assertEqual(con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(),
                                             [("synthetic_fixture_marker",)])
                        finally:
                            con.close()
                    root = fixture.root
                self.assertFalse(root.exists())
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_explicit_fixture_settings_are_immutable_and_ignore_ambient_markers(self):
        marker = "not-a-real-credential-fixture"
        with patch.dict(os.environ, {"MSC_CONNECTOR_INTERNAL_TOKEN": marker,
                                    "MASTER_INGEST_URL": "http://ambient.invalid",
                                    "MSC_CONNECTOR_INTERNAL_URL":"http://ambient-connector.invalid"}):
            with synthetic_dependencies("server_runtime") as fixture:
                self.assertNotIn(marker, repr(fixture.environ))
                self.assertEqual(fixture.config.values["MSC_CONNECTOR_INTERNAL_TOKEN"], "")
                self.assertNotIn("ambient", repr(fixture.environ))
                with self.assertRaises(TypeError):
                    fixture.environ["MASTER_DATA_DIR"] = "unexpected"

    def test_two_fixtures_never_share_roots_or_local_clock(self):
        with synthetic_dependencies("server") as a, synthetic_dependencies("server") as b:
            self.assertNotEqual(a.root, b.root)
            a.seed_schema()
            self.assertEqual(list(b.root.iterdir()), [])
            a.advance_clock(7)
            self.assertEqual(a.clock(), 7)
            self.assertEqual(b.clock(), 0)
            self.assertIsNot(a.cache, b.cache)

    def test_exception_cleans_root_and_closed_fixture_rejects_public_operations(self):
        class FixtureFault(Exception):
            pass
        with self.assertRaises(FixtureFault):
            with synthetic_dependencies("server") as fixture:
                root = fixture.root
                fixture.seed_schema()
                raise FixtureFault()
        self.assertFalse(root.exists())
        for op in (fixture.seed_schema, fixture.inventory, fixture.topology, fixture.readiness_report):
            with self.subTest(op=op.__name__), self.assertRaisesRegex(RuntimeError, "closed"):
                op()
        self.assertFalse(root.exists())

    def test_fake_status_and_clock_inputs_are_bounded(self):
        with synthetic_dependencies("server_integrated") as fixture:
            for seconds in (-1, 3601, True, "1", float("nan")):
                with self.subTest(seconds=seconds), self.assertRaises(ValueError):
                    fixture.advance_clock(seconds)
                self.assertEqual(fixture.clock(), 0)
            for args in (("unlisted-fixture", "reachable", "healthy"),
                         ("http://fixture-ingest.invalid", "invalid", "healthy"),
                         ("http://fixture-ingest.invalid", "reachable", "invalid")):
                with self.subTest(args=args), self.assertRaises(ValueError):
                    fixture.set_peer(*args)

    def test_fixture_not_imported_by_native_entrypoint_sources(self):
        root = Path(__file__).resolve().parents[1]
        for p in ("server.py", "server_integrated.py", "server_attention_integrated.py", "server_runtime.py"):
            source = ast.parse((root / p).read_text())
            for node in ast.walk(source):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    self.assertNotIn("msc_master_synthetic_dependencies", ast.unparse(node))
        source = ast.parse((root / "services/system/msc_master_synthetic_dependencies.py").read_text())
        factory = next(n for n in ast.walk(source) if isinstance(n, ast.FunctionDef) and n.name == "synthetic_dependencies")
        self.assertIn("TemporaryDirectory(", ast.unparse(factory))
        self.assertIn("fixture.close()", ast.unparse(factory))

    def test_unknown_fake_target_never_attempts_connection(self):
        with patch("urllib.request.build_opener", side_effect=AssertionError("real transport")) as opener:
            with synthetic_dependencies("server") as fixture:
                self.assertEqual(fixture._probe("unlisted-fixture"), ("invalid_configuration", "unknown"))
                self.assertEqual(fixture.calls, ["unlisted-fixture"])
                opener.assert_not_called()
                self.assertFalse(fixture.readiness.snapshot()["grants_authority"])


if __name__ == "__main__":
    unittest.main()
