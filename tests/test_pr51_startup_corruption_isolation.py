"""PR37-371 scoped startup sample on disposable stores, no actual runtime."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from services.system.msc_master_startup_migrations import BASE, apply_startup_migrations
from services.system.msc_master_record_integrity import startup_record_review
from services.system.msc_master_readiness import BootReadiness, check_local_stores


GOOD = '{"route_file_exists":true,"contract_exists":true,"functional_ui_wiring":true}'


def seed(path):
    apply_startup_migrations(path,(BASE,),allow_create=True)
    with closing(sqlite3.connect(path)) as con, con:
        con.execute("INSERT INTO capabilities VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    ("/master/fixture","title","implemented",None,None,"role","implemented","unknown",None,None,
                     "secret-synthetic-malformed","date"))
        con.execute("INSERT INTO health_runs VALUES ('r','date','healthy',?,1)",
                    ('{"checks":1,"passed":1,"warnings":0,"failures":0}',))


class StartupCorruptionIsolationTests(unittest.TestCase):
    def test_native_boot_held_with_unaffected_disposable_store_readable(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            master=root/"master.db"
            seed(master)
            world=root/"world-model.sqlite3"
            with closing(sqlite3.connect(world)) as con, con:
                con.execute("CREATE TABLE fixture(id INTEGER PRIMARY KEY)")
                con.execute("INSERT INTO fixture VALUES (1)")
            before=(master.read_bytes(),world.read_bytes())
            rows={r["store"]:r["status"] for r in check_local_stores("server_integrated",root)}
            self.assertEqual(rows["master.db"],"record_integrity_held")
            self.assertEqual(rows["world-model.sqlite3"],"schema_readable")
            gate=BootReadiness("server",root)
            gate.start()
            self.assertEqual(gate.snapshot()["stage"],"degraded")
            self.assertFalse(gate.allows_local_mutation())
            self.assertEqual((master.read_bytes(),world.read_bytes()),before)
            with closing(sqlite3.connect(world.as_uri()+"?mode=ro",uri=True)) as con:
                self.assertEqual(con.execute("SELECT id FROM fixture").fetchall(),[(1,)])

    def test_sample_keeps_valid_lane_visible_and_no_payload(self):
        with tempfile.TemporaryDirectory() as directory:
            master=Path(directory)/"master.db";seed(master)
            before=master.read_bytes()
            with closing(sqlite3.connect(master.as_uri()+"?mode=ro",uri=True)) as con:
                con.execute("PRAGMA query_only=ON")
                receipt=startup_record_review(con)
            lanes={r["lane"]:r for r in receipt["lanes"]}
            self.assertEqual(lanes["capabilities"]["status"],"held")
            self.assertEqual(lanes["health_runs"]["status"],"sample_valid")
            self.assertNotIn("secret-synthetic",str(receipt))
            self.assertFalse(receipt["automatic_repair"])
            self.assertEqual(master.read_bytes(),before)

    def test_incomplete_sample_is_not_full_scope_and_rejects_writable_review(self):
        with tempfile.TemporaryDirectory() as directory:
            master=Path(directory)/"master.db";seed(master)
            with closing(sqlite3.connect(master)) as con, con:
                with self.assertRaises(ValueError):
                    startup_record_review(con)
                con.execute("UPDATE capabilities SET evidence=?",(GOOD,))
                con.execute("INSERT INTO capabilities VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                            ("/master/fixture2","title","implemented",None,None,"role","implemented","unknown",
                             None,None,GOOD,"date"))
            with closing(sqlite3.connect(master.as_uri()+"?mode=ro",uri=True)) as con:
                con.execute("PRAGMA query_only=ON")
                receipt=startup_record_review(con,limit=1)
            self.assertFalse(receipt["all_declared_lanes_checked"])
            self.assertFalse(receipt["malformed_sample_observed"])
            self.assertEqual(check_local_stores("server",master.parent)[0]["status"],"schema_readable")
