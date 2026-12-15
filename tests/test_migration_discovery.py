import json
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path

from services.migrations.msc_source_discovery import MigrationSourceDiscovery


class MigrationSourceDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "sources"
        self.root.mkdir(parents=True)

    def tearDown(self):
        self.temp.cleanup()

    def discover(self, **kwargs):
        return MigrationSourceDiscovery([self.root], **kwargs).discover()

    def test_normalized_identity_bundle_is_recognized_without_importing(self):
        bundle = {
            "schema": "MSC-IDENTITY-SEED-1.0",
            "source": "legacy-export",
            "people": [{"person_id": "person-a", "display_name": "A", "relationship_role": "self", "assertions": []}],
        }
        path = self.root / "identity-seed.json"
        path.write_text(json.dumps(bundle), encoding="utf-8")

        state = self.discover()
        self.assertEqual(state["summary"]["candidates"], 1)
        candidate = state["candidates"][0]
        self.assertEqual(candidate["kind"], "json_export")
        self.assertEqual(candidate["inspection"]["schema"], "MSC-IDENTITY-SEED-1.0")
        self.assertTrue(candidate["inspection"]["normalized_identity_bundle"])
        self.assertEqual(candidate["plan_capability"], "normalized_identity_bundle")
        self.assertTrue(candidate["read_only"])
        self.assertFalse(state["policy"]["automatic_import"])

    def test_sqlite_inspection_reads_schema_only(self):
        path = self.root / "legacy.db"
        with sqlite3.connect(path) as c:
            c.execute("CREATE TABLE people(id TEXT PRIMARY KEY, display_name TEXT)")
            c.execute("INSERT INTO people VALUES('person-secret','Do not return row data')")

        state = self.discover()
        candidate = state["candidates"][0]
        self.assertEqual(candidate["kind"], "sqlite_database")
        self.assertEqual(candidate["inspection"]["status"], "parsed_read_only")
        self.assertIn("people", candidate["inspection"]["tables"])
        self.assertIn("display_name", candidate["inspection"]["columns"]["people"])
        self.assertFalse(candidate["inspection"]["row_data_read"])
        self.assertNotIn("Do not return row data", json.dumps(candidate))

    def test_zip_inspection_never_extracts(self):
        path = self.root / "legacy-export.zip"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("people/data.json", '{"example":true}')
        state = self.discover()
        candidate = state["candidates"][0]
        self.assertEqual(candidate["kind"], "zip_archive")
        self.assertEqual(candidate["inspection"]["member_count"], 1)
        self.assertFalse(candidate["inspection"]["contents_extracted"])
        self.assertFalse((self.root / "people" / "data.json").exists())

    def test_current_runtime_databases_tests_and_symlinks_are_excluded(self):
        (self.root / "human-identity.sqlite3").write_bytes(b"not-current-copy")
        tests = self.root / "tests"
        tests.mkdir()
        (tests / "fixture.json").write_text('{"secret":"fixture"}', encoding="utf-8")
        outside = Path(self.temp.name) / "outside.json"
        outside.write_text('{"outside":true}', encoding="utf-8")
        (self.root / "escape.json").symlink_to(outside)
        (self.root / "actual.json").write_text('{"legacy":true}', encoding="utf-8")

        state = self.discover()
        paths = {x["relative_path"] for x in state["candidates"]}
        self.assertEqual(paths, {"actual.json"})
        reasons = {x["reason"] for x in state["skipped"]}
        self.assertIn("current_runtime_database", reasons)
        self.assertIn("symlink", reasons)

    def test_current_runtime_root_can_be_denied_entirely(self):
        state = MigrationSourceDiscovery([self.root], deny_roots=[self.root]).discover()
        self.assertEqual(state["summary"]["roots_scanned"], 0)
        self.assertEqual(state["summary"]["candidates"], 0)
        self.assertEqual(state["roots"][0]["status"], "denied_current_runtime")

    def test_parallel_discovery_preserves_serial_order_and_receipts(self):
        from unittest.mock import patch

        for name in ('z.json', 'a.json', 'm.json'):
            (self.root / name).write_text('{"example": true}', encoding='utf-8')
        serial = self.discover(inspection_workers='1')
        with patch('services.migrations.msc_source_discovery.available_cpu_count', return_value=4), patch(
                'services.migrations.msc_source_discovery.available_memory_bytes', return_value=1024**3):
            parallel = self.discover(inspection_workers='auto')
        self.assertEqual(parallel['summary']['inspection_workers'], 3)
        self.assertEqual(serial['candidates'], parallel['candidates'])
        self.assertEqual(serial['skipped'], parallel['skipped'])

    def test_missing_root_is_reported_without_failure(self):
        missing = Path(self.temp.name) / "missing"
        state = MigrationSourceDiscovery([missing]).discover()
        self.assertTrue(state["ok"])
        self.assertEqual(state["roots"][0]["status"], "missing")
        self.assertEqual(state["summary"]["candidates"], 0)


if __name__ == "__main__":
    unittest.main()
