"""PR37-035: isolated inspection fixtures and native legacy GET regression."""
import importlib
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from services.system.msc_master_startup_migrations import BASE, apply_startup_migrations
from services.system.msc_master_inspection import inspect_status


class InspectionTests(unittest.TestCase):
    def test_redacted_bounded_pagination_and_no_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"master.db"
            apply_startup_migrations(path,(BASE,),allow_create=True)
            with closing(sqlite3.connect(path)) as con, con:
                con.executemany("INSERT INTO issues VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    [(f"secret-{i}", "date", "date", "critical" if i%2 else "private-token",
                      "open","source","code","secret title","/private/path","secret body","secret evidence")
                     for i in range(115)])
            before = path.read_bytes()
            first = inspect_status(path,"lane=issues&limit=100")
            second = inspect_status(path,"lane=issues&limit=100&offset=100")
            self.assertEqual((first["count"],second["count"]),(100,15))
            self.assertEqual(first["next_offset"],100)
            self.assertFalse(second["has_more"])
            self.assertNotIn("secret",repr(first))
            self.assertNotIn("private",repr(first))
            self.assertIn({"severity":"unknown","status":"open"},first["items"])
            self.assertEqual(path.read_bytes(),before)

    def test_malformed_queries_never_touch_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"master.db"
            for query in ("limit=-1","limit=101","offset=10001","lane=notes","limit=1&limit=2",
                          "unknown=x","limit=","lane=issues&bad","limit=1.0","x"*257):
                with self.subTest(query=query),self.assertRaises(ValueError):
                    inspect_status(path,query)
            self.assertFalse(path.exists())
            with self.assertRaises(sqlite3.OperationalError):
                inspect_status(path)
            self.assertFalse(path.exists())

    def test_base_native_get_does_not_refresh_missing_or_stale_state(self):
        # Import in a temporary root when not previously loaded; patch DB even
        # if another suite already imported the legacy server module.
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ,{"MASTER_DATA_DIR":tmp}):
                server = importlib.import_module("server")
            path = Path(tmp)/"master.db"
            apply_startup_migrations(path,(BASE,),allow_create=True)
            with closing(sqlite3.connect(path)) as con,con:
                for table in ("health_runs","health_checks","capabilities","issues","tasks","proposals"):
                    con.execute("DELETE FROM "+table)
                con.execute("INSERT INTO issues VALUES ('issue','date','date','high','open','s','c','title','t','m','{}')")
            with patch.object(server,"DB",path), patch.object(server,"run_health",side_effect=AssertionError("GET health refresh")), patch.object(server,"sync_work",side_effect=AssertionError("GET sync")), patch.object(server,"scan_capabilities",side_effect=AssertionError("GET scan")):
                before=path.read_bytes()
                for route in ("health","operations","capabilities","capabilities/summary","work",
                              "work/issues","work/tasks","work/proposals","work/summary","inspection"):
                    with self.subTest(route=route):
                        status,payload=server.api("GET","/api/master/"+route,{})
                        self.assertEqual(status,200)
                self.assertEqual(path.read_bytes(),before)
                self.assertEqual(server.api("POST","/api/master/inspection",{})[0],405)

    def test_base_api_read_guard_denies_accidental_sql_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ,{"MASTER_DATA_DIR":tmp}):
                server=importlib.import_module("server")
            path=Path(tmp)/"master.db"
            apply_startup_migrations(path,(BASE,),allow_create=True)
            def bad(*args):
                server.write("INSERT INTO settings VALUES ('secret','value')")
                return 200,{}
            with patch.object(server,"DB",path),patch.object(server,"_api",side_effect=bad):
                before=path.read_bytes()
                self.assertEqual(server.api("GET","/api/master/status",{})[0],503)
                self.assertEqual(path.read_bytes(),before)
            with patch.object(server,"DB",path):
                server.write("INSERT INTO settings VALUES ('allowed','value')")
                self.assertEqual(server.one("SELECT value FROM settings WHERE key='allowed'")["value"],"value")
