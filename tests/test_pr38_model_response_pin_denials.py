import unittest
from test_pr37_model_response_validation import payload,check
from services.fabric.msc_model_response_validation import validate
from services.fabric.msc_context_budget import canonical

class ModelResponsePinDenials(unittest.TestCase):
    def test_invalid_binding_metadata_rejected(self):
        for run,digest in ((None,"a"*64),(" ","a"*64),("r",None),("r","not-a-digest")):
            raw=canonical(payload(run_id=run,request_sha256=digest))
            with self.assertRaisesRegex(ValueError,"model_response_validation_failed"):
                validate(raw,run_id=run,request_digest=digest)

    def test_oversized_run_reference_held(self):
        run="a"*257
        with self.assertRaisesRegex(ValueError,"model_response_validation_failed"):
            validate(canonical(payload(run_id=run)),run_id=run,request_digest="a"*64)

    def test_valid_review_remains_non_authorizing(self):
        result=check(payload())
        self.assertFalse(result["grants_authority"])
        self.assertFalse(result["external_model_called"])
        self.assertFalse(result["external_dispatch_allowed"])
