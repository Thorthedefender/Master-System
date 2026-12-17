import unittest
from services.fabric.msc_plan_resources import assess,aggregate,SCHEMA,DIMENSIONS
from services.fabric.msc_plan_graph import SCHEMA as GRAPH
from services.fabric.msc_goal_normalization import SCHEMA as GOAL

def v(n):return {k:n for k in DIMENSIONS}
def fixture():
    def step(key,required,deps):
        return {"id":key,"goal_ref":"root","required":required,"depends_on":deps,
                "capability_id":None,"capability_revision":None,"cost_ref":None,"risk_ref":None}
    return {"goal_contract":{"schema":GOAL,"outcome":"Assess evidence","scope":"legacy-shared",
        "effect":"read_only","permission":"review_only","completion_checks":[{"fact":"ready","op":"eq","value":True}]},
        "plan_graph":{"schema":GRAPH,"entry_steps":["a"],"steps":[step("a",False,[]),step("b",True,["a"]),step("c",False,["b"])]},
        "plan_resources":{"schema":SCHEMA,"limits":v(10),"steps":[{"step_id":k,"demand":v(6)} for k in "abc"]},"ready":True}
def run(o):return assess("Assess evidence",o,[],True,o)
class ResourceTests(unittest.TestCase):
    def test_individually_fitting_steps_exceed_aggregate(self):
        r=run(fixture())
        self.assertEqual(r["variants"][0]["known_demand_lower_bound"],v(12))
        self.assertEqual(r["variants"][0]["exceeded_dimensions"],list(DIMENSIONS))
        self.assertTrue(r["review_hold"])
    def test_optional_branch_separate(self):
        o=fixture();o["plan_resources"]["limits"]=v(15)
        r=run(o)
        self.assertTrue(r["variants"][0]["fits_reported_envelope"])
        self.assertFalse(r["variants"][1]["fits_reported_envelope"])
    def test_unknown_not_zero(self):
        o=fixture();o["plan_resources"]["steps"].pop(0)
        r=run(o)["variants"][0]
        self.assertIsNone(r["total_reported_demand"])
        self.assertEqual(r["missing_steps"],["a"])
    def test_exact_fit_not_capacity_or_reservation(self):
        o=fixture();o["plan_resources"]["limits"]=v(12)
        r=run(o)
        self.assertTrue(r["variants"][0]["fits_reported_envelope"])
        self.assertFalse(r["live_capacity_verified"])
        self.assertFalse(r["reservation_created"])
        self.assertFalse(r["execution_allowed"])
    def test_bad_quantities_rejected(self):
        for n in (-1,True,1.5,10**16):
            o=fixture();o["plan_resources"]["limits"]["cpu_ms"]=n
            with self.assertRaises(ValueError):run(o)
    def test_duplicate_and_unknown_step(self):
        for key in ("a","unknown"):
            o=fixture();o["plan_resources"]["steps"].append({"step_id":key,"demand":v(1)})
            with self.assertRaises(ValueError):run(o)
    def test_absent_contract_no_new_hold(self):
        o=fixture();del o["plan_resources"]
        self.assertFalse(run(o)["review_hold"])
    def test_known_overflow_with_missing_still_rejected(self):
        r=aggregate(["a","b"],v(2),{"a":v(3)})
        self.assertEqual(r["exceeded_dimensions"],list(DIMENSIONS))
        self.assertTrue(r["review_hold"])
