import unittest
from services.fabric.msc_goal_normalization import normalize,assess,SCHEMA,FIELD

def fixture(effect="read_only"):
    return {FIELD:{"schema":SCHEMA,"outcome":"Assess reported temperature","scope":"legacy-shared",
        "effect":effect,"permission":"review_only","completion_checks":[{"fact":"temperature","op":"lte","value":30}]},
        "temperature":25}

class GoalNormalizationTests(unittest.TestCase):
    def test_explicit_read_goal_projection_only(self):
        obs=fixture()
        r=assess("Assess temperature",obs,["retain evidence"],True,{"temperature":25})
        self.assertFalse(r["review_hold"])
        self.assertTrue(r["completion_conditions_matched_in_projection"])
        self.assertFalse(r["actual_goal_completion_verified"])
        self.assertFalse(r["execution_allowed"])
    def test_legacy_goal_held(self):
        self.assertTrue(normalize("Assess temperature",{},[],False)["review_hold"])
    def test_write_or_ambiguous_goal_held(self):
        self.assertTrue(normalize("What if we deploy?",fixture(),[],True)["review_hold"])
        self.assertTrue(normalize("Assess temperature",fixture("write_requested"),[],True)["review_hold"])
    def test_scope_and_permission_not_caller_granted(self):
        self.assertTrue(normalize("Assess temperature",fixture(),[],False)["review_hold"])
        for key,value in (("scope","other"),("permission","execute")):
            obs=fixture()
            obs[FIELD][key]=value
            with self.assertRaises(ValueError):
                normalize("Assess temperature",obs,[],True)
    def test_missing_or_violated_condition_holds(self):
        for facts in ({},{"temperature":31}):
            self.assertTrue(assess("Assess temperature",fixture(),[],True,facts)["review_hold"])
    def test_self_attestation_rejected(self):
        for key in ("success","goal_contract","confidence","may_execute"):
            obs=fixture()
            obs[FIELD]["completion_checks"]=[{"fact":key,"op":"eq","value":True}]
            with self.assertRaises(ValueError):
                normalize("Assess temperature",obs,[],True)
    def test_constraints_and_input_bound(self):
        a=normalize("Assess temperature",fixture(),["one"],True)
        b=normalize("Assess temperature",fixture(),["two"],True)
        self.assertNotEqual(a["request_sha256"],b["request_sha256"])
        self.assertNotEqual(a["constraints_sha256"],b["constraints_sha256"])
