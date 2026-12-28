import unittest
from services.fabric.msc_plan_timing import preview,SCHEMA
from services.fabric.msc_plan_graph import SCHEMA as GRAPH_SCHEMA
from services.fabric.msc_goal_normalization import SCHEMA as GOAL_SCHEMA

NOW="2026-01-01T12:00:00+00:00"

def fixture():
    def step(key,required,deps,cap=None):
        return {"id":key,"goal_ref":"root","required":required,"depends_on":deps,
            "capability_id":cap,"capability_revision":1 if cap else None,"cost_ref":None,"risk_ref":None}
    return {"goal_contract":{"schema":GOAL_SCHEMA,"outcome":"Assess evidence","scope":"legacy-shared",
        "effect":"read_only","permission":"review_only","completion_checks":[{"fact":"ready","op":"eq","value":True}]},
        "plan_graph":{"schema":GRAPH_SCHEMA,"entry_steps":["a","c"],"steps":[
        step("a",False,[]),step("b",True,["a"],"world.observe"),step("c",False,[])]},
        "plan_timing":{"schema":SCHEMA,"deadlines":[{"step_id":"b","deadline":"2026-01-01T12:30:00Z"},
        {"step_id":"c","deadline":"2026-01-01T11:00:00Z"}]},"ready":True}

def run(o,constraints=None):
    return preview("Assess evidence",o,constraints or [],True,o,NOW)

class PlanTimingTests(unittest.TestCase):
    def test_required_closure_before_urgent_optional(self):
        r=run(fixture())
        self.assertEqual(r["review_order"],["a","b","c"])
        self.assertEqual(r["rows"][0]["importance"],"mandatory")
        self.assertTrue(r["rows"][0]["deadline_inherited"])
        self.assertEqual(r["rows"][2]["urgency"],"overdue")
    def test_urgent_write_and_constraint_never_dispatch(self):
        r=run(fixture(),['hard:{"fact":"ready","op":"eq","value":false}'])
        self.assertTrue(r["review_hold"])
        self.assertTrue(all(x["review_hold"] and not x["dispatch_allowed"] for x in r["rows"]))
        self.assertFalse(r["urgency_overrides_safety"])
    def test_offset_normalization(self):
        o=fixture()
        o["plan_timing"]["deadlines"][0]["deadline"]="2026-01-01T06:30:00-06:00"
        self.assertEqual(run(o)["rows"][1]["urgency"],"due_within_hour")
    def test_naive_invalid_and_emergency_labels_rejected(self):
        for value in ("2026-01-01T12:30:00","2026-02-30T12:30:00Z","emergency"):
            o=fixture();o["plan_timing"]["deadlines"][0]["deadline"]=value
            with self.assertRaises(ValueError):run(o)
    def test_duplicate_and_unknown_step_rejected(self):
        for key in ("b","unknown"):
            o=fixture();o["plan_timing"]["deadlines"].append({"step_id":key,"deadline":NOW})
            with self.assertRaises(ValueError):run(o)
    def test_order_independent_of_graph_and_deadline_row_order(self):
        o=fixture();a=run(o)
        o["plan_graph"]["steps"].reverse();o["plan_timing"]["deadlines"].reverse()
        b=run(o)
        self.assertEqual(a["review_order"],b["review_order"])
        self.assertEqual(a["rows"],b["rows"])
    def test_legacy_without_timing_and_no_authority(self):
        o=fixture();del o["plan_timing"]
        r=run(o)
        self.assertFalse(r["review_hold"])
        self.assertFalse(r["declared"])
        self.assertFalse(r["execution_allowed"])
    def test_unknown_deadline_not_invented(self):
        o=fixture();o["plan_timing"]["deadlines"]=[{"step_id":"c","deadline":NOW}]
        r=run(o)
        self.assertIsNone(r["rows"][0]["effective_review_deadline"])
        self.assertEqual(r["rows"][0]["urgency"],"unspecified")
