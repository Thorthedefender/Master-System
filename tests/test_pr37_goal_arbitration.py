import unittest
from services.fabric.msc_goal_arbitration import assess,propose,SCHEMA
from services.fabric.msc_multi_goal_context import SCHEMA as GOALS

def fixture():
    return {"goal_requests":{"schema":GOALS,"goals":[
        {"id":"a","objective":"Review A","observation_refs":[],"targets":{"setting":1}},
        {"id":"b","objective":"Review B","observation_refs":[],"targets":{"setting":2}}]},
        "goal_resource_claims":{"schema":SCHEMA,"resources":[
        {"resource_id":"storage","capacity":10,"claims":[{"goal_id":"a","mode":"exclusive","units":6},
        {"goal_id":"b","mode":"shared","units":6}]}]}}
def run(o,scoped=True):return assess("Review",o,[],scoped)
class GoalArbitrationTests(unittest.TestCase):
    def test_target_capacity_and_exclusive_conflicts(self):
        r=run(fixture())
        self.assertEqual({x["kind"] for x in r["conflicts"]},{"incompatible_target","reported_capacity_exceeded","exclusive_resource_contention"})
        self.assertTrue(r["review_hold"])
        self.assertTrue(all(x["winner"] is None for x in r["conflicts"]))
    def test_identical_target_still_requires_review(self):
        o=fixture();o["goal_requests"]["goals"][1]["targets"]["setting"]=1
        self.assertIn("shared_target_requires_review",{r["kind"] for r in run(o)["conflicts"]})
    def test_shared_capacity_fit_not_native_lock(self):
        o=fixture();r=o["goal_resource_claims"]["resources"][0];r["capacity"]=12;r["claims"][0]["mode"]="shared"
        result=run(o)
        self.assertEqual({x["kind"] for x in result["conflicts"]},{"incompatible_target"})
        self.assertFalse(result["resource_lock_acquired"])
    def test_no_claims_unknown_not_zero(self):
        o=fixture();del o["goal_resource_claims"]
        self.assertEqual(run(o)["goals_without_resource_claims"],["a","b"])
    def test_bad_claims_rejected(self):
        for n in (True,0,-1,1.2):
            o=fixture();o["goal_resource_claims"]["resources"][0]["claims"][0]["units"]=n
            with self.assertRaises(ValueError):run(o)
    def test_duplicate_goal_claim_rejected(self):
        o=fixture();r=o["goal_resource_claims"]["resources"][0];r["claims"].append(dict(r["claims"][0]))
        with self.assertRaises(ValueError):run(o)
    def test_pinned_proposal_does_not_resolve(self):
        r=run(fixture());request={"arbitration_sha256":r["arbitration_sha256"],"conflict_id":r["conflicts"][0]["conflict_id"],"preferred_goal_id":"a"}
        p=propose(r,request)
        self.assertFalse(p["conflict_resolved"]);self.assertFalse(p["execution_allowed"])
        with self.assertRaises(ValueError):propose(r,{**request,"preferred_goal_id":"c"})
        with self.assertRaises(ValueError):propose(r,{**request,"arbitration_sha256":"0"*64})
    def test_no_multi_goal_no_hold(self):
        self.assertFalse(run({})["review_hold"])

    def test_authenticated_owner_choice_and_local_conflict_lock(self):
        import sqlite3,hashlib,json
        from datetime import datetime,timezone,timedelta
        from services.fabric.msc_goal_arbitration import DDL,OWNER_ENV,owner_authorize,record_owner_choice
        now=datetime(2026,1,1,tzinfo=timezone.utc)
        token="owner-arbitration-"+("x"*32)
        a=run(fixture())
        key=next(x["conflict_id"] for x in a["conflicts"] if x["kind"]=="exclusive_resource_contention")
        req={"cycle_id":"cycle-a","arbitration_sha256":a["arbitration_sha256"],"conflict_id":key,"preferred_goal_id":"a"}
        grant={**req,"grant_id":"g1","operator":"owner","token_sha256":hashlib.sha256(token.encode()).hexdigest(),
            "expires_at":(now+timedelta(hours=1)).isoformat()}
        auth=owner_authorize({"Authorization":"Bearer "+token},req,environ={OWNER_ENV:json.dumps([grant])},now=now)
        with sqlite3.connect(":memory:") as con:
            con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
            con.executescript(DDL)
            con.execute("INSERT INTO cognitive_cycles VALUES('cycle-a')")
            con.execute("INSERT INTO cognitive_cycles VALUES('cycle-b')")
            receipt=record_owner_choice(con,"cycle-a",a,req,auth,now)
            self.assertTrue(receipt["owner_grant_authenticated"])
            self.assertFalse(receipt["distributed_lock_acquired"])
            self.assertEqual(record_owner_choice(con,"cycle-a",a,req,auth,now),receipt)
            with self.assertRaises(PermissionError):
                record_owner_choice(con,"cycle-b",a,{**req,"cycle_id":"cycle-b"},auth,now)
    def test_owner_grant_denials_and_no_dispatch(self):
        import hashlib,json
        from datetime import datetime,timezone,timedelta
        from services.fabric.msc_goal_arbitration import OWNER_ENV,owner_authorize
        now=datetime(2026,1,1,tzinfo=timezone.utc);token="owner-fixture-"+("x"*32)
        a=run(fixture());conflict=a["conflicts"][0]
        body={"cycle_id":"cycle-a","arbitration_sha256":a["arbitration_sha256"],
            "conflict_id":conflict["conflict_id"],"preferred_goal_id":conflict["participants"][0]}
        grant={**body,"grant_id":"g1","operator":"owner",
            "token_sha256":hashlib.sha256(token.encode()).hexdigest(),
            "expires_at":(now+timedelta(minutes=2)).isoformat()}
        for headers,config,stamp in (({}, {OWNER_ENV:json.dumps([grant])},now),
            ({"Authorization":"Bearer "+token},{},now),
            ({"Authorization":"Bearer "+token},{OWNER_ENV:json.dumps([grant])},now+timedelta(minutes=3))):
            with self.assertRaises(PermissionError):
                owner_authorize(headers,body,environ=config,now=stamp)

    def test_active_cross_cycle_lock_then_audited_expiry(self):
        import sqlite3
        from datetime import datetime,timezone,timedelta
        from services.fabric.msc_goal_arbitration import DDL,record_owner_choice
        now=datetime(2026,1,1,tzinfo=timezone.utc)
        a=run(fixture())
        conflict=next(v for v in a["conflicts"] if v["kind"]=="exclusive_resource_contention")
        def args(cid,exp):
            body={"cycle_id":cid,"arbitration_sha256":a["arbitration_sha256"],
                "conflict_id":conflict["conflict_id"],"preferred_goal_id":"a"}
            grant={**body,"grant_id":"grant-"+cid,"operator":"operator",
                "expires_at":exp.isoformat()}
            return body,grant
        body_a,grant_a=args("cycle-a",now+timedelta(minutes=2))
        body_b,grant_b=args("cycle-b",now+timedelta(minutes=10))
        with sqlite3.connect(":memory:") as con:
            con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
            con.executescript(DDL)
            con.executemany("INSERT INTO cognitive_cycles VALUES(?)",[("cycle-a",),("cycle-b",)])
            a_receipt=record_owner_choice(con,"cycle-a",a,body_a,grant_a,now)
            with self.assertRaises(PermissionError):
                record_owner_choice(con,"cycle-b",a,body_b,grant_b,now)
            b_receipt=record_owner_choice(con,"cycle-b",a,body_b,grant_b,now+timedelta(minutes=3))
            self.assertEqual(b_receipt["cycle_id"],"cycle-b")
            old=con.execute("SELECT previous_choice_sha256 FROM cognitive_goal_resource_lock_expirations").fetchone()
            self.assertEqual(old[0],a_receipt["choice_sha256"])
            current=con.execute("SELECT cycle_id FROM cognitive_goal_resource_locks").fetchone()
            self.assertEqual(current[0],"cycle-b")

    def test_replay_without_retained_resource_lock_denied(self):
        import sqlite3
        from datetime import datetime,timezone,timedelta
        from services.fabric.msc_goal_arbitration import DDL,record_owner_choice
        now=datetime(2026,1,1,tzinfo=timezone.utc)
        a=run(fixture())
        conflict=next(v for v in a["conflicts"] if v["kind"]=="exclusive_resource_contention")
        body={"cycle_id":"cycle-a","arbitration_sha256":a["arbitration_sha256"],
            "conflict_id":conflict["conflict_id"],"preferred_goal_id":"a"}
        grant={**body,"grant_id":"g","operator":"owner","expires_at":(now+timedelta(minutes=5)).isoformat()}
        with sqlite3.connect(":memory:") as con:
            con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
            con.executescript(DDL)
            con.execute("INSERT INTO cognitive_cycles VALUES('cycle-a')")
            record_owner_choice(con,"cycle-a",a,body,grant,now)
            con.execute("DELETE FROM cognitive_goal_resource_locks")
            with self.assertRaises(PermissionError):
                record_owner_choice(con,"cycle-a",a,body,grant,now)

    def test_missing_unexpired_lock_does_not_open_resource_to_other_cycle(self):
        import sqlite3
        from datetime import datetime,timezone,timedelta
        from services.fabric.msc_goal_arbitration import DDL,record_owner_choice
        now=datetime(2026,1,1,tzinfo=timezone.utc)
        a=run(fixture())
        conflict=next(v for v in a["conflicts"] if v["kind"]=="exclusive_resource_contention")
        def args(cid):
            body={"cycle_id":cid,"arbitration_sha256":a["arbitration_sha256"],
                  "conflict_id":conflict["conflict_id"],"preferred_goal_id":"a"}
            return body,{**body,"grant_id":"grant-"+cid,"operator":"owner",
                         "expires_at":(now+timedelta(minutes=5)).isoformat()}
        with sqlite3.connect(":memory:") as con:
            con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
            con.executescript(DDL)
            con.executemany("INSERT INTO cognitive_cycles VALUES(?)",[("a",),("b",)])
            body,grant=args("a")
            record_owner_choice(con,"a",a,body,grant,now)
            con.execute("DELETE FROM cognitive_goal_resource_locks")
            body,grant=args("b")
            with self.assertRaisesRegex(PermissionError,"goal_arbitration_unexpired_lock_missing"):
                record_owner_choice(con,"b",a,body,grant,now)
