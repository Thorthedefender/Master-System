import unittest
from test_pr37_step_consistency import fixture,run
from services.fabric.msc_step_consistency import assess,filter_facts

class StepConsistencyDenials(unittest.TestCase):
    def test_duplicate_assumption_address_held(self):
        l,r=fixture()
        _,ledger=run(l,r)
        ledger["assumptions"]["duplicate"]={**ledger["assumptions"]["a"]}
        with self.assertRaisesRegex(ValueError,"step_consistency_projection_invalid"):
            assess(l,r,ledger)

    def test_malformed_result_never_filters_as_authorized(self):
        l,r=fixture()
        receipt,_=run(l,r,False)
        for changed in ({**receipt,"invalidated_keys":"x"},{**receipt,"review_hold":False},
                        {**receipt,"grants_authority":True}):
            with self.assertRaisesRegex(ValueError,"step_consistency_receipt_invalid"):
                filter_facts(l["facts"],changed)

    def test_filter_is_detached_from_raw_facts(self):
        l,r=fixture()
        l["facts"]["nested"]={"value":1}
        receipt,_=run(l,r)
        projected=filter_facts(l["facts"],receipt)
        projected["nested"]["value"]=2
        self.assertEqual(l["facts"]["nested"]["value"],1)
