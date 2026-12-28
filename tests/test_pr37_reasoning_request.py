import hashlib
import io
import unittest
from email.message import Message
from unittest.mock import Mock
from services.fabric.msc_reasoning_request import (validate_inputs,preflight_http,SCHEMA,TOKEN_HASH_ENV,
    NATIVE_BUDGET,SOURCE_LANES,OUTPUT_SCHEMA,read_cycle_body)
from services.fabric.msc_cognitive_cycle import CognitiveCycleEngine


TOKEN="fixture-reasoning-token-"+"x"*32
ENV={TOKEN_HASH_ENV:hashlib.sha256(TOKEN.encode()).hexdigest()}


def body():
    return {"contract_revision":1,"goal":"fixture","observations":{"state":"known"},
            "constraints":["review required"],"reasoning_request":{"schema":SCHEMA,
                "output_schema":OUTPUT_SCHEMA,"evidence_scope":{"project":"legacy-shared","sources":list(SOURCE_LANES)},
                "budget":dict(NATIVE_BUDGET)}}


class ReasoningRequestTests(unittest.TestCase):
    def test_explicit_grant_required_before_dispatch(self):
        for headers,env in (({},ENV),({"Authorization":"Bearer "+TOKEN},{})):
            with self.assertRaises(PermissionError):
                preflight_http(body(),headers,environ=env)
        headers=Message()
        headers["Authorization"]="Bearer "+TOKEN
        headers["Authorization"]="Bearer "+TOKEN
        with self.assertRaises(PermissionError):
            preflight_http(body(),headers,environ=ENV)

    def test_valid_contract_is_not_execution_authority(self):
        inputs,receipt=preflight_http(body(),{"Authorization":"Bearer "+TOKEN},environ=ENV)
        self.assertEqual(inputs["constraints"],["review required"])
        self.assertTrue(receipt["explicit_scope_grant_checked"])
        self.assertFalse(receipt["grants_authority"])
        self.assertFalse(receipt["project_isolation_verified"])

    def test_invalid_budget_scope_output_and_revision_held(self):
        for key,value in (("budget",{**NATIVE_BUDGET,"logic_rounds":9}),
                          ("evidence_scope",{"project":"other","sources":["private"]}),
                          ("output_schema","external_execution")):
            request=body()
            request["reasoning_request"][key]=value
            with self.assertRaises(ValueError):
                preflight_http(request,{"Authorization":"Bearer "+TOKEN},environ=ENV)

    def test_no_silent_coercion_truncation_or_nonfinite_input(self):
        for args in ((123,{},[]),("x",[],[]),("x",{},[1]),("x",{},["a"]*33),
                     ("x",{" x":1},[]),("x",{"a":float("nan")},[]),
                     ("x",{"a":10**100},[]),("x",{"a":[0]*65},[]),
                     ("x",{str(i):"z"*4000 for i in range(20)},[])):
            with self.subTest(args=str(args)[:80]),self.assertRaises(ValueError):
                validate_inputs(*args)

    def test_direct_native_engine_invalid_input_no_fabric_phase(self):
        engine=object.__new__(CognitiveCycleEngine)
        engine.fabric=Mock()
        with self.assertRaises(ValueError):
            engine.run(goal="fixture",constraints=["x"]*33)
        engine.fabric.pulse.assert_not_called()

    def test_legacy_compatible_but_scope_not_verified(self):
        inputs,receipt=preflight_http({"goal":"fixture","observations":{},"constraints":[]},{},environ={})
        self.assertEqual(inputs["goal"],"fixture")
        self.assertEqual(receipt["mode"],"legacy_shared_compatibility")
        self.assertFalse(receipt["explicit_scope_grant_checked"])

    def test_duplicate_json_or_ambiguous_framing_never_reaches_preflight(self):
        for raw in (b'{"goal":"a","goal":"b"}',b'{"goal":"a","observations":{"x":NaN}}'):
            headers=Message()
            headers["Content-Length"]=str(len(raw))
            headers["Content-Type"]="application/json"
            with self.assertRaises(ValueError):
                read_cycle_body(headers,io.BytesIO(raw))
        raw=b'{"goal":"fixture"}'
        headers=Message()
        headers["Content-Length"]=str(len(raw))
        headers["Content-Length"]=str(len(raw))
        headers["Content-Type"]="application/json"
        stream=io.BytesIO(raw)
        with self.assertRaises(ValueError):
            read_cycle_body(headers,stream)
        self.assertEqual(stream.tell(),0)
        del headers["Content-Length"]
        headers["Content-Length"]=str(len(raw))
        self.assertEqual(read_cycle_body(headers,io.BytesIO(raw)),{"goal":"fixture"})
