"""PR37-459: bounded redacted keyset traversal in one read snapshot."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from services.system.msc_master_startup_migrations import BASE, apply_startup_migrations
from services.system import msc_master_inspection as inspection

class SnapshotInspectionTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/"master.db"
        apply_startup_migrations(self.path,(BASE,),allow_create=True)
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute("PRAGMA journal_mode=WAL")
            for ident,date,status in (("private-a","2030-01-01","healthy"),
                                      ("private-b","2030-01-01","degraded"),
                                      ("private-c","2030-01-01","failed"),
                                      ("private-d","2030-01-02","healthy")):
                c.execute("INSERT INTO health_runs VALUES(?,?,?,?,?)",(ident,date,status,"{}",0))

    def test_concurrent_insert_delete_keeps_single_read_snapshot(self):
        old=inspection.inspect_status(self.path,"lane=health&limit=100")
        original=inspection._keyset_page
        calls=0
        def page(*args):
            nonlocal calls
            result=original(*args)
            calls+=1
            if calls==1:
                # Independent disposable WAL writer while the reader's
                # transaction remains open; never touch live state.
                with closing(sqlite3.connect(self.path)) as c,c:
                    c.execute("DELETE FROM health_runs WHERE id='private-b'")
                    c.execute("INSERT INTO health_runs VALUES(?,?,?,?,?)",
                              ("private-new","2030-01-01","healthy","{}",0))
                    c.execute("INSERT INTO health_runs VALUES(?,?,?,?,?)",
                              ("private-newer","2030-01-03","failed","{}",0))
            return result
        with patch.object(inspection,"_keyset_page",side_effect=page):
            snapshot=inspection.inspect_status(self.path,"lane=health&limit=2&snapshot_pages=3")
        self.assertEqual(snapshot["items"],old["items"])
        self.assertEqual(snapshot["total_count"],4)
        self.assertEqual([p["count"] for p in snapshot["snapshot_pages"]],[2,2])
        self.assertTrue(snapshot["cross_page_snapshot"])
        self.assertFalse(snapshot["cross_request_continuation"])
        self.assertTrue(snapshot["complete_scope_checked"])
        self.assertIsNone(snapshot["next_offset"])
        self.assertNotIn("private",repr(snapshot))
        self.assertEqual(inspection.inspect_status(self.path,"lane=health")["total_count"],5)

    def test_bounded_incomplete_snapshot_does_not_offer_false_continuation(self):
        result=inspection.inspect_status(self.path,"lane=health&limit=1&snapshot_pages=2")
        self.assertEqual(result["count"],2)
        self.assertEqual(result["total_count"],4)
        self.assertTrue(result["has_more"])
        self.assertFalse(result["complete_scope_checked"])
        self.assertIsNone(result["next_offset"])
        self.assertTrue(result["pagination_ceiling_reached"])

    def test_capabilities_single_key_cursor_redacts_routes(self):
        with closing(sqlite3.connect(self.path)) as c,c:
            for ident in range(3):
                c.execute("INSERT INTO capabilities VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (f"/master/private-{ident}","private","implemented",None,None,None,
                     "implemented","unknown",None,None,"{}","date"))
        result=inspection.inspect_status(self.path,"lane=capabilities&limit=1&snapshot_pages=3")
        self.assertEqual(result["count"],3)
        self.assertTrue(result["complete_scope_checked"])
        self.assertNotIn("private",repr(result))

    def test_invalid_budget_offset_or_duplicate_never_opens_db(self):
        absent=self.path.with_name("absent")/"master.db"
        for query in ("snapshot_pages=0","snapshot_pages=11","limit=51&snapshot_pages=2",
                      "snapshot_pages=2&offset=0","snapshot_pages=1&snapshot_pages=1"):
            with self.subTest(query=query),self.assertRaises(ValueError):
                inspection.inspect_status(absent,query)
        self.assertFalse(absent.exists())

    def test_single_request_empty_snapshot_is_known_empty(self):
        result=inspection.inspect_status(self.path,"lane=issues&limit=10&snapshot_pages=2")
        self.assertEqual(result["items"],[])
        self.assertEqual(result["snapshot_pages"],[])
        self.assertTrue(result["complete_scope_checked"])
        self.assertFalse(result["has_more"])
        self.assertFalse(result["grants_authority"])

    def test_all_five_fixed_lanes_match_legacy_projection(self):
        with closing(sqlite3.connect(self.path)) as c,c:
            for i in range(3):
                key=f"private-fixture-{i}"
                c.execute("INSERT INTO issues VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (key,"date","date","high","open",key,key,key,key,key,key))
                c.execute("INSERT INTO tasks VALUES (?,?,?,?,?,?,?)",
                    (key,"date",key,key,"todo",key,key))
                c.execute("INSERT INTO proposals VALUES (?,?,?,?,?,?,?)",
                    (key,"date",key,key,"draft",key,key))
                c.execute("INSERT INTO capabilities VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (key,key,key,key,key,key,"implemented",key,key,key,key,"date"))
        for lane in ("issues","tasks","proposals","health","capabilities"):
            with self.subTest(lane=lane):
                ordinary=inspection.inspect_status(self.path,"lane="+lane)
                paged=inspection.inspect_status(self.path,"lane="+lane+"&limit=1&snapshot_pages=5")
                self.assertEqual(paged["items"],ordinary["items"])
                self.assertTrue(paged["complete_scope_checked"])
                self.assertNotIn("private",repr(paged))
