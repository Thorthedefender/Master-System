import copy
import tempfile
import unittest
from pathlib import Path
from services.fabric.msc_rule_precedence import ordered_rules,receipt
from services.fabric.msc_logic_rules import LogicRuleStore
from services.fabric.msc_contradiction_graph import guarded_rounds

def rule(ident,priority,value):
    return {"rule_id":ident,"name":ident,"priority":priority,"enabled":True,
            "when":[{"fact":"trigger","op":"eq","value":True}],"then":{"x":value}}

class RulePrecedenceTests(unittest.TestCase):
    def test_reorder_is_identical_even_with_distinct_priorities(self):
        rules=[rule("a",100,True),rule("b",1,False)]
        a=guarded_rounds({"trigger":True},rules,8,set(),None,None)
        b=guarded_rounds({"trigger":True},list(reversed(rules)),8,set(),None,None)
        self.assertEqual(a,b)
        self.assertEqual(a[0],{"trigger":True})
        self.assertTrue(a[3])
        self.assertIsNone(receipt(a[1],a[2],a[3])["conflicts"][0]["winner"])

    def test_equal_priority_order_is_rule_identity(self):
        self.assertEqual([r["rule_id"] for r in ordered_rules([rule("b",5,True),rule("a",5,True)])],["a","b"])

    def test_same_value_is_not_conflict(self):
        facts,trace,keys,held=guarded_rounds({"trigger":True},[rule("b",1,True),rule("a",1,True)],8,set(),None,None)
        self.assertTrue(facts["x"])
        self.assertFalse(held)
        self.assertEqual(keys,[])

    def test_seed_cannot_be_overwritten(self):
        facts,trace,keys,held=guarded_rounds({"trigger":True,"x":False},[rule("a",100,True)],8,set(),None,None)
        self.assertFalse(facts["x"])
        self.assertEqual(keys,["x"])
        self.assertTrue(held)

    def test_duplicate_identity_rejected(self):
        with self.assertRaises(ValueError):
            ordered_rules([rule("a",1,True),rule("a",2,False)])

    def test_legacy_direct_evaluation_also_holds_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=LogicRuleStore(Path(tmp)/"logic.sqlite3")
            for value in (True,False):
                store.create_rule(name=str(value),when=[{"fact":"trigger","op":"eq","value":True}],then={"x":value})
            r=store.evaluate({"trigger":True})
            self.assertNotIn("x",r["facts"])
            self.assertTrue(r["contradiction_guard"]["all_rule_derivations_held"])
            self.assertFalse(r["rule_precedence"]["priority_confers_authority"])
