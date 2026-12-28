import sqlite3
import tempfile
import unittest
from pathlib import Path
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
from services.fabric.msc_resource_reservations import DDL,ENV,reserve,release,sweep,policy
from services.fabric.msc_plan_resources import DIMENSIONS
from services.fabric.msc_goal_normalization import digest
import json

NOW=datetime(2026,1,1,tzinfo=timezone.utc)
def vec(n):return {k:n for k in DIMENSIONS}
def fixture(cid):
    v={"schema":"MSC-DECISION-VALIDITY-1.0","declared":True,"observed_at":NOW.isoformat(),"expires_at":(NOW+timedelta(seconds=60)).isoformat()}
    v["validity_sha256"]=digest(v)
    r={"declared":True,"scope_admitted":True,"revision_sha256":cid,"scope_sha256":"scope"}
    resources={"declared":True,"resource_sha256":"resources","variants":[{"kind":"all_declared_steps","review_hold":False,"total_reported_demand":vec(6)}]}
    c={"cycle_id":cid,"evidence":{"plan_revision":r,"decision_validity":v,"plan_resources":resources}}
    review={"cycle_id":cid,"revision_sha256":cid,"operator_review_attested":True,"execution_approval":False,
        "receipt_sha256":"review-"+cid,"expires_at":(NOW+timedelta(seconds=30)).isoformat()}
    return c,review
