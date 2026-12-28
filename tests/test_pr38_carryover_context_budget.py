import unittest
from services.fabric.msc_context_budget import ContextBudget,MAX_CONTEXT_BYTES

class ContextBudgetBoundsTests(unittest.TestCase):
    def test_limits_are_bounded_and_not_mutable(self):
        for limit in (True,1.0,MAX_CONTEXT_BYTES+1):
            with self.assertRaises(ValueError):ContextBudget("fixture",{},[],limit=limit)
        budget=ContextBudget("fixture",{},[])
        with self.assertRaises(AttributeError):budget.limit=MAX_CONTEXT_BYTES+1
    def test_invalid_optional_input_does_not_consume_lane(self):
        budget=ContextBudget("fixture",{},[])
        with self.assertRaises(ValueError):budget.select("memory",[],item_limit=True)
        with self.assertRaises(ValueError):budget.select("memory",{})
        self.assertEqual(budget.select("memory",[]),[])
        budget.select("world",[]);budget.select("association",[])
        self.assertTrue(budget.receipt()["all_mandatory_retained"])
    def test_receipt_is_detached_and_mandatory_count_fixed(self):
        budget=ContextBudget("fixture",{},["mandatory"],limit=200)
        budget.select("memory",[{"content":"x"*300}]);budget.select("world",[]);budget.select("association",[])
        first=budget.receipt()
        first["omitted"]["memory"]["byte_budget"]=99
        budget.mandatory["constraints"].clear()
        self.assertEqual(budget.receipt()["omitted"]["memory"]["byte_budget"],1)
        self.assertEqual(budget.receipt()["constraint_count"],1)
