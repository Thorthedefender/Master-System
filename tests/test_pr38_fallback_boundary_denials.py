import unittest
from unittest.mock import patch
from test_pr37_inference_fallback import fixture
from services.fabric.msc_inference_fallback import negotiate,verify_cycle_fallback
from services.fabric.msc_context_manifest import ContextHold

class FallbackBoundaryDenials(unittest.TestCase):
    def test_malformed_request_is_held_before_selection(self):
        for changes in ({"run_id":""},{"observations":[]},{"constraints":None}):
            with patch("services.fabric.msc_inference_fallback.select") as selector:
                with self.assertRaises(ContextHold):
                    negotiate(**fixture(**changes))
                selector.assert_not_called()

    def test_malformed_historical_receipt_is_held(self):
        args=fixture()
        selection,receipt=negotiate(**args)
        for changed in ({},{**receipt,"phase":"after_failure"},{**receipt,"post_failure_retry_allowed":True}):
            cycle={"goal":args["goal"],"observations":args["observations"],"constraints":args["constraints"],
                   "runtime_context":{"run_id":"run"},"context_manifest":{"scope_admission_checked":True},
                   "evidence":{"model_selection":selection,"inference_fallback":changed}}
            with self.assertRaisesRegex(ValueError,"inference_fallback_receipt_mismatch"):
                verify_cycle_fallback(cycle)
