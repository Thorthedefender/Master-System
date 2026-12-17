import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from services.system.msc_master_reconstruction import preview, RECONSTRUCTION_GRANTS
from services.system.msc_master_state_export import GRANTS_ENV
from services.system.msc_master_startup_migrations import BASE, apply_startup_migrations

TOKEN="synthetic-reconstruction-test-token-123"
HEADER="Bearer "+TOKEN
POLICY=json.dumps([{"token_sha256":hashlib.sha256(TOKEN.encode()).hexdigest(),"lanes":["health"]}])
ENV={RECONSTRUCTION_GRANTS:POLICY}


class ReconstructionTests(unittest.TestCase):
    def test_denied_before_db_and_separate_grant(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"master.db"
            for env in ({},{GRANTS_ENV:POLICY}):
                with self.assertRaises(PermissionError):
                    preview(path,HEADER,"run_id=r",environ=env)
            self.assertFalse(path.exists())

    def test_missing_source_is_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"master.db"
            apply_startup_migrations(path,(BASE,),allow_create=True)
            before=path.read_bytes()
            result=preview(path,HEADER,"run_id=missing",environ=ENV)
            self.assertEqual(result["status"],"unknown")
            self.assertIsNone(result["candidate"]["summary"])
            self.assertIsNone(result["candidate"]["original_status"])
            self.assertIn("no_surviving_checks",result["gaps"])
            self.assertEqual(path.read_bytes(),before)

    def test_partial_evidence_no_historical_fabrication(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"master.db"
            apply_startup_migrations(path,(BASE,),allow_create=True)
            with closing(sqlite3.connect(path)) as con,con:
                for key,status,evidence in (("a","pass","{}"),("b","fail","{}"),("c","warn","[]")):
                    con.execute("INSERT INTO health_checks VALUES (?,?,?,?,?,?,?,?,?)",
                                (key,"r","date","name",status,"critical","private-target","secret",evidence))
            before=path.read_bytes()
            result=preview(path,HEADER,"run_id=r",environ=ENV)
            self.assertEqual(result["candidate"]["summary"],{"checks":2,"passed":1,"warnings":0,"failures":1})
            self.assertEqual(result["held_count"],1)
            self.assertIsNone(result["candidate"]["original_created_at"])
            self.assertIsNone(result["candidate"]["original_status"])
            self.assertFalse(result["writes_supported"])
            self.assertNotIn("secret",repr(result))
            self.assertEqual(result,preview(path,HEADER,"run_id=r",environ=ENV))
            self.assertEqual(path.read_bytes(),before)

    def test_existing_summary_disagreement_held(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"master.db"
            apply_startup_migrations(path,(BASE,),allow_create=True)
            with closing(sqlite3.connect(path)) as con,con:
                con.execute("INSERT INTO health_runs VALUES ('r','date','healthy',?,1)",
                            (json.dumps({"checks":2,"passed":2,"warnings":0,"failures":0}),))
                con.execute("INSERT INTO health_checks VALUES ('a','r','date','name','pass','critical','target','message','{}')")
            result=preview(path,HEADER,"run_id=r",environ=ENV)
            self.assertIn("original_summary_disagrees",result["gaps"])
            self.assertIsNone(result["candidate"]["original_status"])

    def test_invalid_query(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"master.db"
            for query in ("","run_id=a&run_id=b","run_id=../x","run_id=a&write=true"):
                with self.assertRaises(ValueError):
                    preview(path,HEADER,query,environ=ENV)
            self.assertFalse(path.exists())
