import tempfile
import unittest
from pathlib import Path
from services.fabric.msc_rule_applicability import check_condition,applicable,truth
from services.fabric.msc_logic_rules import LogicRuleStore

class RuleApplicabilityTests(unittest.TestCase):
    def test_missing_null_and_negative_are_unknown(self):
        for facts in ({},{"x":None}):
            for op,value in (("neq",1),("exists",False),("eq",None)):
                c=check_condition(facts,{"fact":"x","op":op,"value":value})
                self.assertEqual(c["truth"],"unknown")
                self.assertFalse(c["passed"])

    def test_no_numeric_coercion_or_bool_as_int(self):
        self.assertIsNone(truth("5","gt",2))
        self.assertIsNone(truth(True,"gte",1))
        self.assertFalse(truth(True,"eq",1))
        self.assertFalse(truth(True,"in",[1]))
        self.assertFalse(truth([1],"contains",True))

    def test_exception_requires_known_false(self):
        c={"fact":"blocked","op":"eq","value":True,"kind":"unless"}
        self.assertFalse(check_condition({},c)["passed"])
        self.assertFalse(check_condition({"blocked":True},c)["passed"])
        self.assertTrue(check_condition({"blocked":False},c)["passed"])

    def test_scope_and_exception_persist_and_gate_both_modes(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=LogicRuleStore(Path(tmp)/"logic.sqlite3")
            store.create_rule(name="scoped",when=[{"fact":"trigger","op":"eq","value":True},
                {"fact":"region","op":"eq","value":"local","kind":"scope"},
                {"fact":"blocked","op":"eq","value":True,"kind":"unless"}],then={"candidate":True})
            for native in (True,False):
                for facts in ({"trigger":True,"region":"local"},{"trigger":True,"region":"other","blocked":False},
                              {"trigger":True,"region":"local","blocked":True}):
                    self.assertNotIn("candidate",store.evaluate(facts,preserve_conflicts=native)["facts"])
                result=store.evaluate({"trigger":True,"region":"local","blocked":False},preserve_conflicts=native)
                self.assertIs(result["facts"]["candidate"],True)

    def test_scope_only_and_invalid_kind_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=LogicRuleStore(Path(tmp)/"logic.sqlite3")
            for kind in ("scope","unless","nonsense"):
                with self.assertRaises(ValueError):
                    store.create_rule(name="bad",when=[{"fact":"x","op":"eq","value":True,"kind":kind}],then={"y":True})

    def test_unknown_exception_does_not_create_counterexample(self):
        from services.fabric.msc_counterexample_search import search
        rule={"rule_id":"r","enabled":True,"when":[{"fact":"a","op":"eq","value":True},{"fact":"blocked","op":"eq","value":True,"kind":"unless"}],"then":{"x":False}}
        r=search([rule],{"a":True,"x":True},None)
        self.assertFalse(r["opposition_found"])
        self.assertTrue(search([rule],{"a":True,"x":True,"blocked":False},None)["opposition_found"])
