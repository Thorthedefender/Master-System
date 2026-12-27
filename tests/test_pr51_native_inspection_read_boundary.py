"""PR37-035: execute exact scoped native wrapper without starting server."""
import ast
from contextlib import closing
from contextvars import ContextVar
import sqlite3
import tempfile
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

from services.system.msc_master_startup_migrations import BASE,apply_startup_migrations
from services.system.msc_master_inspection import (inspect_status,INSPECTION_PATH,
    UnsupportedInspectionVersion,InvalidVersionedInspectionPage)
from services.system.msc_master_ownership import OwnershipError

class InspectionBoundaryTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/"master.db"
        apply_startup_migrations(self.path,(BASE,),allow_create=True)
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute("INSERT INTO issues VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                ("fixture","date","date","high","open","fixture","fixture","fixture","fixture","fixture","fixture"))
        source=(Path(__file__).resolve().parents[1]/"server.py").read_text()
        module=ast.parse(source)
        functions=[n for n in module.body if isinstance(n,ast.FunctionDef) and n.name in {"api","db","q","write"}]
        self.assertEqual({n.name for n in functions},{"api","db","q","write"})
        # Only the exact boundary and DB helper definitions; no module
        # initialization, native runtime import, networking or other routes.
        self.ns={"sqlite3":sqlite3,"closing":closing,"DB":self.path,
                 "_INSPECTION_READ":ContextVar("fixture_read",default=False),
                 "OwnershipError":OwnershipError,"inspect_status":inspect_status,
                 "INSPECTION_PATH":INSPECTION_PATH,
                 "UnsupportedInspectionVersion":UnsupportedInspectionVersion,
                 "InvalidVersionedInspectionPage":InvalidVersionedInspectionPage}
        for name in ("ARCHITECTURE_PATH","PR36_MAP_PATH","COVERAGE_PATH","LAB_RESULT_PATH",
                     "LAB_REQUEST_PATH","LAB_REGISTRY_PATH","INTEGRITY_PATH","RECONSTRUCTION_PATH","EXPORT_PATH"):
            self.ns[name]="/fixture-not-called/"+name
        self.ns["_api"]=MagicMock(side_effect=AssertionError("unexpected route dispatch"))
        exec(compile(ast.Module(body=functions,type_ignores=[]),"<exact-inspection-fixture>","exec"),self.ns)

    def test_repeated_actual_boundary_get_preserves_stale_source(self):
        before=self.path.read_bytes()
        for query in ("lane=issues","lane=issues&limit=1&snapshot_pages=2"):
            for _ in range(3):
                code,payload=self.ns["api"]("GET",INSPECTION_PATH,{},query)
                self.assertEqual(code,200)
                self.assertEqual(payload["items"],[{"severity":"high","status":"open"}])
                self.assertFalse(self.ns["_INSPECTION_READ"].get())
        self.ns["_api"].assert_not_called()
        self.assertEqual(self.path.read_bytes(),before)

    def test_post_and_invalid_or_missing_input_never_create_or_mutate(self):
        before=self.path.read_bytes()
        self.assertEqual(self.ns["api"]("POST",INSPECTION_PATH,{})[0],405)
        self.assertEqual(self.ns["api"]("GET",INSPECTION_PATH,{},"limit=999")[0],400)
        self.assertEqual(self.path.read_bytes(),before)
        self.ns["DB"]=self.path.parent/"absent"/"master.db"
        code,body=self.ns["api"]("GET",INSPECTION_PATH,{})
        self.assertEqual(code,503)
        self.assertEqual(body["error"],"inspection_unavailable")
        self.assertFalse(self.ns["DB"].exists())
        self.assertFalse(self.ns["_INSPECTION_READ"].get())

    def test_explicit_version_one_preserves_legacy_read_and_snapshot(self):
        before=self.path.read_bytes()
        for query in ("lane=issues&limit=1&offset=0", "lane=issues&limit=1&snapshot_pages=2"):
            old=self.ns["api"]("GET",INSPECTION_PATH,{},query)
            new=self.ns["api"]("GET",INSPECTION_PATH,{},query+"&api_version=1")
            self.assertEqual(new, old)
            self.assertEqual(new[0], 200)
        self.assertEqual(before,self.path.read_bytes())

    def test_unsupported_version_returns_fixed_error_before_opening_db(self):
        for version in ("2", "01", "synthetic-marker", ""):
            with self.subTest(version=version),patch.object(sqlite3,"connect") as connect:
                code,body=self.ns["api"]("GET",INSPECTION_PATH,{},"api_version="+version)
                self.assertEqual((code,body),(400,{"ok":False,"error":"unsupported_inspection_version"}))
                connect.assert_not_called()
                self.assertFalse(self.ns["_INSPECTION_READ"].get())

    def test_versioned_invalid_page_has_explicit_typed_error(self):
        for query in ("limit=0","offset=10001","limit=51&snapshot_pages=2","snapshot_pages=2&offset=0"):
            with self.subTest(query=query),patch.object(sqlite3,"connect") as connect:
                code,body=self.ns["api"]("GET",INSPECTION_PATH,{},"api_version=1&"+query)
                self.assertEqual((code,body),(400,{"ok":False,"error":"invalid_inspection_page"}))
                connect.assert_not_called()
                self.assertFalse(self.ns["_INSPECTION_READ"].get())

    def test_duplicate_version_and_legacy_errors_remain_held(self):
        with patch.object(sqlite3,"connect") as connect:
            for query in ("api_version=1&api_version=1","api_version=1&extra=1","limit=999"):
                self.assertEqual(self.ns["api"]("GET",INSPECTION_PATH,{},query),
                                 (400,{"ok":False,"error":"invalid_inspection_query"}))
            connect.assert_not_called()

    def test_version_does_not_change_read_only_boundary(self):
        with patch.object(sqlite3,"connect") as connect:
            code,body=self.ns["api"]("POST",INSPECTION_PATH,{},"api_version=1")
            self.assertEqual((code,body),(405,{"ok":False,"error":"inspection_read_only"}))
            connect.assert_not_called()

    def test_native_read_guard_denies_accidental_write_and_resets(self):
        before=self.path.read_bytes()
        def attempted_legacy_read(*args):
            self.assertTrue(self.ns["_INSPECTION_READ"].get())
            with closing(self.ns["db"]()) as con:
                self.assertEqual(con.execute("PRAGMA query_only").fetchone()[0],1)
            self.ns["write"]("DELETE FROM issues")
            self.fail("unexpected fixture write")
        self.ns["_api"]=attempted_legacy_read
        self.assertEqual(self.ns["api"]("GET","/fixture-legacy-read",{})[0],503)
        self.assertFalse(self.ns["_INSPECTION_READ"].get())
        self.assertEqual(self.path.read_bytes(),before)

    def test_query_only_setup_failure_releases_connection_and_holds(self):
        connection=MagicMock()
        connection.execute.side_effect=[None,MagicMock(fetchone=lambda:(0,))]
        self.ns["_api"]=lambda *args:self.ns["db"]()
        with patch.object(sqlite3,"connect",return_value=connection):
            self.assertEqual(self.ns["api"]("GET","/fixture-legacy-read",{})[0],503)
        connection.close.assert_called_once()
        self.assertFalse(self.ns["_INSPECTION_READ"].get())
