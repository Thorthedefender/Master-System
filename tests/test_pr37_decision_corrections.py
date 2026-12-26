import json
import sqlite3
import unittest
from datetime import datetime,timezone
from unittest.mock import patch
from services.fabric.msc_decision_corrections import DDL,record,require_not_corrected,dependent_inventory,chain_root
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_deferred_decisions import SCHEMA as WAKE_SCHEMA

NOW=datetime(2026,1,1,tzinfo=timezone.utc)
def fixture(key,evidence):
    r={"cycle_id":key,"revision_sha256":key,"graph_sha256":"graph","scope_sha256":"scope","objective_sha256":"goal"}
    c={"revision":r,"native":evidence,"outcome":{"outcome":"deferred","receipt_sha256":key+"-outcome"}}
    review={"cycle_id":key,"revision_sha256":key,"operator_review_attested":True,"execution_approval":False,"receipt_sha256":key+"-review"}
    return c,review

def wake(old,new):
    r={"schema":WAKE_SCHEMA,"old_cycle_id":old,"new_cycle_id":new,"status":"review_requested",
       "execution_allowed":False,"grants_authority":False,"automatic_retry_allowed":False,"fresh_review_required":True}
    return json.dumps({**r,"wake_sha256":digest(r)})

class CorrectionsTests(unittest.TestCase):
    def setUp(self):
        self.con=sqlite3.connect(":memory:");self.addCleanup(self.con.close)
        self.con.executescript("""CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY);
            CREATE TABLE cognitive_plan_supersessions(previous_cycle_id TEXT,current_cycle_id TEXT);
            CREATE TABLE cognitive_deferred_decisions(cycle_id TEXT PRIMARY KEY,status TEXT,wake_json TEXT);""")
        self.con.executescript(DDL)
        self.con.executemany("INSERT INTO cognitive_deferred_decisions VALUES(?,?,?)",
            [("a","waiting",None),("parent","review_requested",wake("parent","a")),("other","waiting",None)])
        self.a,_=fixture("a","old");self.b,self.review=fixture("b","new")
        p=patch("services.fabric.msc_decision_corrections.identity",side_effect=lambda c:(c["revision"],"proposal",c["native"]))
        p.start();self.addCleanup(p.stop)
        p=patch("services.fabric.msc_decision_corrections.verify_cycle_outcome",side_effect=lambda c:c["outcome"])
        p.start();self.addCleanup(p.stop)
    def correct(self,a=None,b=None,review=None,seq=(1,2),reason="native_evidence_changed"):
        return record(self.con,a or self.a,b or self.b,review or self.review,reason,previous_sequence=seq[0],new_sequence=seq[1],now=NOW)
    def test_targeted_invalidation_and_immutable_history(self):
        original=dict(self.a["outcome"])
        r=self.correct()
        self.assertEqual(r["invalidated_deferred_cycle_ids"],["a","parent"])
        self.assertEqual(dict(self.con.execute("SELECT cycle_id,status FROM cognitive_deferred_decisions")),{"a":"superseded","parent":"superseded","other":"waiting"})
        self.assertEqual(self.a["outcome"],original)
        self.assertFalse(r["execution_allowed"])
    def test_idempotence(self):
        self.assertEqual(self.correct(),self.correct())
    def test_old_revision_denied(self):
        self.correct()
        with self.assertRaises(PermissionError):require_not_corrected(self.con,"a")
        require_not_corrected(self.con,"b")
    def test_no_change_rejected(self):
        self.b["native"]="old"
        with self.assertRaises(ValueError):self.correct()
    def test_backward_sequence_denied(self):
        with self.assertRaises(PermissionError):self.correct(seq=(2,1))
    def test_scope_mismatch_denied(self):
        self.b["revision"]["scope_sha256"]="other"
        with self.assertRaises(PermissionError):self.correct()
    def test_fork_denied_chain_allowed(self):
        self.correct();c,review=fixture("c","newer")
        with self.assertRaises(PermissionError):self.correct(b=c,review=review,seq=(1,3))
        self.assertEqual(self.correct(a=self.b,b=c,review=review,seq=(2,3))["previous_cycle_id"],"b")
    def test_chain_predecessor_sequence_and_evidence_pinned(self):
        self.correct();c,review=fixture('c','newer')
        with self.assertRaises(ValueError):self.correct(a=self.b,b=c,review=review,seq=(3,4))
        self.b['native']='mutated'
        with self.assertRaises(ValueError):self.correct(a=self.b,b=c,review=review,seq=(2,3))
    def test_nonpositive_sequence_denied(self):
        with self.assertRaises(PermissionError):self.correct(seq=(0,1))
    def test_conflicting_supersession_denied(self):
        self.con.execute("INSERT INTO cognitive_plan_supersessions VALUES('a','other')")
        with self.assertRaises(PermissionError):self.correct()

    def test_failed_invalidation_rolls_back_correction(self):
        self.con.execute("CREATE TRIGGER fail_correction BEFORE UPDATE ON cognitive_deferred_decisions WHEN OLD.cycle_id='parent' BEGIN SELECT RAISE(ABORT,'failed'); END")
        with self.assertRaises(sqlite3.IntegrityError):self.correct()
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_decision_corrections").fetchone()[0],0)
        self.assertEqual(self.con.execute("SELECT status FROM cognitive_deferred_decisions WHERE cycle_id='a'").fetchone()[0],"waiting")

    def test_replay_detects_restored_stale_dependent(self):
        self.correct()
        self.con.execute("UPDATE cognitive_deferred_decisions SET status='waiting' WHERE cycle_id='a'")
        with self.assertRaises(ValueError):self.correct()

    def test_transitive_invalidation_crosses_superseded_bridge(self):
        self.con.execute("UPDATE cognitive_deferred_decisions SET status='superseded' WHERE cycle_id='parent'")
        self.con.execute("INSERT INTO cognitive_deferred_decisions VALUES(?,?,?)",("grandparent","review_requested",wake("grandparent","parent")))
        self.con.execute("INSERT INTO cognitive_deferred_decisions VALUES(?,?,?)",("great","review_requested",wake("great","grandparent")))
        r=self.correct()
        self.assertEqual(r["invalidated_deferred_cycle_ids"],["a","grandparent","great"])
        self.assertEqual(r["invalidation_scope"],"transitive_wake_v2")
        self.assertEqual(dependent_inventory(self.con,"a"),[])
        self.assertEqual(self.con.execute("SELECT wake_json FROM cognitive_deferred_decisions WHERE cycle_id='grandparent'").fetchone()[0],wake("grandparent","parent"))
        self.assertEqual(self.con.execute("SELECT status FROM cognitive_deferred_decisions WHERE cycle_id='other'").fetchone()[0],"waiting")

    def test_transitive_cycle_rejected_without_mutation(self):
        self.con.execute("UPDATE cognitive_deferred_decisions SET status='review_requested',wake_json=? WHERE cycle_id='a'",(wake("a","parent"),))
        with self.assertRaisesRegex(ValueError,"wake_cycle"):self.correct()
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_decision_corrections").fetchone()[0],0)

    def test_invalid_wake_receipt_denies_correction(self):
        self.con.execute("UPDATE cognitive_deferred_decisions SET wake_json=? WHERE cycle_id='parent'",(json.dumps({"new_cycle_id":"a"}),))
        with self.assertRaisesRegex(ValueError,"wake_binding_invalid"):self.correct()

    def test_transitive_budget_is_shared_across_branches(self):
        for i in range(128):
            cid="p"+str(i)
            self.con.execute("INSERT INTO cognitive_deferred_decisions VALUES(?,?,?)",(cid,"review_requested",wake(cid,"parent")))
        with self.assertRaisesRegex(ValueError,"dependency_budget"):self.correct()
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_decision_corrections").fetchone()[0],0)

    def test_ancestry_root_and_chain_budget(self):
        self.correct();c,review=fixture("c","newer")
        self.correct(a=self.b,b=c,review=review,seq=(2,3))
        self.assertEqual(chain_root(self.con,"c"),"a")
        with patch("services.fabric.msc_decision_corrections.MAX_CHAIN",1):
            with self.assertRaisesRegex(ValueError,"chain_budget"):chain_root(self.con,"c")

    def test_new_transitive_stale_dependency_detected_on_replay(self):
        self.correct()
        self.con.execute("INSERT INTO cognitive_deferred_decisions VALUES(?,?,?)",("grandparent","review_requested",wake("grandparent","parent")))
        with self.assertRaisesRegex(ValueError,"new_stale_dependency"):self.correct()

    def test_legacy_direct_receipt_with_transitive_stale_dependency_holds(self):
        from services.fabric.msc_decision_corrections import verify_invalidations
        r=self.correct()
        r.pop("invalidation_scope")
        self.con.execute("INSERT INTO cognitive_deferred_decisions VALUES(?,?,?)",("grandparent","review_requested",wake("grandparent","parent")))
        with self.assertRaisesRegex(ValueError,"new_stale_dependency"):
            verify_invalidations(self.con,r)

    def test_verified_chain_checks_native_and_review_bindings_for_terminal(self):
        from services.fabric.msc_decision_corrections import current_chain_status,require_current_chain
        from services.fabric.msc_plan_approval import SCHEMA
        self.con.execute("ALTER TABLE cognitive_cycles ADD COLUMN result_json TEXT")
        self.con.execute("CREATE TABLE cognitive_causal_sequence(sequence INTEGER,operation_id TEXT,operation TEXT)")
        self.con.execute("CREATE TABLE cognitive_plan_review_approvals(cycle_id TEXT,revision_sha256 TEXT,receipt_json TEXT)")
        for i,c in enumerate((self.a,self.b),1):
            cid=c["revision"]["cycle_id"];c["cycle_id"]=cid
            self.con.execute("INSERT INTO cognitive_cycles VALUES(?,?)",(cid,json.dumps(c)))
            self.con.execute("INSERT INTO cognitive_causal_sequence VALUES(?,?,'cycle')",(i,cid))
        self.review.update(schema=SCHEMA,scope_sha256="scope",execution_allowed=False,grants_authority=False)
        self.review["receipt_sha256"]=digest({k:v for k,v in self.review.items() if k!="receipt_sha256"})
        self.con.execute("INSERT INTO cognitive_plan_review_approvals VALUES('b','b',?)",(json.dumps(self.review),))
        self.correct()
        with patch("services.fabric.msc_plan_revision.verify_registered",side_effect=lambda con,c:c["revision"]),patch("services.fabric.msc_decision_outcome_journal.read",return_value={"events":[{}]}):
            self.assertEqual(current_chain_status(self.con,"a"),"corrected")
            self.assertEqual(current_chain_status(self.con,"b"),"not_corrected")
            require_current_chain(self.con,"b")
            self.con.execute("DELETE FROM cognitive_plan_review_approvals")
            with self.assertRaisesRegex(ValueError,"review_missing"):
                require_current_chain(self.con,"b")
