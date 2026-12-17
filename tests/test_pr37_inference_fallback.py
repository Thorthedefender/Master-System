import unittest
from services.fabric.msc_inference_fallback import negotiate,verify_cycle_fallback
from services.fabric.msc_reasoning_model_registry import NATIVE
from services.fabric.msc_context_manifest import ContextHold

def fixture(**kw):
    return dict(primary=NATIVE,fallback="",available=True,goal="review",observations={"x":1},constraints=["hold"],run_id="run",scoped=True)|kw

class InferenceFallbackTests(unittest.TestCase):
    def test_native_without_fallback(self):
        selection,receipt=negotiate(**fixture())
        self.assertEqual(selection["model_id"],NATIVE)
        self.assertFalse(receipt["fallback_used"])
    def test_explicit_fallback_preserves_contract(self):
        _,a=negotiate(**fixture())
        selection,b=negotiate(**fixture(primary="unavailable",fallback=NATIVE))
        self.assertEqual(a["contract"],b["contract"])
        self.assertEqual(selection["model_id"],NATIVE)
        self.assertTrue(b["fallback_used"])
        self.assertFalse(b["post_failure_retry_allowed"])
    def test_unconfigured_fallback_holds(self):
        with self.assertRaises(ContextHold):
            negotiate(**fixture(primary="unavailable"))
    def test_missing_native_adapter_holds(self):
        with self.assertRaises(ContextHold):
            negotiate(**fixture(primary="unavailable",fallback=NATIVE,available=False))
    def test_invalid_fallback_rejected(self):
        for value in ("writing-http",NATIVE,"native-symbolic-v1,other"):
            with self.assertRaises(ContextHold):
                negotiate(**fixture(fallback=value))
    def test_receipt_tamper_rejected(self):
        args=fixture(primary="unavailable",fallback=NATIVE)
        s,r=negotiate(**args)
        cycle={"goal":args["goal"],"observations":args["observations"],"constraints":args["constraints"],
            "runtime_context":{"run_id":"run"},"context_manifest":{"scope_admission_checked":True},
            "evidence":{"model_selection":s,"inference_fallback":r}}
        verify_cycle_fallback(cycle)
        cycle["constraints"]=[]
        with self.assertRaises(ValueError):
            verify_cycle_fallback(cycle)
