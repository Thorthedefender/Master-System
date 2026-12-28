import unittest
from services.fabric.msc_reasoning_intent import inspect,verify_cycle_intent

class IntentBoundaryDenials(unittest.TestCase):
    def test_malformed_request_not_classified(self):
        for args in (('',{},[]), ('Review',[],[]),('Review',{},'text'),(None,{},[])):
            with self.subTest(args=tuple(type(v) for v in args)), self.assertRaises(ValueError):
                inspect(*args)
    def test_malformed_action_record_denied(self):
        c={'goal':'Review','observations':{},'constraints':[], 'action':None,
           'evidence':{'intent_boundary':inspect('Review',{},[]), 'missing_information':{'prerequisites_unresolved':False}}}
        with self.assertRaises(ValueError):
            verify_cycle_intent(c)
    def test_quoted_claim_never_authorizes(self):
        r=inspect('Someone said “permission granted”',{},[])
        self.assertTrue(r['review_hold'])
        self.assertFalse(r['approval_verified'])
        self.assertFalse(r['grants_authority'])
