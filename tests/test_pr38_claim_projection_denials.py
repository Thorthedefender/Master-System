import unittest
from test_pr37_claim_verification import fixture
from services.fabric.msc_claim_verification import verify_claims,candidate_facts

class ClaimProjectionDenials(unittest.TestCase):
    def test_invalid_manifest_graph_or_trace_held(self):
        for change in (lambda x:x["manifest"].update(items={}),
                       lambda x:x["graph"].update(disagreements={}),
                       lambda x:x["logical"].update(trace=[None])):
            x=fixture()
            change(x)
            with self.assertRaisesRegex(ValueError,"invalid_claim_projection"):
                verify_claims(**x)

    def test_receipt_with_invalid_or_authorizing_metadata_held(self):
        x=fixture()
        r=verify_claims(**x)
        for bad in ({**r,"unsupported_applied_keys":"first"},
                    {**r,"source_grants_verified":True},
                    {**r,"externally_verified_claim_count":1}):
            with self.assertRaisesRegex(ValueError,"claim_verification_receipt_mismatch"):
                candidate_facts(x["logical"],bad)

    def test_candidate_projection_does_not_mutate_original_audit(self):
        x=fixture()
        x["logical"]["facts"]["nested"]={"value":1}
        x["seed"]["nested"]={"value":1}
        r=verify_claims(**x)
        projection=candidate_facts(x["logical"],r)
        projection["nested"]["value"]=9
        self.assertEqual(x["logical"]["facts"]["nested"]["value"],1)
