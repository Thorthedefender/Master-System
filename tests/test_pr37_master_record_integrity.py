import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from services.system.msc_master_record_integrity import inspect_record, repair_preview, strict_object
from services.system.msc_master_startup_migrations import BASE, apply_startup_migrations


def capability(evidence):
    return {"route":"/master/test","implementation_status":"implemented",
            "health_status":"unknown","contract_status":"implemented","evidence":evidence}


GOOD = '{"route_file_exists":true,"contract_exists":true,"functional_ui_wiring":true}'


class RecordIntegrityTests(unittest.TestCase):
    def test_malformed_json_and_shape_held_without_raw_content(self):
        for raw in ('{"secret":', '[]','{"secret":1,"secret":2}', '{"x":NaN}',
                    '{"x":1e999}', '{"x":"'+("x"*65536)+'"}', '{}'):
            with self.subTest(raw=raw[:40]):
                result=inspect_record("capabilities",capability(raw))
                self.assertEqual(result["integrity_status"],"quarantined")
                self.assertFalse(result["usable"])
                self.assertNotIn("secret",repr(result))
                self.assertNotIn("/master/test",repr(result))
        self.assertEqual(inspect_record("capabilities",capability(GOOD))["integrity_status"],"validated")

    def test_invalid_enum_and_health_summary_held(self):
        row=capability(GOOD)
        row["implementation_status"]="unrecognized"
        self.assertEqual(inspect_record("capabilities",row)["reason"],"invalid_capability_state")
        run={"id":"r","status":"healthy","duration_ms":1,
             "summary":json.dumps({"checks":1,"passed":0,"warnings":0,"failures":1})}
        self.assertEqual(inspect_record("health_runs",run)["reason"],"invalid_health_summary")
        run["status"]="failed"
        self.assertTrue(inspect_record("health_runs",run)["usable"])
        check={"id":"c","run_id":"r","status":"warn","name":"check","target":"","message":"m","evidence":"[]"}
        self.assertFalse(inspect_record("health_checks",check)["usable"])
        check["evidence"]="{}"
        self.assertTrue(inspect_record("health_checks",check)["usable"])

    def test_mixed_rows_preview_is_bounded_and_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"master.db"
            apply_startup_migrations(path,(BASE,),allow_create=True)
            with closing(sqlite3.connect(path)) as con,con:
                for route,evidence in (("/master/a",GOOD),("/master/b","private broken json")):
                    con.execute("INSERT INTO capabilities VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                                (route,"title","implemented",None,None,"role","implemented","unknown",None,None,evidence,"date"))
            before=path.read_bytes()
            report=repair_preview(path,"limit=2")
            self.assertEqual((report["checked"],report["validated"],len(report["quarantined"])),(2,1,1))
            self.assertTrue(report["complete_scope_checked"])
            self.assertFalse(report["repair_preview"]["automatic_repair"])
            self.assertNotIn("private broken json",repr(report))
            self.assertTrue(repair_preview(path,"limit=1")["has_more"])
            self.assertEqual(path.read_bytes(),before)

    def test_invalid_queries_and_missing_store_do_not_create(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"master.db"
            for query in ("lane=notes","limit=101","offset=-1","lane=capabilities&lane=health_runs"):
                with self.assertRaises(ValueError):
                    repair_preview(path,query)
            with self.assertRaises(sqlite3.OperationalError):
                repair_preview(path)
            self.assertFalse(path.exists())

    def test_native_sync_ignores_held_capability_and_health_rows(self):
        import os
        import importlib
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ,{"MASTER_DATA_DIR":tmp}):
                server=importlib.import_module("server")
            path=Path(tmp)/"master.db"
            apply_startup_migrations(path,(BASE,),allow_create=True)
            with closing(sqlite3.connect(path)) as con,con:
                for table in ("capabilities","health_runs","health_checks","issues","tasks","proposals"):
                    con.execute("DELETE FROM "+table)
                for route,evidence in (("/master/valid-gap",GOOD),("/master/held-gap","malformed")):
                    con.execute("INSERT INTO capabilities VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                                (route,"title","implemented",None,None,"role","placeholder","unknown",None,None,evidence,"date"))
                con.execute("INSERT INTO health_runs VALUES ('r','date','failed',?,1)",
                            (json.dumps({"checks":2,"passed":0,"warnings":0,"failures":2}),))
                for key,evidence in (("valid","{}"),("held","[]")):
                    con.execute("INSERT INTO health_checks VALUES (?,?,?,?,?,?,?,?,?)",
                                (key,"r","date",key,"fail","critical",key,"message",evidence))
            with patch.object(server,"DB",path):
                self.assertEqual(server.api("GET","/api/master/record-integrity",{})[0],200)
                self.assertEqual(server.api("POST","/api/master/record-integrity",{})[0],405)
                server.sync_work()
            with closing(sqlite3.connect(path)) as con:
                self.assertEqual({row[0] for row in con.execute("SELECT target FROM issues")},
                                 {"/master/valid-gap","valid"})
                self.assertEqual(con.execute("SELECT count(*) FROM capabilities").fetchone()[0],2)
                self.assertEqual(con.execute("SELECT count(*) FROM health_checks").fetchone()[0],2)

    def test_proxy_persisted_json_and_revision_metadata_fail_closed(self):
        from services.system.msc_master_config_rollout import ConfigRolloutStore
        from services.system.msc_config_rollout_preview import RolloutConflict, KEYS
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=root/"master.db"
            apply_startup_migrations(path,(BASE,),allow_create=True)
            values={key:100 for key in KEYS}
            store=ConfigRolloutStore(root,SimpleNamespace(entrypoint="server_integrated",values=values),
                                     "startup",lambda:{})
            original=store.snapshot()["limits"]
            with closing(sqlite3.connect(path)) as con,con:
                con.execute("UPDATE master_proxy_config_revision SET limits_json=?",('{"x":1,"x":2}',))
            with self.assertRaises(RolloutConflict):
                store.snapshot()
            with closing(sqlite3.connect(path)) as con,con:
                con.execute("UPDATE master_proxy_config_revision SET limits_json=?,action='unknown'",
                            (json.dumps(original),))
            with self.assertRaises(RolloutConflict):
                store.snapshot()
