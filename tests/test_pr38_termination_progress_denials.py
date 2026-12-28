import unittest
from services.fabric.msc_reasoning_termination import Progress

class TerminationProgressDenials(unittest.TestCase):
    def test_invalid_or_mutable_limit_rejected(self):
        for limit in (True,0,17):
            with self.assertRaisesRegex(ValueError,"reasoning_progress_limit_invalid"):
                Progress({},limit)
        progress=Progress({},1)
        with self.assertRaises(AttributeError):
            progress.limit=16

    def test_invalid_progress_and_false_fixed_point_held(self):
        p=Progress({"a":True},2)
        for number,new in ((True,0),(1,-1),(1,False)):
            with self.assertRaisesRegex(ValueError,"reasoning_progress_round_invalid"):
                p.observe(number,{"a":True},new)
        p.observe(1,{"a":True,"b":True},1)
        with self.assertRaisesRegex(ValueError,"reasoning_termination_reason_invalid"):
            p.finish("fixed_point",{"a":True,"b":True})

    def test_receipt_history_detached(self):
        p=Progress({},2)
        p.observe(1,{"a":True},1)
        result=p.finish("conflict",{})
        result["rounds"][0]["new_key_count"]=99
        self.assertEqual(p.rounds[0]["new_key_count"],1)
