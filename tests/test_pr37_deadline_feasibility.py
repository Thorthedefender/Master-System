import unittest
from datetime import datetime,timezone,timedelta
from services.fabric.msc_deadline_feasibility import estimate
from services.fabric.msc_plan_resources import DIMENSIONS
NOW=datetime(2026,1,1,tzinfo=timezone.utc)
def fixture():
    g={"order":["a","b","c"],"required_closure":["a","c"],
       "steps":[{"id":"a","depends_on":[]},{"id":"b","depends_on":[]},{"id":"c","depends_on":["a"]}]}
    demands={k:{d:1000 for d in DIMENSIONS} for k in g["order"]}
    waves={"review_waves":[{"step_ids":["a"]},{"step_ids":["b"]},{"step_ids":["c"]}]}
    return g,{"c":NOW+timedelta(milliseconds=2500)},NOW,({},demands),waves
class DeadlineTests(unittest.TestCase):
    def test_critical_path(self):
        r=estimate(*fixture())
        self.assertEqual(r["mandatory_critical_path"],["a","c"])
        self.assertEqual(r["mandatory_critical_path_ms"],2000)
        self.assertEqual(r["rows"][0]["status"],"review_schedule_miss_risk")
    def test_impossible_reported_window(self):
        g,t,n,r,w=fixture();t["c"]=n+timedelta(milliseconds=1999)
        self.assertEqual(estimate(g,t,n,r,w)["rows"][0]["status"],"critical_path_exceeds_reported_window")
    def test_exact_deadline_boundary(self):
        g,t,n,r,w=fixture();t["c"]=n+timedelta(milliseconds=3000)
        row=estimate(g,t,n,r,w)["rows"][0]
        self.assertEqual(row["status"],"fits_reported_projection_only")
        self.assertFalse(row["actual_completion_guaranteed"])
    def test_elapsed_deadline(self):
        g,t,n,r,w=fixture();t["c"]=n
        self.assertEqual(estimate(g,t,n,r,w)["rows"][0]["status"],"deadline_elapsed")
    def test_missing_duration_propagates(self):
        g,t,n,r,w=fixture();del r[1]["a"]
        result=estimate(g,t,n,r,w)
        self.assertIsNone(result["mandatory_critical_path_ms"])
        self.assertEqual(result["rows"][0]["status"],"duration_or_schedule_unknown")
    def test_zero_not_assumed_instantaneous(self):
        g,t,n,r,w=fixture();r[1]["a"]["elapsed_ms"]=0
        self.assertIsNone(estimate(g,t,n,r,w)["mandatory_critical_path_ms"])
    def test_capacity_held_schedule_unknown(self):
        g,t,n,r,w=fixture();w["review_waves"]=[]
        self.assertEqual(estimate(g,t,n,r,w)["rows"][0]["status"],"duration_or_schedule_unknown")
    def test_invalid_wave_order_and_duplicate_denied(self):
        g,t,n,r,w=fixture()
        for waves in ([{'step_ids':['c']},{'step_ids':['a']}],[{'step_ids':['a']},{'step_ids':['a']}],[{'step_ids':['a','c']}],[{'step_ids':[]}]):
            with self.assertRaises(ValueError):estimate(g,t,n,r,{'review_waves':waves})
    def test_prerequisite_deadline_miss_propagates(self):
        g,t,n,r,w=fixture();t['a']=n+timedelta(milliseconds=500);t['c']=n+timedelta(seconds=5)
        rows={x['step_id']:x for x in estimate(g,t,n,r,w)['rows']}
        self.assertEqual(rows['c']['status'],'prerequisite_deadline_miss_risk')
    def test_parallel_wave_shortens_projected_finish(self):
        g,t,n,r,w=fixture();w["review_waves"]=[{"step_ids":["a","b"]},{"step_ids":["c"]}]
        self.assertEqual(estimate(g,t,n,r,w)["rows"][0]["review_wave_finish_ms"],2000)

    def test_live_review_recomputes_elapsed_deadline_from_current_clock(self):
        from unittest.mock import patch
        from services.fabric.msc_deadline_feasibility import live_review
        from services.fabric.msc_goal_normalization import digest
        g,t,n,r,w=fixture()
        c={"cycle_id":"c","observations":{},"evidence":{"plan_graph":g}}
        p={"cycle_id":"c","revision_sha256":"r","review_receipt_sha256":"review","execution_allowed":False,"grants_authority":False,**w}
        p["native_parallel_sha256"]=digest(p)
        old={"declared":True,"as_of":NOW.isoformat(),"deadline_sha256":"old"}
        with patch("services.fabric.msc_plan_revision.verify_cycle_plan_revision",return_value={"revision_sha256":"r"}),patch("services.fabric.msc_deadline_feasibility.verify_cycle_deadlines",return_value=old),patch("services.fabric.msc_deadline_feasibility.deadlines",return_value=t),patch("services.fabric.msc_deadline_feasibility.resource_contract",return_value=r):
            result=live_review(c,{"revision_sha256":"r","receipt_sha256":"review"},p,NOW+timedelta(seconds=3))
        self.assertEqual(result["rows"][0]["status"],"deadline_elapsed")
        self.assertFalse(result["completion_guaranteed"])

    def test_known_duration_bound_and_capacity_hold(self):
        from unittest.mock import patch
        from services.fabric.msc_deadline_feasibility import live_review
        from services.fabric.msc_goal_normalization import digest
        g,t,n,r,w=fixture()
        c={"cycle_id":"c","observations":{},"evidence":{"plan_graph":g}}
        p={"cycle_id":"c","revision_sha256":"r","review_receipt_sha256":"review","execution_allowed":False,"grants_authority":False,**w}
        p["native_parallel_sha256"]=digest(p)
        f={"cycle_id":"c","revision_sha256":"r","review_receipt_sha256":"review","execution_allowed":False,"grants_authority":False,
            "resource_check":{"blockers":["host_review_headroom_insufficient"]}}
        f["live_feasibility_sha256"]=digest(f)
        old={"declared":True,"as_of":NOW.isoformat(),"deadline_sha256":"old"}
        review={"revision_sha256":"r","receipt_sha256":"review"}
        with patch("services.fabric.msc_plan_revision.verify_cycle_plan_revision",return_value={"revision_sha256":"r"}),patch("services.fabric.msc_deadline_feasibility.verify_cycle_deadlines",return_value=old),patch("services.fabric.msc_deadline_feasibility.deadlines",return_value=t),patch("services.fabric.msc_deadline_feasibility.resource_contract",return_value=r):
            t["c"]=NOW+timedelta(seconds=5)
            result=live_review(c,review,p,NOW,feasibility=f)
            self.assertEqual(result["rows"][0]["status"],"current_capacity_held")
            del r[1]["a"];t["c"]=NOW+timedelta(milliseconds=999)
            result=live_review(c,review,p,NOW,feasibility=f)
            self.assertEqual(result["rows"][0]["status"],"known_duration_lower_bound_exceeds_window")
            self.assertEqual(result["rows"][0]["known_reported_duration_lower_bound_ms"],1000)
            with self.assertRaises(ValueError):live_review(c,review,p,NOW,feasibility={**f,"cycle_id":"other"})

    def test_native_window_requires_new_review_before_expiry(self):
        from unittest.mock import patch
        from services.fabric.msc_deadline_feasibility import live_review
        from services.fabric.msc_goal_normalization import digest
        g,t,n,r,w=fixture(); t["c"]=NOW+timedelta(seconds=5)
        c={"cycle_id":"c","observations":{},"evidence":{"plan_graph":g}}
        p={"cycle_id":"c","revision_sha256":"r","review_receipt_sha256":"review","execution_allowed":False,"grants_authority":False,**w}
        p["native_parallel_sha256"]=digest(p)
        f={"cycle_id":"c","revision_sha256":"r","review_receipt_sha256":"review","execution_allowed":False,"grants_authority":False,
            "resource_check":{"blockers":[]}}
        f["live_feasibility_sha256"]=digest(f)
        review={"revision_sha256":"r","receipt_sha256":"review","expires_at":(NOW+timedelta(seconds=3)).isoformat()}
        old={"declared":True,"as_of":NOW.isoformat(),"deadline_sha256":"old"}
        with patch("services.fabric.msc_plan_revision.verify_cycle_plan_revision",return_value={"revision_sha256":"r"}),patch("services.fabric.msc_deadline_feasibility.verify_cycle_deadlines",return_value=old),patch("services.fabric.msc_deadline_feasibility.deadlines",return_value=t),patch("services.fabric.msc_deadline_feasibility.resource_contract",return_value=r):
            result=live_review(c,review,p,NOW,feasibility=f)
        self.assertEqual(result["rows"][0]["status"],"current_review_window_insufficient")
        self.assertFalse(result["completion_guaranteed"])
