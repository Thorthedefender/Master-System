import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing

from services.system.msc_cross_store_snapshot import CORE, capture, partial_read


class SnapshotConsistencyTests(unittest.TestCase):
    def seed(self, root):
        for name in CORE:
            with closing(sqlite3.connect(root/name)) as con, con:
                con.execute("CREATE TABLE fixture(value INTEGER)")
                if name=="world-model.sqlite3":
                    con.execute("CREATE TABLE world_snapshot_revision(singleton INTEGER PRIMARY KEY, revision INTEGER)")
                    con.execute("INSERT INTO world_snapshot_revision VALUES(1,0)")

    def test_concurrent_commit_not_labeled_atomic(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.seed(root)
            stable = capture(root,lambda:{"ok":True})["snapshot_consistency"]
            self.assertFalse(stable["cross_store_atomic"])
            self.assertEqual(stable["status"],"no_change_observed")
            def read():
                with closing(sqlite3.connect(root/CORE[0])) as con, con:
                    con.execute("INSERT INTO fixture VALUES(1)")
                return {"ok":True,"summary":{"fixture":1}}
            result=capture(root,read)
            receipt=result["snapshot_consistency"]
            self.assertTrue(receipt["change_observed"])
            self.assertTrue(receipt["reconciliation_required"])
            self.assertFalse(receipt["global_revision_verified"])
            self.assertEqual(receipt["stores"][0]["status"],"change_observed")

    def test_missing_store_and_partial_component(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.seed(root)
            (root/CORE[1]).unlink()
            def read():
                errors=[]
                def broken():
                    raise sqlite3.OperationalError("fixture")
                self.assertIsNone(partial_read("memory",broken,errors))
                return {"ok":True,"summary":{"memory":None,"cycles":2},"_snapshot_read_failures":errors}
            result=capture(root,read)
            self.assertEqual(result["summary"]["cycles"],2)
            self.assertTrue(result["snapshot_consistency"]["partial"])
            self.assertEqual(result["snapshot_consistency"]["component_failures"][0]["component"],"memory")
            self.assertFalse((root/CORE[1]).exists())


    def test_missing_native_store_does_not_invoke_legacy_creator(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.seed(root)
            (root/CORE[1]).unlink()
            def read():
                failures=[]
                def must_not_run():
                    self.fail("legacy writable connection would create the absent database")
                self.assertIsNone(partial_read("memory_v2",must_not_run,failures))
                return {"ok":True,"_snapshot_read_failures":failures}
            receipt=capture(root,read)["snapshot_consistency"]
            self.assertTrue(receipt["partial"])
            self.assertEqual(receipt["component_failures"][0]["reason"],
                             "initial_store_observation_unavailable")
            self.assertFalse((root/CORE[1]).exists())
