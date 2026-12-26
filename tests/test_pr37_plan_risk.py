import unittest
from services.fabric.msc_plan_risk import classify,parse,SCHEMA

def step(effect="potential_mutation",risk="low"):
    return {"step_id":"a","required":True,"declared_effect":effect,
            "reported_estimate":{"maximum_reported_risk":risk} if risk else None}
def report(scope="same_project",reversibility="reversible_claimed"):
    return {"step_id":"a","scope":scope,"reversibility":reversibility}
class RiskTests(unittest.TestCase):
    def test_mutation_cannot_be_low(self):
        self.assertEqual(classify(step(),report())["tier"],"high")
    def test_irreversible_critical(self):
        self.assertEqual(classify(step(),report(reversibility="irreversible"))["tier"],"critical")
    def test_cross_project_external_critical(self):
        for scope in ("cross_project","external"):
            self.assertEqual(classify(step(),report(scope))["tier"],"critical")
    def test_unknown_retains_critical_floor(self):
        r=classify(step("unknown"),report("external"))
        self.assertEqual(r["tier"],"unknown")
        self.assertEqual(r["minimum_known_tier"],"critical")
        self.assertTrue(r["review_hold"])
    def test_read_is_not_no_effect_proof(self):
        r=classify(step("declared_read"),report(reversibility="not_applicable"))
        self.assertEqual(r["tier"],"moderate")
        self.assertFalse(r["actual_risk_verified"])
        self.assertFalse(r["dispatch_allowed"])
    def test_missing_estimate_unknown(self):
        self.assertEqual(classify(step(risk=None),report())["tier"],"unknown")
    def test_mutation_not_applicable_rejected_as_unknown(self):
        self.assertEqual(classify(step(),report(reversibility="not_applicable"))["tier"],"unknown")
    def test_duplicate_and_invalid_scope(self):
        graph={"declared":True,"steps":[{"id":"a"}]}
        for rows in ([report(),report()],[report("anything")]):
            with self.assertRaises(ValueError):parse({"plan_risk":{"schema":SCHEMA,"steps":rows}},graph)
