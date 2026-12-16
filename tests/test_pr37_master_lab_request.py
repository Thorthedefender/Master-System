import copy
import hashlib
import io
import json
import unittest
from email.message import Message
from unittest.mock import patch

from services.system.msc_master_lab_registry import APPROVAL_ENV, registry_report
from services.system.msc_master_lab_request import TOKEN_HASH_ENV, SCHEMA, preview_request, request_http

TOKEN="synthetic-lab-preview-fixture-token-123"
HEADER="Bearer "+TOKEN
ENV={TOKEN_HASH_ENV:hashlib.sha256(TOKEN.encode()).hexdigest(),
     APPROVAL_ENV:json.dumps([{"capability_id":"lab.synthetic-simulation","revision":1}])}


def fixture():
    return {"schema":SCHEMA,"capability_id":"lab.synthetic-simulation","revision":1,
            "registry_revision":registry_report(environ=ENV)["registry_revision"],
            "scope":{"environment":"lab","data_class":"synthetic_only","permissions":["synthetic_parameters"]},
            "data":{"scenario":"baseline_comparison","seed":42,"cases":5},
            "budget":{"cases":5,"steps":20,"seconds":2},
            "expected_result":{"kind":"simulation_summary","revision":1,"review_only":True}}


def encode(body):
    return json.dumps(body).encode()


class LabRequestTests(unittest.TestCase):
    def test_valid_preview_is_deterministic_non_dispatch(self):
        body=fixture()
        result=preview_request(encode(body),HEADER,environ=ENV)
        self.assertEqual(result,preview_request(encode(dict(reversed(list(body.items())))),HEADER,environ=ENV))
        for key in ("runtime_available","dispatch_performed","persisted","sandbox_control_allowed",
                    "production_write_allowed","grants_authority","budget_enforced_at_execution"):
            self.assertFalse(result[key])

    def test_default_deny_and_unapproved_capability(self):
        for env in ({},{APPROVAL_ENV:ENV[APPROVAL_ENV]},{TOKEN_HASH_ENV:ENV[TOKEN_HASH_ENV]}):
            with self.assertRaises(PermissionError):
                preview_request(encode(fixture()),HEADER,environ=env)
        body=fixture()
        body["capability_id"]="lab.invariant-check"
        with self.assertRaises(PermissionError):
            preview_request(encode(body),HEADER,environ=ENV)

    def test_unapproved_fields_and_data_permissions_rejected(self):
        for section,key,value in (("data","raw_source","private"),("data","command","run"),
                                  ("data","scenario","https://example.invalid"),("scope","environment","production"),
                                  ("scope","permissions",["synthetic_parameters","person_records"]),
                                  ("expected_result","review_only",False),("scope","path","/data")):
            body=fixture()
            body[section][key]=value
            with self.subTest(section=section,key=key),self.assertRaises(ValueError):
                preview_request(encode(body),HEADER,environ=ENV)

    def test_budget_and_revision_rejected(self):
        for section,key,value in (("budget","seconds",31),("budget","cases",6),("budget","steps",True),
                                  ("budget","steps",4),("data","seed",-1),("data","cases",101)):
            body=fixture()
            body[section][key]=value
            with self.assertRaises(ValueError):
                preview_request(encode(body),HEADER,environ=ENV)
        for key,value in (("revision",2),("revision",True),("registry_revision","stale")):
            body=fixture()
            body[key]=value
            with self.assertRaises(ValueError):
                preview_request(encode(body),HEADER,environ=ENV)

    def test_strict_wire_json_and_size(self):
        for raw in (b'{"schema":1,"schema":2}',b'{"data":NaN}',b"x"*4097):
            with self.assertRaises(ValueError):
                preview_request(raw,HEADER,environ=ENV)

    def test_http_denies_before_read_and_validates_framing(self):
        class Handler:
            def __init__(self):
                raw=encode(fixture())
                self.rfile=io.BytesIO(raw)
                self.headers=Message()
                self.headers["Content-Type"]="application/json"
                self.headers["Content-Length"]=str(len(raw))
            def json(self,status,payload):
                return status,payload
        with patch.dict("os.environ",ENV,clear=True):
            handler=Handler()
            self.assertEqual(request_http(handler,"")[0],403)
            self.assertEqual(handler.rfile.tell(),0)
            handler.headers["Authorization"]=HEADER
            handler.headers["Transfer-Encoding"]="chunked"
            self.assertEqual(request_http(handler,"")[0],400)
            self.assertEqual(handler.rfile.tell(),0)
            del handler.headers["Transfer-Encoding"]
            self.assertEqual(request_http(handler,"")[0],200)
