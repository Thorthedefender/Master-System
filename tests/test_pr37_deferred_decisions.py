import unittest
import sqlite3
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
from services.fabric.msc_deferred_decisions import DDL,enqueue,wake,expire,affected_by_new_cycle,native_wake_batch
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_decision_validity import SCHEMA

NOW=datetime(2026,1,1,12,tzinfo=timezone.utc)
def fixture(key,projection="a"):
    v={"schema":SCHEMA,"declared":True,"observed_at":NOW.isoformat(),"expires_at":(NOW+timedelta(seconds=60)).isoformat()}
    v["validity_sha256"]=digest(v)
    r={"cycle_id":key,"revision_sha256":digest(key),"scope_sha256":"scope","objective_sha256":"goal"}
    c={"cycle_id":key,"evidence":{"plan_revision":r,"decision_validity":v,"decision_outcome":{"outcome":"deferred"},
        "source_dependencies":{"dependencies":[{"lane":"world","reference":"id","projection_sha256":projection}]}}}
    review={"cycle_id":key,"revision_sha256":r["revision_sha256"],"operator_review_attested":True,"execution_approval":False,"receipt_sha256":digest([key,"review"])}
    return c,review
class QueueTests(unittest.TestCase):
    def setUp(self):
        self.con=sqlite3.connect(":memory:")
        self.con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
        self.con.execute("CREATE TABLE cognitive_plan_supersessions(previous_cycle_id TEXT PRIMARY KEY)")
        self.con.executescript(DDL)
        from services.fabric import msc_plan_cancellation as cancellations
        from services.fabric import msc_plan_pause as pauses
        from services.fabric import msc_decision_corrections as corrections
        self.con.execute(cancellations.DDL)
        self.con.execute(pauses.DDL)
        self.con.executescript(corrections.DDL)
        self.addCleanup(self.con.close)
        for name,field in (("verify_cycle_plan_revision","plan_revision"),("verify_cycle_validity","decision_validity")):
            p=patch("services.fabric.msc_deferred_decisions."+name,side_effect=lambda c,f=field:c["evidence"][f])
            p.start();self.addCleanup(p.stop)
        self.old,self.review=fixture("old")
        self.new,self.new_review=fixture("new","b")
        self.con.executemany("INSERT INTO cognitive_cycles VALUES(?)",[("old",),("new",)])
    def test_enqueue_idempotent(self):
        self.assertTrue(enqueue(self.con,self.old,self.review,NOW)["created"])
        self.assertFalse(enqueue(self.con,self.old,self.review,NOW)["created"])
    def test_changed_dependency_one_wake_only(self):
        enqueue(self.con,self.old,self.review,NOW)
        r=wake(self.con,"old",self.new,self.new_review,NOW)
        self.assertEqual(r["status"],"review_requested")
        self.assertFalse(r["execution_allowed"])
        self.assertTrue(wake(self.con,"old",self.new,self.new_review,NOW)["duplicate"])
    def test_same_dependency_stays_waiting(self):
        enqueue(self.con,self.old,self.review,NOW)
        c,r=fixture("new")
        self.assertEqual(wake(self.con,"old",c,r,NOW)["status"],"waiting")
    def test_expiry_sweep(self):
        enqueue(self.con,self.old,self.review,NOW)
        self.assertEqual(expire(self.con,NOW+timedelta(seconds=60)),1)
        self.assertEqual(self.con.execute("SELECT status FROM cognitive_deferred_decisions").fetchone()[0],"expired")
    def test_wrong_scope_denied(self):
        enqueue(self.con,self.old,self.review,NOW)
        self.new["evidence"]["plan_revision"]["scope_sha256"]="other"
        with self.assertRaises(PermissionError):wake(self.con,"old",self.new,self.new_review,NOW)
    def test_superseded_old_never_wakes(self):
        enqueue(self.con,self.old,self.review,NOW)
        self.con.execute("INSERT INTO cognitive_plan_supersessions VALUES('old')")
        self.assertEqual(wake(self.con,"old",self.new,self.new_review,NOW)["status"],"superseded")
    def test_index_tampering_rejected(self):
        enqueue(self.con,self.old,self.review,NOW)
        self.con.execute("UPDATE cognitive_deferred_dependencies SET projection_sha256='bad'")
        with self.assertRaises(ValueError):wake(self.con,"old",self.new,self.new_review,NOW)

    def test_native_event_discovers_changed_queue_dependencies(self):
        enqueue(self.con,self.old,self.review,NOW)
        found=affected_by_new_cycle(self.con,self.new,now=NOW)
        self.assertEqual(found["cycle_ids"],["old"])
        self.assertFalse(found["execution_allowed"])
        self.assertTrue(found["historical_queue_revalidated"])
    def test_native_event_idempotently_requests_one_review(self):
        enqueue(self.con,self.old,self.review,NOW)
        first=native_wake_batch(self.con,self.new,self.new_review,NOW)
        self.assertEqual(first["candidate_count"],1)
        self.assertEqual(first["results"][0]["status"],"review_requested")
        self.assertFalse(first["automatic_retry_allowed"])
        self.assertTrue(native_wake_batch(self.con,self.new,self.new_review,NOW)["duplicate"])
        self.assertEqual(self.con.execute("SELECT count(*) FROM cognitive_deferred_native_wake_events").fetchone()[0],1)
    def test_native_event_without_dependency_delta_is_empty(self):
        enqueue(self.con,self.old,self.review,NOW)
        equal,_=fixture("new")
        self.assertEqual(affected_by_new_cycle(self.con,equal,now=NOW)["cycle_ids"],[])
    def test_native_event_fails_on_wrong_grant_or_tampered_index(self):
        enqueue(self.con,self.old,self.review,NOW)
        with self.assertRaises(PermissionError):
            native_wake_batch(self.con,self.new,{**self.new_review,"revision_sha256":"wrong"},NOW)
        self.con.execute("DELETE FROM cognitive_deferred_dependencies")
        with self.assertRaises(ValueError):
            native_wake_batch(self.con,self.new,self.new_review,NOW)

    def test_missing_index_cannot_silently_hide_waiter(self):
        enqueue(self.con,self.old,self.review,NOW)
        self.con.execute("DELETE FROM cognitive_deferred_dependencies")
        with self.assertRaises(ValueError):
            affected_by_new_cycle(self.con,self.new,now=NOW)
    def test_invalid_native_event_window_is_denied(self):
        enqueue(self.con,self.old,self.review,NOW)
        with self.assertRaises(ValueError):
            native_wake_batch(self.con,self.new,self.new_review,NOW,limit=10000)

    def test_cancelled_deferred_old_cannot_be_woken_by_native_event(self):
        import json
        from services.fabric.msc_plan_cancellation import SCHEMA as CANCELLATION
        enqueue(self.con,self.old,self.review,NOW)
        material={"schema":CANCELLATION,"cycle_id":"old","revision_sha256":"cancel-pin",
            "execution_allowed":False,"external_effects_reversed":False,
            "future_candidate_work_blocked":True,"reason":"operator_cancelled","grants_authority":False,
            "external_worker_stopped_verified":False,"external_effect_inventory_complete":False,
            "automatic_retry_allowed":False,"native_reconciliation_required":True,"reported_uncertain_steps":[],
            "invalidated_deferred_cycle_ids":[]}
        material["cancellation_sha256"]=digest(material)
        self.con.execute("INSERT INTO cognitive_plan_cancellations VALUES(?,?,?,?)",
            ("old","cancel-pin",json.dumps(material),NOW.isoformat()))
        with self.assertRaises(PermissionError):
            native_wake_batch(self.con,self.new,self.new_review,NOW)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_deferred_native_wake_events").fetchone()[0],0)

    def test_resealed_wake_with_false_dependency_delta_denied(self):
        import json
        enqueue(self.con,self.old,self.review,NOW)
        result=wake(self.con,"old",self.new,self.new_review,NOW)
        r={k:v for k,v in result.items() if k not in ("duplicate","wake_sha256")}
        r["changed_dependency_digests"]=["forged"]
        r["wake_sha256"]=digest(r)
        self.con.execute("UPDATE cognitive_deferred_decisions SET wake_json=? WHERE cycle_id='old'",(json.dumps(r),))
        with self.assertRaises(ValueError):
            wake(self.con,"old",self.new,self.new_review,NOW)

    def test_native_event_replay_does_not_reactivate_superseded_wake(self):
        enqueue(self.con,self.old,self.review,NOW)
        native_wake_batch(self.con,self.new,self.new_review,NOW)
        self.con.execute("UPDATE cognitive_deferred_decisions SET status='superseded' WHERE cycle_id='old'")
        with self.assertRaises(PermissionError):
            native_wake_batch(self.con,self.new,self.new_review,NOW)

    def test_failed_enqueue_rolls_back_partial_dependency_inventory(self):
        self.con.execute("CREATE TRIGGER fail_index BEFORE INSERT ON cognitive_deferred_dependencies BEGIN SELECT RAISE(ABORT,'failed'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            enqueue(self.con,self.old,self.review,NOW)
        self.assertEqual(self.con.execute("SELECT count(*) FROM cognitive_deferred_decisions").fetchone()[0],0)
        self.assertEqual(self.con.execute("SELECT count(*) FROM cognitive_deferred_dependencies").fetchone()[0],0)
    def test_page_limit_pin_and_failed_event_readback(self):
        enqueue(self.con,self.old,self.review,NOW)
        self.con.execute("CREATE TRIGGER corrupt_event AFTER INSERT ON cognitive_deferred_native_wake_events BEGIN UPDATE cognitive_deferred_native_wake_events SET event_json='{}'; END")
        with self.assertRaisesRegex(ValueError,"event_postcondition"):
            native_wake_batch(self.con,self.new,self.new_review,NOW,limit=1)
        self.assertEqual(self.con.execute("SELECT status FROM cognitive_deferred_decisions").fetchone()[0],"waiting")
        self.con.execute("DROP TRIGGER corrupt_event")
        native_wake_batch(self.con,self.new,self.new_review,NOW,limit=1)
        with self.assertRaisesRegex(PermissionError,"page_limit_changed"):
            native_wake_batch(self.con,self.new,self.new_review,NOW,limit=2)
