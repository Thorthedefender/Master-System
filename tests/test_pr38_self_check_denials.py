import unittest
from test_pr37_independent_self_check import fixture
from services.fabric.msc_independent_self_check import assess

class SelfCheckDenials(unittest.TestCase):
    def test_invalid_world_error_held(self):
        for raw in ('0',False,-1,float('nan')):
            c=fixture()
            c['world_context']['summary']['average_prediction_error']=raw
            with self.subTest(raw=raw),self.assertRaises(ValueError):
                assess(c)
    def test_malformed_gaps_held(self):
        c=fixture()
        c['context_manifest']['gaps']=''
        with self.assertRaises(ValueError):
            assess(c)
    def test_non_authorizing_receipt(self):
        r=assess(fixture())
        self.assertTrue(r['review_hold'])
        self.assertFalse(r['external_truth_verified'])
        self.assertFalse(r['grants_authority'])
