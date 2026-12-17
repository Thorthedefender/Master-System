import unittest
from services.fabric.msc_plan_preferences import assess,SCHEMA
from services.fabric.msc_goal_normalization import SCHEMA as GOAL
from services.fabric.msc_plan_graph import SCHEMA as GRAPH

def fixture():
    def step(key,required,deps):
        return {"id":key,"goal_ref":"root","required":required,"depends_on":deps,
            "capability_id":None,"capability_revision":None,"cost_ref":None,"risk_ref":None}
    return {"goal_contract":{"schema":GOAL,"outcome":"Assess evidence","scope":"legacy-shared",
        "effect":"read_only","permission":"review_only","completion_checks":[{"fact":"ready","op":"eq","value":True}]},
        "plan_graph":{"schema":GRAPH,"entry_steps":["a"],"steps":[step("a",False,[]),step("b",True,["a"]),step("c",False,["b"])]},
        "plan_preferences":{"schema":SCHEMA,"current":[{"step_id":"c","prefer":False,"weight":10,"revision":1}],
        "historical":[{"step_id":"c","prefer":True,"weight":100,"revision":20}]},"ready":True}
def run(o,scoped=True):return assess("Assess evidence",o,[],scoped)
class PreferenceTests(unittest.TestCase):
    def test_current_precedes_higher_historical_revision(self):
        r=run(fixture())
        self.assertFalse(r["effective"][0]["prefer"])
        self.assertTrue(r["overrides"][0]["changed"])
    def test_historical_only_is_held(self):
        o=fixture();o["plan_preferences"]["current"]=[]
        r=run(o);self.assertEqual(r["effective"],[])
        self.assertEqual(r["held"][0]["reason"],"historical_preference_unverified")
    def test_mandatory_dependency_cannot_be_excluded(self):
        o=fixture();o["plan_preferences"]["current"][0]["step_id"]="a"
        r=run(o)
        self.assertIn("mandatory_step_cannot_be_excluded",[x["reason"] for x in r["held"]])
    def test_unadmitted_scope_held(self):
        r=run(fixture(),False)
        self.assertEqual(r["effective"],[])
        self.assertTrue(r["review_hold"])
    def test_bad_weights_and_unknown_fields(self):
        for weight in (True,0,101,1.5):
            o=fixture();o["plan_preferences"]["current"][0]["weight"]=weight
            with self.assertRaises(ValueError):run(o)
        o=fixture();o["plan_preferences"]["current"][0]["may_execute"]=True
        with self.assertRaises(ValueError):run(o)
    def test_duplicate_preference_rejected(self):
        o=fixture();o["plan_preferences"]["current"]*=2
        with self.assertRaises(ValueError):run(o)
    def test_no_preference_contract_no_hold(self):
        o=fixture();del o["plan_preferences"]
        self.assertFalse(run(o)["review_hold"])
    def test_no_owner_or_authority_inferred(self):
        r=run(fixture())
        self.assertFalse(r["owner_identity_verified"])
        self.assertFalse(r["hard_constraints_changed"])
        self.assertFalse(r["execution_allowed"])
