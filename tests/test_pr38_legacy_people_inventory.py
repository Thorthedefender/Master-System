import sqlite3
import tempfile
import unittest
from pathlib import Path
from services.identity.msc_legacy_people_inventory import inspect_legacy_schema
from services.identity.msc_identity_store import HumanIdentityStore

class LegacyInventoryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"legacy.db"
    def test_missing_store_does_not_initialize(self):
        self.assertEqual(inspect_legacy_schema(self.path)["reason"],"store_unavailable")
        self.assertFalse(self.path.exists())
    def test_historical_shape_not_rewritten(self):
        with sqlite3.connect(self.path) as c:
            c.execute("CREATE TABLE people(person_id TEXT,status TEXT,display_name TEXT)")
            c.execute("INSERT INTO people VALUES('fixture-id','active','private-marker')")
        before=self.path.read_bytes()
        result=inspect_legacy_schema(self.path)
        self.assertEqual(result["tables"]["people"]["count"],1)
        self.assertFalse(result["shape_complete"])
        self.assertFalse(result["migration_permitted"])
        self.assertFalse(result["legacy_access_permitted"])
        self.assertNotIn("private-marker",str(result))
        self.assertNotIn("fixture-id",str(result))
        self.assertEqual(before,self.path.read_bytes())
    def test_bounded_counts_and_complete_schema(self):
        store=HumanIdentityStore(self.path)
        with store.connect() as c:
            for i in range(3):
                c.execute("INSERT INTO people VALUES(?,?,?,?,?,?,?)",
                 (f"fixture-{i}","Synthetic","other","self_controlled","active","fixture","fixture"))
        result=inspect_legacy_schema(self.path,row_limit=2)
        self.assertTrue(result["shape_complete"])
        self.assertFalse(result["counts_complete"])
        self.assertEqual(result["tables"]["people"],{"status":"observed","count":2,"count_complete":False})
        self.assertFalse(result["identity_matching_performed"])
    def test_unknown_shape_and_view_held(self):
        with sqlite3.connect(self.path) as c:
            c.execute("CREATE TABLE people(unrelated TEXT)")
            c.execute("CREATE VIEW person_aliases AS SELECT unrelated AS alias_id,unrelated AS person_id FROM people")
        result=inspect_legacy_schema(self.path)
        self.assertEqual(result["tables"]["people"]["status"],"shape_not_recognized")
        self.assertEqual(result["tables"]["person_aliases"]["status"],"missing_or_non_table")
    def test_invalid_bound_and_corrupt_store(self):
        for limit in (False,0,10001):
            with self.assertRaises(ValueError):inspect_legacy_schema(self.path,row_limit=limit)
        self.path.write_bytes(b"not sqlite")
        self.assertEqual(inspect_legacy_schema(self.path)["reason"],"inventory_unavailable")

    def test_virtual_table_is_not_an_ordinary_historical_store(self):
        with sqlite3.connect(self.path) as c:
            c.execute("CREATE VIRTUAL TABLE people USING fts5(person_id,status)")
            c.execute("INSERT INTO people VALUES('fixture','active')")
        before=self.path.read_bytes()
        result=inspect_legacy_schema(self.path)
        self.assertEqual(result["tables"]["people"]["status"],"missing_or_non_table")
        self.assertFalse(result["shape_complete"])
        self.assertEqual(before,self.path.read_bytes())

    def test_metadata_review_shape_change_and_same_count_are_distinct(self):
        with sqlite3.connect(self.path) as c:
            c.execute("CREATE TABLE people(person_id TEXT,status TEXT)")
            c.execute("INSERT INTO people VALUES('fixture','active')")
        first=inspect_legacy_schema(self.path)
        digest=first["metadata_review_sha256"]
        self.assertFalse(first["record_contents_verified"])
        self.assertEqual(first,inspect_legacy_schema(self.path))
        with sqlite3.connect(self.path) as c:
            c.execute("ALTER TABLE people ADD COLUMN private_marker TEXT")
        held=inspect_legacy_schema(self.path,expected_metadata_review_sha256=digest)
        self.assertEqual(held["status"],"held")
        self.assertEqual(held["reason"],"inventory_metadata_changed")
        self.assertNotIn("private_marker",str(held))
        self.assertNotEqual(digest,inspect_legacy_schema(self.path)["metadata_review_sha256"])

    def test_metadata_pin_does_not_certify_rows_or_truncated_counts(self):
        with sqlite3.connect(self.path) as c:
            c.execute("CREATE TABLE people(person_id TEXT,status TEXT)")
            c.executemany("INSERT INTO people VALUES(?,?)", [("first","active"),("second","active")])
        first=inspect_legacy_schema(self.path,row_limit=1)
        with sqlite3.connect(self.path) as c:
            c.execute("UPDATE people SET status='changed'")
        recheck=inspect_legacy_schema(self.path,row_limit=1,
                     expected_metadata_review_sha256=first["metadata_review_sha256"])
        self.assertTrue(recheck["prior_metadata_review_matches"])
        self.assertFalse(recheck["record_contents_verified"])
        self.assertFalse(recheck["counts_complete"])
        self.assertFalse(recheck["migration_permitted"])
        self.assertNotIn("changed",str(recheck))

    def test_review_pin_has_strict_digest_format(self):
        for value in ("",True,"a"*63,"Z"*64):
            with self.assertRaises(ValueError):
                inspect_legacy_schema(self.path,expected_metadata_review_sha256=value)
