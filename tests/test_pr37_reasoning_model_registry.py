import os
import unittest
from unittest.mock import patch
from services.fabric.msc_reasoning_model_registry import NATIVE,CONFIG,REQUIRED,select,configured_selection,bind,verify_cycle_selection
from services.fabric.msc_context_manifest import ContextHold

class Engine:
    def evaluate(self):
        raise AssertionError("selection must not invoke engine")

class ReasoningModelRegistryTests(unittest.TestCase):
    def test_native_default_is_review_only(self):
        with patch.dict(os.environ,{},clear=True):
            r=configured_selection(Engine())
        self.assertEqual(r["model_id"],NATIVE)
        self.assertFalse(r["external_dispatch_allowed"])
        self.assertFalse(r["fallback_performed"])
    def test_unknown_model_is_held(self):
        with patch.dict(os.environ,{CONFIG:"writing-http"}):
            with self.assertRaises(ContextHold):
                configured_selection(Engine())
    def test_missing_adapter_is_held(self):
        with self.assertRaises(ContextHold):
            select(configured=NATIVE,engine_available=False)
    def test_incompatible_capability_and_budget_held(self):
        for kwargs in ({"required":REQUIRED+("tool_execution",)},{"max_rounds":9},{"required":()}):
            with self.assertRaises(ContextHold):
                select(configured=NATIVE,engine_available=True,**kwargs)
    def test_revision_binding_and_request_tamper(self):
        s=select(configured=NATIVE,engine_available=True)
        c={"goal":"review","observations":{},"constraints":[],"runtime_context":{"run_id":"r"},
           "logic":{"rule_replay_snapshot":{"engine":s["revision"],"max_rounds":8,"native":True}}}
        c["evidence"]={"model_selection":bind(s,goal=c["goal"],observations={},constraints=[],run_id="r")}
        verify_cycle_selection(c)
        c["goal"]="changed"
        with self.assertRaises(ValueError):
            verify_cycle_selection(c)
    def test_model_output_cannot_configure_selection(self):
        with patch.dict(os.environ,{CONFIG:NATIVE}):
            s=configured_selection(Engine())
        r=bind(s,goal="review",observations={"model_id":"external"},constraints=[],run_id="r")
        self.assertEqual(r["model_id"],NATIVE)
