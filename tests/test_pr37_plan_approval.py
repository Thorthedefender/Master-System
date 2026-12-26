import unittest
import hashlib
import json
import sqlite3
from datetime import datetime,timezone,timedelta
from copy import deepcopy
from services.fabric.msc_plan_approval import ENV,ACTION,DDL,REVOCATIONS_DDL,authorize,review_receipt,store_or_check,revoke
from services.fabric.msc_plan_revision import snapshot

NOW=datetime(2026,1,1,tzinfo=timezone.utc)
TOKEN="synthetic-test-token-"+"x"*32
HEADERS={"Authorization":"Bearer "+TOKEN}

def fixture():
    cycle={"cycle_id":"cycle-a","runtime_context":{"run_id":"run-a","project":"legacy-shared",
        "principal":"unattributed-local","policy_revision":"v1"},"goal":"Assess",
        "observations":{"goal_contract":{"outcome":"Assess"}},"constraints":[],
        "context_manifest":{"scope_admission_checked":True},"candidate_plan":["Review"],
        "evidence":{"plan_graph":{"declared":True,"graph_sha256":"graph-a"},
        "plan_alternatives":{"alternatives":[]},"plan_feasibility":{"review_hold":True},
        "plan_impact":{"review_hold":True,"steps":[]}}}
    revision=snapshot(cycle)
    cycle["evidence"]["plan_revision"]=revision
    body={"cycle_id":"cycle-a","project":"legacy-shared","scope_sha256":revision["scope_sha256"],
        "revision_sha256":revision["revision_sha256"],"action":ACTION}
    grant={**body,"grant_id":"grant-a","reviewer":"operator-a",
        "token_sha256":hashlib.sha256(TOKEN.encode()).hexdigest(),
        "expires_at":(NOW+timedelta(minutes=10)).isoformat()}
    return cycle,body,grant

def env(grant):
    return {ENV:json.dumps([grant])}

def db():
    con=sqlite3.connect(":memory:")
    con.execute(DDL)
    con.execute(REVOCATIONS_DDL)
    con.execute("CREATE TABLE cognitive_plan_supersessions(previous_cycle_id TEXT PRIMARY KEY)")
    return con

class PlanApprovalTests(unittest.TestCase):
    def test_exact_review_never_execution_authority(self):
        c,b,g=fixture()
        r=review_receipt(c,authorize(HEADERS,b,environ=env(g),now=NOW))
        self.assertTrue(r["operator_review_attested"])
        self.assertFalse(r["execution_allowed"])
        self.assertNotIn("token_sha256",r)
    def test_each_scope_binding_mismatch_denied(self):
        _,b,g=fixture()
        for key,value in (("cycle_id","other"),("project","other"),("action","execute"),
                          ("scope_sha256","0"*64),("revision_sha256","0"*64)):
            with self.subTest(key=key),self.assertRaises(PermissionError):
                authorize(HEADERS,{**b,key:value},environ=env(g),now=NOW)
    def test_revoked_expired_invalid_token_and_duplicate_grant(self):
        _,b,g=fixture()
        for headers,policy,when in ((HEADERS,{},NOW),(HEADERS,env(g),NOW+timedelta(minutes=10)),
             ({"Authorization":"Bearer "+"y"*40},env(g),NOW),(HEADERS,{ENV:json.dumps([g,g])},NOW)):
            with self.assertRaises(PermissionError):
                authorize(headers,b,environ=policy,now=when)
    def test_mutated_and_rehashed_plan_cannot_reuse_grant(self):
        c,_,g=fixture()
        c["candidate_plan"].append("Changed")
        with self.assertRaises(ValueError):
            review_receipt(c,g)
        c["evidence"]["plan_revision"]=snapshot(c)
        with self.assertRaises(ValueError):
            review_receipt(c,g)
    def test_preview_mutation_and_legacy_revision_denied(self):
        c,_,g=fixture()
        c["evidence"]["plan_impact"]["steps"].append("changed")
        with self.assertRaises(ValueError):
            review_receipt(c,g)
        del c["evidence"]["plan_impact"]
        c["evidence"]["plan_revision"]=snapshot(c)
        with self.assertRaises(PermissionError):
            review_receipt(c,g)
    def test_receipt_retry_and_missing_receipt(self):
        c,_,g=fixture()
        r=review_receipt(c,g)
        with db() as con:
            with self.assertRaises(PermissionError):
                store_or_check(con,r,record=False,now=NOW)
            self.assertEqual(store_or_check(con,r,record=True,now=NOW),r)
            self.assertEqual(store_or_check(con,r,record=True,now=NOW),r)
            self.assertEqual(store_or_check(con,r,record=False,now=NOW),r)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM cognitive_plan_review_approvals").fetchone()[0],1)
    def test_supersession_expiry_and_grant_rotation_fenced(self):
        c,_,g=fixture()
        r=review_receipt(c,g)
        with db() as con:
            store_or_check(con,r,record=True,now=NOW)
            with self.assertRaises(PermissionError):
                store_or_check(con,r,record=False,now=NOW+timedelta(minutes=10))
            rotated=review_receipt(c,{**g,"token_sha256":"0"*64})
            with self.assertRaises(PermissionError):
                store_or_check(con,rotated,record=True,now=NOW)
            con.execute("INSERT INTO cognitive_plan_supersessions VALUES(?)",(c["cycle_id"],))
            with self.assertRaises(PermissionError):
                store_or_check(con,r,record=False,now=NOW)

    def test_review_revocation_is_durable_and_not_reusable(self):
        c,_,g=fixture()
        receipt=review_receipt(c,g)
        with db() as con:
            store_or_check(con,receipt,record=True,now=NOW)
            stopped=revoke(con,receipt,NOW+timedelta(seconds=1))
            self.assertFalse(stopped["review_grant_active"])
            self.assertEqual(revoke(con,receipt,NOW+timedelta(seconds=2)),stopped)
            with self.assertRaises(PermissionError):
                store_or_check(con,receipt,record=False,now=NOW+timedelta(seconds=3))
    def test_forged_or_unrecorded_revocation_rejected(self):
        c,_,g=fixture()
        receipt=review_receipt(c,g)
        with db() as con:
            with self.assertRaises(PermissionError):
                revoke(con,receipt,NOW)
            store_or_check(con,receipt,record=True,now=NOW)
            modified={**receipt,"reviewer":"intruder"}
            with self.assertRaises(PermissionError):
                revoke(con,modified,NOW)
