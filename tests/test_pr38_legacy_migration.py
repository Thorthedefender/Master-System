"""Pinned shape fixture for the existing additive authority_mode migration."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from services.identity.msc_identity_store import HumanIdentityStore

class LegacyMigrationFixtureTests(unittest.TestCase):
    def test_additive_legacy_people_shape_and_reopen(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"legacy-fixture.db"
            before=("fixture-person","Synthetic legacy row","household_member","active","fixture-time","fixture-time")
            with sqlite3.connect(path) as c:
                c.execute("""CREATE TABLE people (
                    person_id TEXT PRIMARY KEY, display_name TEXT NOT NULL,
                    relationship_role TEXT NOT NULL, status TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""")
                c.execute("INSERT INTO people VALUES(?,?,?,?,?,?)",before)
            source=path.read_bytes()
            copy=Path(tmp)/"migration-copy.db"
            copy.write_bytes(source)
            store=HumanIdentityStore(copy)
            self.assertEqual(store.get_person("fixture-person")["person"]["authority_mode"],"self_controlled")
            reopened=HumanIdentityStore(copy)
            with reopened.connect() as c:
                row=c.execute("SELECT person_id,display_name,relationship_role,status,created_at,updated_at FROM people").fetchone()
                self.assertEqual(tuple(row),before)
                self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0],"ok")
                self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(),[])
            self.assertEqual(path.read_bytes(),source)
