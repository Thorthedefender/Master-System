import unittest
from datetime import datetime,timezone,timedelta
from services.fabric.msc_decision_validity import assess,current,parse,SCHEMA
from services.fabric.msc_plan_graph import SCHEMA as GRAPH
from services.fabric.msc_goal_normalization import SCHEMA as GOAL
from services.fabric.msc_plan_timing import SCHEMA as TIMING

NOW=datetime(2026,1,1,12,tzinfo=timezone.utc)
def fixture():
    return {"goal_contract":{"schema":GOAL,"outcome":"Review inventory","scope":"legacy-shared","effect":"read_only","permission":"review_only","completion_checks":[{"fact":"ready","op":"eq","value":True}]},
       "plan_graph":{"schema":GRAPH,"entry_steps":["a"],"steps":[{"id":"a","goal_ref":"root","required":True,"depends_on":[],"capability_id":None,"capability_revision":None,"cost_ref":None,"risk_ref":None}]}}
def run(o):return assess("Review inventory",o,[],True,NOW.isoformat(),{"revision":1})

class ValidityTests(unittest.TestCase):
    def test_default_and_exact_boundary(self):
        r=run(fixture())
        self.assertTrue(current(r,NOW+timedelta(seconds=899))["within_window"])
        self.assertEqual(current(r,NOW+timedelta(seconds=900))["status"],"expired")
    def test_shorter_explicit_window(self):
        o=fixture();o["decision_validity"]={"schema":SCHEMA,"maximum_age_seconds":5}
        self.assertEqual(current(run(o),NOW+timedelta(seconds=5))["status"],"expired")
    def test_mandatory_deadline_caps_window(self):
        o=fixture();o["plan_timing"]={"schema":TIMING,"deadlines":[{"step_id":"a","deadline":"2026-01-01T12:00:03Z"}]}
        self.assertEqual(current(run(o),NOW+timedelta(seconds=3))["status"],"expired")
    def test_overdue_at_creation(self):
        o=fixture();o["plan_timing"]={"schema":TIMING,"deadlines":[{"step_id":"a","deadline":"2026-01-01T11:00:00Z"}]}
        self.assertTrue(run(o)["review_hold"])
    def test_backward_clock_held(self):
        self.assertEqual(current(run(fixture()),NOW-timedelta(seconds=1))["status"],"not_yet_valid")
    def test_cannot_extend_policy_or_use_bool(self):
        for n in (901,0,True,1.5):
            with self.assertRaises(ValueError):parse({"decision_validity":{"schema":SCHEMA,"maximum_age_seconds":n}},{"declared":True})
    def test_receipt_tamper(self):
        r=run(fixture());r["expires_at"]="2099-01-01T00:00:00Z"
        with self.assertRaises(ValueError):current(r,NOW)
    def test_validity_not_authority(self):
        r=current(run(fixture()),NOW)
        self.assertFalse(r["execution_allowed"]);self.assertTrue(r["source_revalidation_required"])
