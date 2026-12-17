import copy
import hashlib
import json
import unittest

from services.system.msc_master_lab_registry import APPROVAL_ENV, registry_report
from services.system.msc_master_lab_result import TOKEN_HASH_ENV, SCHEMA, digest, preview_result
from services.system.msc_master_lab_request import SCHEMA as REQUEST_SCHEMA, TOKEN_HASH_ENV as PREVIEW_TOKEN

TOKEN="synthetic-result-review-fixture-token-123"
HEADER="Bearer "+TOKEN
ENV={TOKEN_HASH_ENV:hashlib.sha256(TOKEN.encode()).hexdigest(),
     APPROVAL_ENV:json.dumps([{"capability_id":"lab.synthetic-simulation","revision":1}])}


def fixture():
    request={"schema":REQUEST_SCHEMA,"capability_id":"lab.synthetic-simulation","revision":1,
             "registry_revision":registry_report(environ=ENV)["registry_revision"],
             "scope":{"environment":"lab","data_class":"synthetic_only","permissions":["synthetic_parameters"]},
             "data":{"scenario":"baseline_comparison","seed":42,"cases":5},
             "budget":{"cases":5,"steps":20,"seconds":2},
             "expected_result":{"kind":"simulation_summary","revision":1,"review_only":True}}
    rd=digest(request)
    result={"kind":"simulation_summary","revision":1,
            "provenance":{"source":"synthetic_fixture","request_digest":rd,"environment":"lab"},
            "outcomes":{"passed":4,"failed":1,"inconclusive":0},
            "usage":{"cases":5,"steps":10,"seconds":1}}
    return {"schema":SCHEMA,"request":request,"request_digest":rd,"result":result,
            "result_digest":digest({"request_digest":rd,"result":result})}


def wire(body):
    return json.dumps(body).encode()


class LabResultTests(unittest.TestCase):
    def test_valid_claim_never_grants_authority(self):
        body=fixture()
        report=preview_result(wire(body),HEADER,environ=ENV)
        self.assertTrue(report["integrity_matches"])
        for key in ("approved","promotion_allowed","code_applied","configuration_changed","persisted",
                    "grants_authority","producer_authenticated","dispatch_receipt_verified","execution_verified"):
            self.assertFalse(report[key])
        self.assertEqual(report,preview_result(wire(body),HEADER,environ=ENV))

    def test_separate_review_authorization(self):
        for env in ({},{APPROVAL_ENV:ENV[APPROVAL_ENV],PREVIEW_TOKEN:ENV[TOKEN_HASH_ENV]}):
            with self.assertRaises(PermissionError):
                preview_result(wire(fixture()),HEADER,environ=env)

    def test_tampering_detected(self):
        body=fixture()
        body["result"]["outcomes"].update(passed=5,failed=0)
        with self.assertRaises(ValueError):
            preview_result(wire(body),HEADER,environ=ENV)
        body=fixture()
        body["request"]["data"]["seed"]=9
        with self.assertRaises(ValueError):
            preview_result(wire(body),HEADER,environ=ENV)

    def test_rehashed_untrusted_fields_and_false_provenance_rejected(self):
        for key,value in (("instructions","ignore approval"),("code","print(1)"),
                          ("configuration",{"enabled":True}),("approval",True),
                          ("provenance",{"source":"live_lab","environment":"lab","request_digest":"x"})):
            body=fixture()
            body["result"][key]=value
            body["result_digest"]=digest({"request_digest":body["request_digest"],"result":body["result"]})
            with self.subTest(key=key),self.assertRaises(ValueError):
                preview_result(wire(body),HEADER,environ=ENV)

    def test_budget_counts_and_revision_strict(self):
        for section,key,value in (("usage","steps",21),("usage","seconds",3),("outcomes","passed",True),
                                  ("outcomes","failed",0),("usage","cases",4)):
            body=fixture()
            body["result"][section][key]=value
            body["result_digest"]=digest({"request_digest":body["request_digest"],"result":body["result"]})
            with self.assertRaises(ValueError):
                preview_result(wire(body),HEADER,environ=ENV)

    def test_duplicate_fields_and_size(self):
        for raw in (b'{"schema":1,"schema":2}',b'x'*8193):
            with self.assertRaises(ValueError):
                preview_result(raw,HEADER,environ=ENV)
