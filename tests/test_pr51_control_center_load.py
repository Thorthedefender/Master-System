"""PR37-478 native bounded inspection load fixture, no server or network."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
from time import perf_counter_ns
import unittest
from services.system.msc_master_inspection import inspect_status


def build_snapshot():
    with tempfile.TemporaryDirectory(prefix="msc-inspection-load-") as temp:
        path=Path(temp)/"master.db"
        with closing(sqlite3.connect(path)) as con,con:
            con.execute("CREATE TABLE tasks(id TEXT PRIMARY KEY,created_at TEXT,status TEXT,priority TEXT)")
            con.executemany("INSERT INTO tasks VALUES(?,?,?,?)",(
                (f"private-fixture-{i:05d}",f"2030-01-{i%28+1:02d}",
                 ("done","pending","blocked","unrecognized-private-marker")[(i//28)%4],("normal","critical")[(i//28)%2])
                for i in range(5000)))
        before=path.read_bytes()
        start=perf_counter_ns()
        report=inspect_status(path,"lane=tasks&limit=20&snapshot_pages=5")
        elapsed=perf_counter_ns()-start
        raw=json.dumps(report,separators=(",",":"),sort_keys=True).encode()
        assert path.read_bytes()==before
        return report,{"fixture_rows":5000,"snapshot_rows":report["count"],"serialized_projection_bytes":len(raw),
                       "native_local_elapsed_ns":elapsed,"source_preserved":True}


class ControlCenterNativeLoadTests(unittest.TestCase):
    def test_large_native_scope_bounded_redacted_snapshot(self):
        report,metrics=build_snapshot()
        self.assertEqual(report["total_count"],5000)
        self.assertEqual(report["count"],100)
        self.assertEqual([p["count"] for p in report["snapshot_pages"]],[20]*5)
        self.assertTrue(report["has_more"])
        self.assertFalse(report["cross_request_continuation"])
        self.assertFalse(report["complete_scope_checked"])
        self.assertTrue(any(row["status"]=="unknown" for row in report["items"]))
        self.assertTrue(any(row["status"]=="blocked" for row in report["items"]))
        self.assertNotIn("private-fixture",str(report))
        self.assertNotIn("unrecognized-private-marker",str(report))
        self.assertLess(metrics["serialized_projection_bytes"],16000)
        self.assertGreater(metrics["native_local_elapsed_ns"],0)
        self.assertTrue(metrics["source_preserved"])
