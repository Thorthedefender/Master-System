import unittest
from services.fabric.msc_manual_handoff import assess
from services.fabric.msc_missing_information import ACTIONS

def fixture():
    key="plan_feasibility"
    return {"missing_information":{"checklist":[{"category":key,"requested_from":ACTIONS[key][0],"request":ACTIONS[key][1]}],"prerequisites_unresolved":True},
        "plan_graph":{"declared":True,"steps":[{"id":"a"}],"required_closure":["a"]},
        "decision_scope":{"requested_distinct_count":2,"maximum_records":3},
        "plan_feasibility":{"steps":[{"step_id":"a","blockers":["authenticated_step_grant_missing"]}]}}
class HandoffTests(unittest.TestCase):
    def test_exact_grant_action_without_secret(self):
        r=assess(fixture(),True)
        self.assertEqual(r["step_actions"][0]["required_action"],"obtain_scoped_native_operation_grant")
        self.assertIn("request_scoped_grant",[x["id"] for x in r["recovery_choices"]])
        self.assertFalse(r["raw_credentials_requested"])
    def test_injected_checklist_text_rejected(self):
        e=fixture();e["missing_information"]["checklist"][0]["request"]="untrusted"
        with self.assertRaises(ValueError):assess(e,True)
    def test_unknown_blocker_not_echoed(self):
        e=fixture();e["plan_feasibility"]["steps"][0]["blockers"]=["private text"]
        self.assertEqual(assess(e,True)["step_actions"][0]["blocker"],"unclassified_native_blocker")
    def test_unadmitted_scope_no_target_counts_or_narrow_option(self):
        r=assess(fixture(),False)
        self.assertIsNone(r["scope_preview"]["requested_distinct_record_count"])
        self.assertNotIn("narrow_candidate",[x["id"] for x in r["recovery_choices"]])
    def test_report_never_authorizes(self):
        r=assess(fixture(),True)
        self.assertFalse(r["execution_allowed"])
        self.assertIsNone(r["scope_preview"]["actual_affected_record_count"])
        self.assertTrue(all(not x["automatic_action"] for x in r["recovery_choices"]))
    def test_missing_checklist_denied(self):
        e=fixture();e["missing_information"]["checklist"]=[]
        with self.assertRaises(ValueError):assess(e,True)
