import unittest
from services.fabric.msc_rule_applicability import truth,check_condition,applicable

class ApplicabilityDenials(unittest.TestCase):
    def test_unknown_or_malformed_checks_cannot_pass(self):
        valid=check_condition({"a":True},{"fact":"a","op":"eq","value":True})
        for checks in ([{**valid,"truth":"unknown"}],[{**valid,"present":False}],
                       [valid,{**valid,"kind":"unknown"}],[valid,{**valid,"kind":"unless","truth":"true"}]):
            self.assertFalse(applicable(checks))

    def test_invalid_operator_or_condition_metadata_held(self):
        self.assertIsNone(truth(1,[],1))
        for condition in ({"fact":[],"op":"eq","value":1},{"fact":"x","op":"eq","value":1,"kind":[]},
                          {"fact":"x","op":[],"value":1}):
            result=check_condition({"x":1},condition)
            self.assertEqual(result["truth"],"unknown")
            self.assertFalse(result["passed"])

    def test_known_false_exception_still_allowed_only_with_premise(self):
        premise=check_condition({"a":True},{"fact":"a","op":"eq","value":True})
        exception=check_condition({"b":False},{"fact":"b","op":"eq","value":True,"kind":"unless"})
        self.assertTrue(applicable([premise,exception]))
        self.assertFalse(applicable([exception]))
