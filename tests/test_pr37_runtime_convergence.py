"""PR37-047: actual shared bootstrap against independent synthetic copies."""
from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.system.msc_master_startup_migrations import BASE, apply_startup_migrations
from services.system.msc_master_ownership import RuntimeLease
from services.system.msc_master_entrypoint import serve_master
from services.system.msc_master_convergence import compare_isolated_boots


class Handler:
    runtime_entrypoint="server"


class FakeHTTPServer:
    """Replace only socket binding/serve loop, not native boot state handling."""
    def __init__(self,address,handler):
        self.handler=handler
    def __enter__(self):
        return self
    def __exit__(self,*args):
        pass
    def serve_forever(self):
        assert self.master_readiness.allows_local_mutation()
        assert self.master_lifecycle.stage=="running"


class RuntimeConvergenceTests(unittest.TestCase):
    def fixture(self,root):
        root.mkdir()
        apply_startup_migrations(root/"master.db",(BASE,),allow_create=True)
        with closing(sqlite3.connect(root/"master.db")) as con,con:
            con.execute("INSERT INTO settings VALUES ('fixture','retained')")
            con.execute("INSERT INTO notes VALUES ('fixture','date','area','title','private fixture body')")

    def copy(self,source,dest):
        dest.mkdir()
        with closing(sqlite3.connect(source/"master.db")) as a,closing(sqlite3.connect(dest/"master.db")) as b:
            a.backup(b)

    def boot(self,root):
        with RuntimeLease(root),patch("services.system.msc_master_entrypoint.startup_snapshot",return_value=(None,None)):
            apply_startup_migrations(root/"master.db",(BASE,),allow_create=True)
            serve_master("127.0.0.1",0,Handler,server_factory=FakeHTTPServer,state_dir=root)

    def test_two_boots_from_same_fixture_converge_and_restart_preserves_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            source,left,right=base/"source",base/"left",base/"right"
            self.fixture(source)
            before=(source/"master.db").read_bytes()
            self.copy(source,left)
            self.copy(source,right)
            self.boot(left)
            self.boot(right)
            first=compare_isolated_boots(left,right)
            self.assertTrue(first["equivalent"],first)
            self.boot(right)
            second=compare_isolated_boots(left,right)
            self.assertTrue(second["equivalent"],second)
            self.assertEqual((source/"master.db").read_bytes(),before)
            with closing(sqlite3.connect(right/"master.db")) as con:
                self.assertEqual(con.execute("SELECT value FROM settings").fetchone()[0],"retained")
                self.assertEqual(con.execute("SELECT generation FROM master_lifecycle").fetchone()[0],2)
            self.assertNotIn("private fixture body",repr(second))

    def test_application_row_drift_detected_without_raw_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            left,right=base/"left",base/"right"
            self.fixture(left)
            self.copy(left,right)
            self.boot(left)
            self.boot(right)
            with closing(sqlite3.connect(right/"master.db")) as con,con:
                con.execute("UPDATE settings SET value='secret difference'")
            before=(right/"master.db").read_bytes()
            report=compare_isolated_boots(left,right)
            self.assertFalse(report["equivalent"])
            self.assertIn("settings",report["differences"])
            self.assertNotIn("secret difference",repr(report))
            self.assertEqual((right/"master.db").read_bytes(),before)

    def test_missing_and_unmapped_state_hold(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            left,right=base/"left",base/"right"
            self.fixture(left)
            self.boot(left)
            right.mkdir()
            self.assertEqual(compare_isolated_boots(left,right)["status"],"held")
            self.assertFalse((right/"master.db").exists())
            with self.assertRaises(ValueError):
                compare_isolated_boots(left,left)
            with closing(sqlite3.connect(right/"master.db")) as con,con:
                con.execute("CREATE TABLE unexpected(x)")
            self.assertFalse(compare_isolated_boots(left,right)["equivalent"])

    def test_row_budget_never_reports_partial_equality(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            left,right=base/"left",base/"right"
            self.fixture(left)
            self.copy(left,right)
            self.boot(left)
            self.boot(right)
            with patch("services.system.msc_master_convergence.MAX_ROWS_PER_TABLE",0):
                result=compare_isolated_boots(left,right)
            self.assertEqual(result["status"],"held")
            self.assertFalse(result["equivalent"])
