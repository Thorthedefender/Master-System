"""Read-only legacy memory inventory fixtures."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from ops.maintenance.msc_legacy_relational_memory_audit import audit


class LegacyRelationalReviewTests(unittest.TestCase):
    def test_read_only_review_preserves_original_ids_and_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"legacy.sqlite3"
            rows=[("legacy-one","relational","source","reference"),("legacy-two","relational",None,None),
                ("legacy-three","semantic","source","reference")]
            with sqlite3.connect(path) as c:
                c.execute("CREATE TABLE memories(memory_id TEXT PRIMARY KEY,kind TEXT,source_kind TEXT,source_ref TEXT)")
                c.executemany("INSERT INTO memories VALUES(?,?,?,?)",rows)
            result=audit(path)
            self.assertTrue(result["ok"])
            self.assertEqual(result["legacy_count"],2)
            self.assertEqual(result["holds"],{"missing_source_reference":1,"unverified_source_permission":1})
            self.assertEqual(result["promoted"],0)
            with sqlite3.connect(path) as c:
                self.assertEqual(c.execute("SELECT * FROM memories ORDER BY rowid").fetchall(),rows)

    def test_missing_or_unknown_schema_not_reported_as_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"missing.sqlite3"
            self.assertIsNone(audit(path)["legacy_count"])
            self.assertFalse(path.exists())
            with sqlite3.connect(path) as c:
                c.execute("CREATE TABLE unrelated(x TEXT)")
            result=audit(path)
            self.assertFalse(result["ok"])
            self.assertIsNone(result["legacy_count"])


if __name__=="__main__":
    unittest.main()
