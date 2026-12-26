import unittest
from copy import deepcopy
from services.fabric.msc_plan_revision import snapshot, supersede, require_pinned_revision

def fixture(key="a"):
    c = {"cycle_id":key, "runtime_context":{"run_id":key,"project":"legacy-shared",
         "principal":"unattributed-local","policy_revision":"v1"}, "goal":"Assess",
         "observations":{"goal_contract":{"outcome":"Assess"}}, "constraints":[],
         "context_manifest":{"scope_admission_checked":True},"candidate_plan":["Review"],
         "evidence":{"plan_graph":{"declared":True,"graph_sha256":"graph-a"},
         "plan_alternatives":{"alternatives":[]},"plan_feasibility":{"review_hold":True}}}
    c["evidence"]["plan_revision"] = snapshot(c)
    return c

def revised(c):
    c["evidence"]["plan_revision"] = snapshot(c)
    return c

class PlanRevisionTests(unittest.TestCase):
    def test_exact_pin_never_authorizes(self):
        c=fixture()
        self.assertFalse(require_pinned_revision(c,snapshot(c)["revision_sha256"])["execution_allowed"])
    def test_mutated_candidate_detected(self):
        c=fixture()
        pin=snapshot(c)["revision_sha256"]
        c["candidate_plan"].append("Execute")
        with self.assertRaisesRegex(ValueError,"receipt_mismatch"):
            require_pinned_revision(c,pin)
        with self.assertRaisesRegex(ValueError,"pin_mismatch"):
            require_pinned_revision(revised(c),pin)
    def test_explicit_constraint_supersession(self):
        a,b=fixture(),fixture("b")
        b["constraints"]=["new requirement"]
        r=supersede(a,revised(b),"constraint_changed")
        self.assertFalse(r["previous_approval_reusable"])
        self.assertTrue(r["fresh_approval_required"])
        self.assertEqual(r["changed_fields"],["constraints_sha256"])
    def test_false_reason_and_unchanged_revision_denied(self):
        a,b=fixture(),fixture("b")
        for reason in ("constraint_changed","invented"):
            with self.assertRaises(ValueError):
                supersede(a,b,reason)
    def test_scope_and_objective_replacement_denied(self):
        for key,value in (("project","other"),("principal","other")):
            a,b=fixture(),fixture("b")
            b["runtime_context"][key]=value
            b["constraints"]=["changed"]
            with self.assertRaisesRegex(ValueError,"incompatible"):
                supersede(a,revised(b),"constraint_changed")
    def test_unadmitted_or_undeclared_rejected(self):
        a,b=fixture(),fixture("b")
        b["context_manifest"]["scope_admission_checked"]=False
        b["constraints"]=["changed"]
        with self.assertRaisesRegex(ValueError,"incompatible"):
            supersede(a,revised(b),"constraint_changed")
    def test_revision_is_detached(self):
        c=fixture()
        before=deepcopy(snapshot(c))
        c["candidate_plan"].append("Changed")
        self.assertNotEqual(before,snapshot(c))
        self.assertEqual(before,c["evidence"]["plan_revision"])

    def test_revision_pin_covers_unrelated_input_change(self):
        c=fixture()
        pin=c["evidence"]["plan_revision"]["revision_sha256"]
        c["observations"]["extra"]="changed"
        with self.assertRaises(ValueError):
            require_pinned_revision(c,pin)
    def test_durable_original_ledger_detects_mutation_or_loss(self):
        import sqlite3
        from services.fabric.msc_plan_revision import DDL,register,verify_registered
        c=fixture()
        with sqlite3.connect(":memory:") as con:
            con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
            con.execute(DDL)
            con.execute("INSERT INTO cognitive_cycles VALUES(?)",(c["cycle_id"],))
            register(con,c)
            self.assertEqual(verify_registered(con,c)["revision_sha256"],snapshot(c)["revision_sha256"])
            changed=deepcopy(c)
            changed["candidate_plan"].append("Changed")
            with self.assertRaises(ValueError):verify_registered(con,changed)
            con.execute("DELETE FROM cognitive_plan_revision_ledger")
            with self.assertRaises(ValueError):verify_registered(con,c)
