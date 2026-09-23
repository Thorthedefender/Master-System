import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.migrations.msc_identity_translation import IdentitySourceTranslator
from services.migrations.msc_source_discovery import MigrationSourceDiscovery


class MigrationIdentityTranslationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "sources"
        self.root.mkdir()
        self.discovery = MigrationSourceDiscovery([self.root])

    def tearDown(self):
        self.temp.cleanup()

    def source_id(self, relative_path):
        state = self.discovery.discover()
        return next(x["source_id"] for x in state["candidates"] if x["relative_path"] == relative_path)

    def test_normalized_bundle_preview_requires_no_guessing(self):
        bundle = {
            "schema": "MSC-IDENTITY-SEED-1.0",
            "source": "legacy-normalized",
            "people": [{
                "person_id": "person-alpha",
                "display_name": "Alpha",
                "relationship_role": "self",
                "assertions": [],
            }],
        }
        (self.root / "normalized.json").write_text(json.dumps(bundle), encoding="utf-8")
        preview = IdentitySourceTranslator(self.discovery).translate(
            self.source_id("normalized.json"), {}
        )
        self.assertEqual(preview["bundle"]["people"][0]["person_id"], "person-alpha")
        self.assertEqual(preview["summary"]["people"], 1)
        self.assertTrue(preview["policy"]["preview_only"])
        self.assertFalse(preview["policy"]["authoritative_writes"])

    def test_json_mapping_builds_normalized_people_and_assertions(self):
        (self.root / "legacy.json").write_text(json.dumps({
            "users": [
                {"uid": "a1", "name": "Alpha", "role": "owner", "favorite": "tea"},
                {"uid": "b2", "name": "Beta", "role": "family", "favorite": "coffee"},
            ]
        }), encoding="utf-8")
        mapping = {
            "mode": "json_people_list",
            "people_key": "users",
            "person_id_field": "uid",
            "display_name_field": "name",
            "relationship_role_field": "role",
            "relationship_role_map": {"owner": "self", "family": "household_member"},
            "assertion_fields": [{
                "field": "favorite",
                "subject_key": "preference.favorite_drink",
                "evidence_class": "documented_sourced",
                "source_actor": "legacy-json",
                "confidence": 0.9,
            }],
        }
        preview = IdentitySourceTranslator(self.discovery).translate(
            self.source_id("legacy.json"), mapping
        )
        self.assertEqual(preview["summary"]["people"], 2)
        self.assertEqual(preview["summary"]["assertions"], 2)
        alpha = preview["bundle"]["people"][0]
        self.assertEqual(alpha["person_id"], "a1")
        self.assertEqual(alpha["relationship_role"], "self")
        self.assertEqual(alpha["assertions"][0]["value"], "tea")
        self.assertIn("migration-source:", alpha["assertions"][0]["source_ref"])

    def test_sqlite_mapping_reads_only_explicit_table_and_fields(self):
        path = self.root / "legacy.sqlite3"
        with sqlite3.connect(path) as c:
            c.execute("CREATE TABLE people(id TEXT, full_name TEXT, note TEXT)")
            c.execute("CREATE TABLE secrets(secret TEXT)")
            c.executemany(
                "INSERT INTO people VALUES(?,?,?)",
                [("a", "Alpha", "first"), ("b", "Beta", "second")],
            )
            c.execute("INSERT INTO secrets VALUES('must-not-be-in-preview')")

        preview = IdentitySourceTranslator(self.discovery).translate(
            self.source_id("legacy.sqlite3"),
            {
                "mode": "sqlite_people_table",
                "table": "people",
                "person_id_field": "id",
                "display_name_field": "full_name",
                "default_relationship_role": "household_member",
                "assertion_fields": [{
                    "field": "note",
                    "subject_key": "legacy.note",
                    "evidence_class": "documented_sourced",
                    "source_actor": "legacy-db",
                }],
            },
        )
        raw = json.dumps(preview)
        self.assertEqual(preview["summary"]["people"], 2)
        self.assertNotIn("must-not-be-in-preview", raw)
        self.assertEqual(preview["bundle"]["people"][1]["display_name"], "Beta")

    def test_unknown_schema_is_not_guessed(self):
        (self.root / "unknown.json").write_text(json.dumps([{"name": "Alpha"}]), encoding="utf-8")
        translator = IdentitySourceTranslator(self.discovery)
        with self.assertRaises(ValueError):
            translator.translate(self.source_id("unknown.json"), {})

    def test_missing_sqlite_column_rejected_before_row_translation(self):
        path = self.root / "legacy.db"
        with sqlite3.connect(path) as c:
            c.execute("CREATE TABLE people(id TEXT, name TEXT)")
            c.execute("INSERT INTO people VALUES('a','Alpha')")
        with self.assertRaises(ValueError):
            IdentitySourceTranslator(self.discovery).translate(
                self.source_id("legacy.db"),
                {
                    "mode": "sqlite_people_table",
                    "table": "people",
                    "person_id_field": "id",
                    "display_name_field": "missing_name",
                },
            )


if __name__ == "__main__":
    unittest.main()
