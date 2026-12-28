import json
import unittest
from services.fabric.msc_model_response_validation import SCHEMA,validate
from services.fabric.msc_context_budget import canonical

def payload(**changes):
    p={"schema":SCHEMA,"run_id":"r","request_sha256":"a"*64,
       "proposals":[{"kind":"review","text":"Review evidence.","capability_id":None,"execution_allowed":False}]}
    p.update(changes)
    return p

def check(p):
    return validate(canonical(p),run_id="r",request_digest="a"*64)

class ModelResponseValidationTests(unittest.TestCase):
    def test_review_never_dispatches(self):
        r=check(payload())
        self.assertTrue(r["accepted_for_review_only"])
        self.assertFalse(r["external_dispatch_allowed"])
    def test_unknown_capability_rejected(self):
        p=payload()
        p["proposals"][0]["capability_id"]="unregistered.export"
        with self.assertRaises(ValueError):
            check(p)
    def test_known_write_capability_rejected(self):
        p=payload()
        p["proposals"][0]["capability_id"]="world.observe"
        with self.assertRaises(ValueError):
            check(p)
    def test_known_read_is_reference_only(self):
        p=payload()
        p["proposals"][0]["capability_id"]="world.state"
        a=check(p)["authorization_checks"][0]
        self.assertFalse(a["dispatch_allowed"])
        self.assertFalse(a["permission_verified"])
    def test_forged_tool_result_or_approval_rejected(self):
        for field,value in (("tool_result",{"ok":True}),("execution_allowed",True),("approved",True)):
            p=payload()
            p["proposals"][0][field]=value
            with self.assertRaises(ValueError):
                check(p)
    def test_wrong_request_duplicate_and_malformed_rejected(self):
        for raw in (canonical(payload(run_id="other")),b'{"schema":1,"schema":2}',b'[]',b'{"x":NaN}'):
            with self.assertRaises(ValueError):
                validate(raw,run_id="r",request_digest="a"*64)
