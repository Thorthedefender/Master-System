"""PR37-036: export authorization, deterministic round-trip and no-write tests."""
import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from email.message import Message
from pathlib import Path
from unittest.mock import patch

from services.system.msc_master_startup_migrations import BASE, apply_startup_migrations
from services.system.msc_master_state_export import (
    GRANTS_ENV, create_export, serialize_export, validate_export, export_http)

TOKEN = "synthetic-test-token-32-characters-minimum"
HEADER = "Bearer "+TOKEN
GRANT = {"token_sha256":hashlib.sha256(TOKEN.encode()).hexdigest(),"lanes":["issues"]}
ENV = {GRANTS_ENV:json.dumps([GRANT])}


class StateExportTests(unittest.TestCase):
    def fixture(self, tmp):
        path = Path(tmp)/"master.db"
        apply_startup_migrations(path,(BASE,),allow_create=True)
        with closing(sqlite3.connect(path)) as con,con:
            con.execute("INSERT INTO issues VALUES ('private-id','date','date','high','open','s','c','secret','/private','secret','secret')")
        return path

    def test_roundtrip_deterministic_and_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.fixture(tmp)
            before = path.read_bytes()
            first = create_export(path,HEADER,"lane=issues",environ=ENV)
            data = serialize_export(first)
            self.assertEqual(validate_export(data),first)
            self.assertEqual(data,serialize_export(create_export(path,HEADER,"lane=issues",environ=ENV)))
            self.assertEqual(first["items"],[{"severity":"high","status":"open"}])
            self.assertNotIn(b"secret",data)
            self.assertNotIn(b"private",data)
            self.assertNotIn(TOKEN.encode(),data)
            self.assertFalse(first["manifest"]["import_supported"])
            self.assertFalse(first["manifest"]["grants_authority"])
            self.assertEqual(path.read_bytes(),before)

    def test_default_denied_wrong_lane_and_malformed_policy_before_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"master.db"
            for header,query,env in (
                (HEADER,"",{}),("Bearer "+"x"*40,"",ENV),
                (HEADER,"lane=tasks",ENV),(None,"",ENV),
                (HEADER,"",{GRANTS_ENV:json.dumps([GRANT,GRANT])}),
                (HEADER,"",{GRANTS_ENV:"bad-json"}),
                (HEADER,"",{GRANTS_ENV:json.dumps([GRANT,{"token_sha256":"bad","lanes":["tasks"]}])}),
            ):
                with self.subTest(query=query,env=env),self.assertRaises(PermissionError):
                    create_export(path,header,query,environ=env)
            self.assertFalse(path.exists())

    def test_tamper_and_rehashed_unapproved_fields_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=self.fixture(tmp)
            envelope=create_export(path,HEADER,environ=ENV)
            envelope["items"][0]["severity"]="critical"
            with self.assertRaises(ValueError):
                validate_export(serialize_export(envelope))
            envelope["items"][0]["secret"]="private"
            payload={k:envelope[k] for k in ("schema","manifest","items")}
            envelope["integrity"]["digest"]=hashlib.sha256(serialize_export(payload)).hexdigest()
            with self.assertRaises(ValueError):
                validate_export(serialize_export(envelope))

    def test_manifest_and_duplicate_keys_rejected_even_if_rehashed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=self.fixture(tmp)
            for key,value in (("grants_authority",True),("import_supported",True),
                              ("count",True),("next_offset",False),("total_count",0)):
                envelope=create_export(path,HEADER,environ=ENV)
                envelope["manifest"][key]=value
                payload={k:envelope[k] for k in ("schema","manifest","items")}
                envelope["integrity"]["digest"]=hashlib.sha256(serialize_export(payload)).hexdigest()
                with self.subTest(key=key),self.assertRaises(ValueError):
                    validate_export(serialize_export(envelope))
            with self.assertRaises(ValueError):
                validate_export(b'{"schema":1,"schema":2}')
            with self.assertRaises(ValueError):
                validate_export(b"x"*65537)

    def test_paging_and_empty_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=self.fixture(tmp)
            with closing(sqlite3.connect(path)) as con,con:
                con.execute("INSERT INTO issues VALUES ('other','date','date','low','open','s','c','t','t','m','e')")
            page=create_export(path,HEADER,"limit=1",environ=ENV)
            self.assertEqual(page["manifest"]["next_offset"],1)
            empty=create_export(path,HEADER,"offset=20",environ=ENV)
            self.assertEqual(empty["items"],[])
            self.assertFalse(empty["manifest"]["has_more"])

    def test_http_boundary_rejects_duplicate_and_ungranted_headers(self):
        class Handler:
            def __init__(self):
                self.headers=Message()
            def json(self,status,payload):
                return status,payload
        with tempfile.TemporaryDirectory() as tmp:
            path=self.fixture(tmp)
            handler=Handler()
            handler.headers["X-MSC-Device-Role"]="owner_admin"
            with patch.dict("os.environ",ENV):
                self.assertEqual(export_http(handler,path,"")[0],403)
                handler.headers["Authorization"]=HEADER
                self.assertEqual(export_http(handler,path,"")[0],200)
                self.assertEqual(export_http(handler,path,"lane=tasks")[0],403)
                handler.headers["Authorization"]=HEADER
                self.assertEqual(export_http(handler,path,"")[0],403)
