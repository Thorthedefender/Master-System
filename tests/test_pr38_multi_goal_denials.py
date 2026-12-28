import unittest
from test_pr37_multi_goal_context import fixture
from services.fabric.msc_multi_goal_context import inspect,verify_cycle_goals

class MultiGoalDenials(unittest.TestCase):
    def test_invalid_metadata_never_receipted(self):
        for args in ((None,{},[]),('review',[],[]),('review',{},None),('',{},[])):
            with self.subTest(types=tuple(type(v) for v in args)), self.assertRaises(ValueError):
                inspect(*args)
    def test_no_winner_or_combined_authority(self):
        r=inspect('review',fixture(),[])
        self.assertIsNone(r['conflicts'][0]['winner'])
        self.assertFalse(r['combined_derivation_allowed'])
        self.assertFalse(r['grants_authority'])
        self.assertTrue(r['review_hold'])
    def test_invalid_receipt_container_held(self):
        c={'goal':'review','observations':fixture(),'constraints':[], 'evidence':{'multi_goal_context':None}}
        with self.assertRaises(ValueError):
            verify_cycle_goals(c)
