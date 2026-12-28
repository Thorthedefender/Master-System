import unittest
from services.fabric.msc_plan_optimization import compare,limits,SCHEMA
from services.fabric.msc_plan_resources import DIMENSIONS

def fixture():
    graph={"required_closure":["a"],"steps":[{"id":"a","depends_on":[]},{"id":"b","depends_on":["a"]}],
           "review_hold":False,"declared":True}
    def alt(key,ids,cost,risk):
        return {"alternative_id":key,"step_ids":ids,"constraint_checks_matched_in_projection":True,
                "estimates":{"currency":"USD","cost_exact":cost,"maximum_reported_risk":risk}}
    alts={"alternatives":[alt("a",["a"],"1","low"),alt("b",["a","b"],"3","high")],"excluded":[]}
    prefs={"review_hold":False,"effective":[{"step_id":"b","prefer":True,"weight":100}]}
    caps={"schema":SCHEMA,"currency":"USD","maximum_cost_minor":200,"maximum_risk":"moderate"}
    return graph,alts,prefs,None,caps,False

class OptimizationTests(unittest.TestCase):
    def test_high_preference_never_overrides_hard_limits(self):
        ranked,rejected=compare(*fixture())
        self.assertEqual([r["alternative_id"] for r in ranked],["a"])
        self.assertIsNone(rejected[0]["preference_score"])
        self.assertIn("reported_cost_limit_exceeded",rejected[0]["reasons"])
        self.assertIn("reported_risk_limit_exceeded",rejected[0]["reasons"])
    def test_preference_orders_only_passing_alternatives(self):
        g,a,p,r,c,h=fixture()
        ranked,_=compare(g,a,p,r,None,h)
        self.assertEqual([x["alternative_id"] for x in ranked],["b","a"])
        self.assertFalse(ranked[0]["dispatch_allowed"])
    def test_unverified_constraint_holds_every_option(self):
        g,a,p,r,c,h=fixture()
        ranked,rejected=compare(g,a,p,r,c,True)
        self.assertEqual(ranked,[])
        self.assertEqual(len(rejected),2)
    def test_dependency_and_mandatory_omission(self):
        g,a,p,r,c,h=fixture();a["alternatives"][1]["step_ids"]=["b"]
        _,rejected=compare(g,a,p,r,None,h)
        self.assertIn("mandatory_or_dependency_omitted",rejected[0]["reasons"])
    def test_resource_aggregate_before_preference(self):
        g,a,p,r,c,h=fixture()
        vector=lambda n:{k:n for k in DIMENSIONS}
        ranked,rejected=compare(g,a,p,(vector(10),{"a":vector(6),"b":vector(6)}),None,h)
        self.assertEqual([x["alternative_id"] for x in ranked],["a"])
        self.assertIn("reported_resource_envelope_held",rejected[0]["reasons"])
    def test_unknown_currency_not_scored(self):
        g,a,p,r,c,h=fixture();a["alternatives"][0]["estimates"]["currency"]="EUR"
        ranked,rejected=compare(g,a,p,r,c,h)
        self.assertEqual(ranked,[])
        self.assertIn("cost_currency_unverified",rejected[0]["reasons"])
    def test_stale_preference_hold(self):
        g,a,p,r,c,h=fixture();p["review_hold"]=True
        self.assertEqual(compare(g,a,p,r,c,h)[0],[])
    def test_invalid_limits(self):
        g,a,p,r,c,h=fixture()
        for n in (-1,True,2.5):
            with self.assertRaises(ValueError):limits({"plan_limits":{**c,"maximum_cost_minor":n}},g)
