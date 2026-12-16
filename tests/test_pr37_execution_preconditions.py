import unittest
from unittest.mock import patch
from types import SimpleNamespace
from services.fabric.msc_execution_preconditions import assess,core_health
from services.fabric.msc_plan_revision import snapshot
from services.fabric.msc_context_manifest import ContextHold

def cycle():
    c={"cycle_id":"cycle","runtime_context":{"run_id":"run","project":"legacy-shared","principal":"unattributed-local","policy_revision":"v1"},
       "goal":"Review","observations":{},"constraints":[],"context_manifest":{"scope_admission_checked":True},
       "candidate_plan":["review"],"evidence":{"plan_graph":{"declared":False,"steps":[]},"plan_feasibility":{},
       "plan_alternatives":{},"missing_information":{"prerequisites_unresolved":True},"abstention":{"candidate_review_permitted":False}}}
    c["evidence"]["plan_revision"]=snapshot(c)
    return c

class PreconditionsTests(unittest.TestCase):
    def run_check(self,c=None,superseded=False,source_error=None,healthy=True):
        c=c or cycle()
        pin=c["evidence"]["plan_revision"]["revision_sha256"]
        review={"cycle_id":c["cycle_id"],"revision_sha256":pin,"operator_review_attested":True,"execution_approval":False}
        with patch("services.fabric.msc_execution_preconditions.core_health",return_value={"brain":healthy}),patch("services.fabric.msc_execution_preconditions.verify_current_cycle",side_effect=source_error):
            return assess(SimpleNamespace(),c,pin,review,superseded=superseded)
    def test_review_grant_never_dispatch_grant(self):
        r=self.run_check()
        self.assertIn("execution_grant_missing",r["blockers"])
        self.assertFalse(r["execution_allowed"])
        self.assertFalse(r["dispatch_performed"])
    def test_changed_dependency_holds(self):
        r=self.run_check(source_error=ContextHold(["retained_world_revision_changed"]))
        self.assertIn("retained_source_revalidation_failed",r["blockers"])
        self.assertFalse(r["retained_sources_current_at_check"])
    def test_superseded_revision_held(self):
        self.assertIn("revision_superseded_or_unknown",self.run_check(superseded=True)["blockers"])
    def test_unavailable_store_held(self):
        self.assertIn("core_store_probe_failed",self.run_check(healthy=False)["blockers"])
    def test_missing_inventory_held(self):
        self.assertIn("affected_set_not_verified",self.run_check()["blockers"])
    def test_modified_candidate_rejected(self):
        c=cycle();c["candidate_plan"].append("different")
        with self.assertRaises(ValueError):self.run_check(c)
    def test_no_store_path_not_created(self):
        self.assertFalse(any(core_health(SimpleNamespace()).values()))