class ReservationTests(unittest.TestCase):
    def setUp(self):
        self.con=sqlite3.connect(":memory:");self.addCleanup(self.con.close)
        self.con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
        self.con.executescript(DDL)
        for name,key in (("verify_cycle_plan_revision","plan_revision"),("verify_cycle_validity","decision_validity"),("verify_cycle_resources","plan_resources")):
            p=patch("services.fabric.msc_resource_reservations."+name,side_effect=lambda c,k=key:c["evidence"][k]);p.start();self.addCleanup(p.stop)
        self.env={ENV:json.dumps(vec(10))}
        self.con.execute("BEGIN IMMEDIATE")
    def reserve(self,cid):
        c,r=fixture(cid);return reserve(self.con,c,r,NOW,environ=self.env)
    def test_capacity_across_cycles(self):
        self.reserve("a")
        with self.assertRaises(PermissionError):self.reserve("b")
        release(self.con,"a","cancelled",NOW)
        self.assertTrue(self.reserve("b")["created"])
    def test_idempotent_and_no_double_release(self):
        self.assertTrue(self.reserve("a")["created"])
        self.assertFalse(self.reserve("a")["created"])
        self.assertFalse(release(self.con,"a","cancelled",NOW)["duplicate"])
        self.assertTrue(release(self.con,"a","cancelled",NOW)["duplicate"])
        self.assertEqual(self.reserve("a")["status"],"released")
    def test_grant_expiry_caps_reservation(self):
        self.reserve("a")
        self.assertEqual(sweep(self.con,NOW+timedelta(seconds=29)),0)
        self.assertEqual(sweep(self.con,NOW+timedelta(seconds=30)),1)
        self.assertEqual(sweep(self.con,NOW+timedelta(seconds=30)),0)
    def test_unconfigured_invalid_policy_denied(self):
        for e in ({},{ENV:"{}"},{ENV:json.dumps(vec(True))}):
            with self.assertRaises(PermissionError):policy(e)
    def test_policy_change_with_active_reservation_denied(self):
        self.reserve("a");self.env={ENV:json.dumps(vec(20))}
        with self.assertRaises(PermissionError):self.reserve("b")
    def test_corrupt_reservation_holds_capacity(self):
        self.reserve("a");self.con.execute("UPDATE cognitive_resource_reservations SET receipt_json='{}'")
        with self.assertRaises(ValueError):self.reserve("b")
    def test_resealed_authority_flag_rejected(self):
        self.reserve('a');r=json.loads(self.con.execute('SELECT receipt_json FROM cognitive_resource_reservations').fetchone()[0]);r['grants_authority']=True
        r['reservation_sha256']=digest({k:v for k,v in r.items() if k!='reservation_sha256'})
        self.con.execute('UPDATE cognitive_resource_reservations SET receipt_json=?',(json.dumps(r),))
        with self.assertRaises(ValueError):self.reserve('b')
    def test_clock_regression_does_not_release_capacity(self):
        self.reserve('a')
        with self.assertRaises(ValueError):release(self.con,'a','cancelled',NOW-timedelta(seconds=1))
        self.assertEqual(self.con.execute('SELECT status FROM cognitive_resource_reservations').fetchone()[0],'active')
        c,r=fixture('a')
        with self.assertRaises(PermissionError):reserve(self.con,c,r,NOW-timedelta(seconds=1),environ=self.env)
    def test_resealed_early_expiry_rejected(self):
        self.reserve('a');release(self.con,'a','cancelled',NOW)
        r=json.loads(self.con.execute('SELECT release_json FROM cognitive_resource_reservations').fetchone()[0]);r['reason']='expired'
        r['release_sha256']=digest({k:v for k,v in r.items() if k!='release_sha256'})
        self.con.execute('UPDATE cognitive_resource_reservations SET release_json=?',(json.dumps(r),))
        with self.assertRaises(ValueError):release(self.con,'a','cancelled',NOW)
    def test_expiry_cannot_be_forced_early(self):
        self.reserve("a")
        with self.assertRaises(ValueError):release(self.con,"a","expired",NOW)
    def test_persisted_reservation_after_connection_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"test.sqlite"
            a=sqlite3.connect(path)
            try:
                a.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)");a.executescript(DDL)
                c,r=fixture("a");a.execute("BEGIN IMMEDIATE");reserve(a,c,r,NOW,environ=self.env);a.commit()
            finally:a.close()
            b=sqlite3.connect(path)
            try:
                b.execute("BEGIN IMMEDIATE")
                self.assertEqual(sweep(b,NOW+timedelta(seconds=30)),1);b.commit()
                b.execute("BEGIN IMMEDIATE")
                self.assertTrue(release(b,"a","cancelled",NOW+timedelta(seconds=30))["duplicate"])
            finally:b.close()

    def test_failed_admission_rolls_back_expiry_sweep(self):
        self.reserve("a")
        self.con.execute("CREATE TRIGGER fail_reserve BEFORE INSERT ON cognitive_resource_reservations WHEN NEW.cycle_id='b' BEGIN SELECT RAISE(ABORT,'failed'); END")
        c,r=fixture("b")
        later=NOW+timedelta(seconds=31)
        r["expires_at"]=(later+timedelta(seconds=10)).isoformat()
        with self.assertRaises(sqlite3.IntegrityError):reserve(self.con,c,r,later,environ=self.env)
        self.assertEqual(self.con.execute("SELECT status FROM cognitive_resource_reservations WHERE cycle_id='a'").fetchone()[0],"active")
        self.assertIsNone(self.con.execute("SELECT 1 FROM cognitive_resource_reservations WHERE cycle_id='b'").fetchone())

    def test_exact_durable_revocation_releases_only_matching_reservation(self):
        from services.fabric.msc_resource_reservations import reconcile_revoked
        from services.fabric import msc_plan_approval as approval
        self.con.execute(approval.DDL)
        self.con.execute(approval.REVOCATIONS_DDL)
        c,r=fixture("a")
        r.update(grant_id="grant-a",scope_sha256="scope",schema=approval.SCHEMA,execution_allowed=False,grants_authority=False)
        r["receipt_sha256"]=digest({k:v for k,v in r.items() if k!="receipt_sha256"})
        reserve(self.con,c,r,NOW,environ=self.env)
        self.con.execute("INSERT INTO cognitive_plan_review_approvals VALUES(?,?,?,?,?)",
            ("grant-a","a","a",json.dumps(r),NOW.isoformat()))
        self.assertEqual(reconcile_revoked(self.con,NOW),0)
        approval.revoke(self.con,r,NOW)
        self.assertEqual(reconcile_revoked(self.con,NOW),1)
        self.assertEqual(reconcile_revoked(self.con,NOW),0)
        self.assertEqual(json.loads(self.con.execute("SELECT release_json FROM cognitive_resource_reservations").fetchone()[0])["reason"],"review_revoked")
        self.assertTrue(self.reserve("b")["created"])

    def test_release_and_sweep_require_caller_transaction(self):
        self.con.commit()
        for call in (lambda:release(self.con,"a","cancelled",NOW),lambda:sweep(self.con,NOW)):
            with self.assertRaises(RuntimeError):call()

    def test_released_reservation_replay_cannot_regress_clock(self):
        self.reserve("a")
        release(self.con,"a","cancelled",NOW+timedelta(seconds=1))
        with self.assertRaises(ValueError):release(self.con,"a","cancelled",NOW)
        with self.assertRaises(PermissionError):self.reserve("a")

    def test_missing_durable_approval_cannot_support_active_native_reservation(self):
        from services.fabric.msc_resource_reservations import require_active_approval,SELECT,verify
        from services.fabric import msc_plan_approval as approval
        self.con.execute(approval.DDL)
        self.con.execute(approval.REVOCATIONS_DDL)
        self.reserve("a")
        row=verify(self.con.execute(SELECT).fetchone())
        with self.assertRaisesRegex(PermissionError,"active_approval_missing"):
            require_active_approval(self.con,row,NOW)
