"""Disposable read-only data projection regressions. No native server import."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from services.system.msc_master_inspection import inspect_status
from services.system.msc_master_record_integrity import inspect_record, repair_preview
from services.system.msc_master_startup_migrations import BASE, apply_startup_migrations

GOOD = '{"route_file_exists":true,"contract_exists":true,"functional_ui_wiring":true}'
MARKER = "synthetic-private-marker"


class InspectionProjectionTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"master.db"
        apply_startup_migrations(self.path,(BASE,),allow_create=True)

    def test_all_five_lanes_never_return_private_fields_or_unknown_raw_state(self):
        with closing(sqlite3.connect(self.path)) as con,con:
            con.execute("INSERT INTO issues VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (MARKER,"date","date",MARKER,"open",MARKER,MARKER,MARKER,MARKER,MARKER,MARKER))
            con.execute("INSERT INTO tasks VALUES (?,?,?,?,?,?,?)",
                (MARKER,"date",MARKER,MARKER,"todo",MARKER,MARKER))
            con.execute("INSERT INTO proposals VALUES (?,?,?,?,?,?,?)",
                (MARKER,"date",MARKER,MARKER,"draft",MARKER,MARKER))
            con.execute("INSERT INTO health_runs VALUES (?,?,?,?,?)",
                (MARKER,"date",MARKER,MARKER,1))
            con.execute("INSERT INTO capabilities VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (MARKER,MARKER,MARKER,MARKER,MARKER,MARKER,"implemented",MARKER,MARKER,MARKER,MARKER,"date"))
        expected={"issues":{"severity":"unknown","status":"open"},
                  "tasks":{"status":"todo","priority":"unknown"},
                  "proposals":{"status":"draft","risk":"unknown"},
                  "health":{"status":"unknown"},
                  "capabilities":{"implementation_status":"implemented","health_status":"unknown"}}
        before=self.path.read_bytes()
        for lane,item in expected.items():
            for _ in range(2):
                report=inspect_status(self.path,"lane="+lane)
                self.assertEqual(report["items"],[item])
                self.assertNotIn(MARKER,repr(report))
                self.assertTrue(report["read_only"])
                self.assertFalse(report["refresh_performed"])
                self.assertFalse(report["grants_authority"])
        self.assertEqual(self.path.read_bytes(),before)

    def test_page_ceiling_is_explicit_and_beyond_end_not_false_continuation(self):
        with closing(sqlite3.connect(self.path)) as con,con:
            con.executemany("INSERT INTO health_runs VALUES (?,?,?,?,?)",
                [(f"r{i:05}","date","healthy","{}",0) for i in range(10002)])
        before=self.path.read_bytes()
        page=inspect_status(self.path,"lane=health&limit=1&offset=10000")
        self.assertTrue(page["has_more"])
        self.assertTrue(page["pagination_ceiling_reached"])
        self.assertIsNone(page["next_offset"])
        empty=inspect_status(self.path,"lane=tasks&offset=100")
        self.assertEqual(empty["items"],[])
        self.assertFalse(empty["has_more"])
        self.assertFalse(empty["pagination_ceiling_reached"])
        self.assertFalse(page["cross_page_snapshot"])
        self.assertEqual(self.path.read_bytes(),before)


class CorruptionProjectionTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"master.db"
        apply_startup_migrations(self.path,(BASE,),allow_create=True)

    def test_non_mapping_record_is_quarantined_not_an_exception(self):
        for row in (None, [], "bad", 1, True):
            with self.subTest(row=row):
                result=inspect_record("health_runs",row)
                self.assertFalse(result["usable"])
                self.assertEqual(result["integrity_status"],"quarantined")
                self.assertEqual(result["reason"],"invalid_record_shape")
                self.assertIsNone(result["record_reference"])

    def test_quarantine_page_ceiling_is_explicit_and_no_false_completion(self):
        valid=json.dumps({"checks":1,"passed":1,"warnings":0,"failures":0})
        with closing(sqlite3.connect(self.path)) as con,con:
            con.executemany("INSERT INTO health_runs VALUES (?,?,?,?,?)",
                [(f"r{i:05}","date","healthy",valid,0) for i in range(10002)])
        before=self.path.read_bytes()
        page=repair_preview(self.path,"lane=health_runs&limit=1&offset=10000")
        self.assertTrue(page["has_more"])
        self.assertTrue(page["pagination_ceiling_reached"])
        self.assertIsNone(page["next_offset"])
        self.assertFalse(page["complete_scope_checked"])
        first=repair_preview(self.path,"lane=health_runs&limit=1")
        self.assertFalse(first["pagination_ceiling_reached"])
        self.assertEqual(first["next_offset"],1)
        self.assertEqual(self.path.read_bytes(),before)

    def test_mixed_rows_in_each_lane_preserve_valid_counts_and_hide_corrupt_payload(self):
        summary=json.dumps({"checks":1,"passed":1,"warnings":0,"failures":0})
        with closing(sqlite3.connect(self.path)) as con,con:
            for i, raw in ((0,GOOD),(1,MARKER)):
                con.execute("INSERT INTO capabilities VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (f"/master/{i}",MARKER,"implemented",None,None,None,"implemented","unknown",None,None,raw,"date"))
            for i, raw in ((0,summary),(1,MARKER)):
                con.execute("INSERT INTO health_runs VALUES (?,?,?,?,?)",(f"run{i}","date","healthy",raw,1))
            for i, raw in ((0,"{}"),(1,MARKER)):
                con.execute("INSERT INTO health_checks VALUES (?,?,?,?,?,?,?,?,?)",
                    (f"check{i}","run0","date","fixture","pass","info",MARKER,MARKER,raw))
        before=self.path.read_bytes()
        for lane in ("capabilities","health_runs","health_checks"):
            result=repair_preview(self.path,"lane="+lane)
            self.assertEqual((result["checked"],result["validated"],len(result["quarantined"])),(2,1,1))
            self.assertEqual(result["quarantined"][0]["reason"],"invalid_persisted_json")
            self.assertNotIn(MARKER,repr(result))
            self.assertTrue(result["complete_scope_checked"])
            self.assertFalse(result["repair_preview"]["automatic_repair"])
            self.assertFalse(result["physical_quarantine"])
        self.assertEqual(self.path.read_bytes(),before)


if __name__=="__main__":
    unittest.main()
