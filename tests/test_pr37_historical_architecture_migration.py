"""PR37-049: exact historical base startup and candidate rollback drill.

Only synthetic temporary data; no sockets, host mounts, or inherited grants.
"""
from contextlib import closing
import hashlib
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
HISTORICAL=ROOT/"tests/fixtures/pr37/pr36-server.py.txt"
HISTORICAL_BLOB="b0ab3cfe293783d744b3573aa2b85bad5581e3eb"
CANDIDATE=ROOT/"server.py"
BOOT=r'''
import http.server
import runpy
import sys
sys.path.insert(0,sys.argv[2])
class NoSocket:
    def __init__(self,address,handler):
        assert address[0]=="127.0.0.1"
    def __enter__(self):
        return self
    def __exit__(self,*args):
        pass
    def serve_forever(self):
        if sys.argv[3]=="candidate":
            assert self.master_readiness.allows_local_mutation()
            assert self.master_lifecycle.stage=="running"
        print("ISOLATED_BOOT_COMPLETE")
http.server.ThreadingHTTPServer=NoSocket
runpy.run_path(sys.argv[1],run_name="__main__")
'''


def boot(script,root,profile):
    env={key:os.environ[key] for key in ("PATH","SYSTEMROOT","WINDIR","TEMP","TMP","LD_LIBRARY_PATH") if key in os.environ}
    env.update(MASTER_DATA_DIR=str(root),MASTER_HOST="127.0.0.1",MASTER_PORT="8000",
               PYTHONDONTWRITEBYTECODE="1",PYTHONUTF8="1")
    return subprocess.run([sys.executable,"-c",BOOT,str(script),str(ROOT),profile],
                          cwd=root.parent,env=env,capture_output=True,text=True,timeout=30)


def projection(path,tables):
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as con:
        return {name:(
            con.execute('PRAGMA table_info("'+name+'")').fetchall(),
            con.execute('SELECT * FROM "'+name+'" ORDER BY 1').fetchall())
            for name in tables}


class HistoricalArchitectureMigrationTests(unittest.TestCase):
    def setUp(self):
        raw=HISTORICAL.read_bytes()
        # Git hashes bytes, not normalized lines. A checkout with CRLF must
        # restore canonical LF bytes before this historical fixture is usable.
        self.assertEqual(hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest(),HISTORICAL_BLOB)

    def assert_boot(self,script,root,profile):
        result=boot(script,root,profile)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn("ISOLATED_BOOT_COMPLETE",result.stdout)

    def test_historical_candidate_historical_restart_retains_all_legacy_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()/"state"
            root.mkdir()
            self.assert_boot(HISTORICAL,root,"historical")
            path=root/"master.db"
            with closing(sqlite3.connect(path)) as con,con:
                tables=[r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
                for table in tables:
                    cols=con.execute('PRAGMA table_info("'+table+'")').fetchall()
                    values=[]
                    for cid,name,kind,notnull,default,pk in cols:
                        values.append(7 if kind=="INTEGER" else 1.25 if kind=="REAL" else "fixture-"+name)
                    con.execute('INSERT INTO "'+table+'" VALUES ('+','.join('?' for _ in values)+')',values)
            self.assertEqual(len(tables),13)
            baseline=projection(path,tables)
            self.assert_boot(CANDIDATE,root,"candidate")
            self.assertEqual(projection(path,tables),baseline)
            self.assert_boot(HISTORICAL,root,"historical")
            self.assertEqual(projection(path,tables),baseline)
            self.assert_boot(CANDIDATE,root,"candidate")
            self.assertEqual(projection(path,tables),baseline)
            with closing(sqlite3.connect(path)) as con:
                self.assertEqual(con.execute("SELECT generation FROM master_lifecycle").fetchone()[0],2)
                self.assertEqual(con.execute("PRAGMA quick_check").fetchone()[0],"ok")

    def test_incompatible_legacy_schema_stops_candidate_without_row_loss(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()/"state"
            root.mkdir()
            self.assert_boot(HISTORICAL,root,"historical")
            path=root/"master.db"
            with closing(sqlite3.connect(path)) as con,con:
                con.execute("DROP TABLE notes")
                con.execute("CREATE TABLE notes(id TEXT PRIMARY KEY,body TEXT)")
                con.execute("INSERT INTO notes VALUES('fixture','preserve')")
            before=projection(path,["notes"])
            result=boot(CANDIDATE,root,"candidate")
            self.assertNotEqual(result.returncode,0)
            self.assertNotIn("ISOLATED_BOOT_COMPLETE",result.stdout)
            self.assertEqual(projection(path,["notes"]),before)
            self.assertIn("migration_schema_mismatch:notes",result.stderr)
