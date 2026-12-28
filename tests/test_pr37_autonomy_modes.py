import hashlib
import json
import sqlite3
import tempfile
import unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from services.fabric.msc_autonomy_modes import DDL,ENV,status,transition
from services.fabric.msc_goal_normalization import digest

NOW=datetime(2026,1,1,tzinfo=timezone.utc)
TOKEN="fixture-mode-transition-"+"x"*32
def grant(revision=0,mode="OBSERVE"):
    return {"grant_id":"fixture-"+str(revision),"operator":"fixture-owner",
        "token_sha256":hashlib.sha256(TOKEN.encode()).hexdigest(),"expected_revision":revision,
        "target_mode":mode,"expires_at":(NOW+timedelta(minutes=5)).isoformat()}
def env(g):return {ENV:json.dumps([g])}
def change(con,g,now=NOW):
    return transition(con,{"Authorization":"Bearer "+TOKEN},
        {k:g[k] for k in ("expected_revision","target_mode")},environ=env(g),now=now)
class AutonomyModeTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"modes.sqlite3"
        self.con=sqlite3.connect(self.path);self.addCleanup(self.con.close)
        self.con.execute(DDL)
    def test_default_off_without_write(self):
        self.assertEqual(status(self.con,environ={},now=NOW)["effective_mode"],"OFF")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_autonomy_modes").fetchone()[0],0)
    def test_persisted_transition_restart(self):
        self.con.execute("BEGIN IMMEDIATE");r=change(self.con,grant());self.con.commit()
        with sqlite3.connect(self.path) as reopened:
            s=status(reopened,environ=env(grant()),now=NOW)
            self.assertEqual(s["effective_mode"],"OBSERVE")
            self.assertEqual(s["mode_sha256"],r["mode_sha256"])
    def test_revoked_expired_and_invalid_policy_off(self):
        self.con.execute("BEGIN IMMEDIATE");change(self.con,grant())
        for e,n in (({},NOW),(env(grant()),NOW+timedelta(minutes=5)),({ENV:"broken"},NOW)):
            self.assertEqual(status(self.con,environ=e,now=n)["effective_mode"],"OFF")
    def test_scoped_execute_does_not_grant_dispatch(self):
        self.con.execute("BEGIN IMMEDIATE");g=grant(mode="SCOPED_EXECUTE");change(self.con,g)
        s=status(self.con,environ=env(g),now=NOW)
        self.assertEqual(s["effective_mode"],"SCOPED_EXECUTE");self.assertFalse(s["execution_allowed"])
        self.assertFalse(s["autonomous_dispatch_available"])
    def test_stale_revision_rejected(self):
        self.con.execute("BEGIN IMMEDIATE");change(self.con,grant())
        with self.assertRaises(PermissionError):change(self.con,grant())
    def test_unknown_target_rejected(self):
        self.con.execute("BEGIN IMMEDIATE")
        with self.assertRaises(ValueError):change(self.con,grant(mode="ALL"))
    def test_unauthorized_transition_no_write(self):
        self.con.execute("BEGIN IMMEDIATE")
        with self.assertRaises(PermissionError):transition(self.con,{},{"expected_revision":0,"target_mode":"PROPOSE"},environ={},now=NOW)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_autonomy_modes").fetchone()[0],0)
    def test_corruption_fail_closed(self):
        self.con.execute("BEGIN IMMEDIATE");change(self.con,grant())
        self.con.execute("UPDATE cognitive_autonomy_modes SET receipt_json='{}'")
        self.assertEqual(status(self.con,environ=env(grant()),now=NOW)["effective_mode"],"OFF")
    def test_regressed_transition_denied(self):
        self.con.execute('BEGIN IMMEDIATE');change(self.con,grant(),NOW+timedelta(seconds=1))
        with self.assertRaises(PermissionError):change(self.con,grant(1,'PROPOSE'),NOW)
    def test_resealed_expiry_mismatch_holds_off(self):
        self.con.execute('BEGIN IMMEDIATE');g=grant();r=change(self.con,g)
        r['expires_at']=(NOW+timedelta(minutes=6)).isoformat();r['mode_sha256']=digest({k:v for k,v in r.items() if k!='mode_sha256'})
        self.con.execute('UPDATE cognitive_autonomy_modes SET receipt_json=?',(json.dumps(r),))
        self.assertEqual(status(self.con,environ=env(g),now=NOW)['effective_mode'],'OFF')
    def test_missing_mode_table_holds_off(self):
        self.con.execute('DROP TABLE cognitive_autonomy_modes')
        self.assertEqual(status(self.con,environ={},now=NOW)['effective_mode'],'OFF')
    def test_rollback_preserves_off(self):
        self.con.execute("BEGIN IMMEDIATE");change(self.con,grant());self.con.rollback()
        self.assertEqual(status(self.con,environ=env(grant()),now=NOW)["effective_mode"],"OFF")

    def test_failed_mode_readback_preserves_off(self):
        self.con.execute("BEGIN IMMEDIATE")
        self.con.execute("CREATE TRIGGER corrupt_mode AFTER INSERT ON cognitive_autonomy_modes BEGIN UPDATE cognitive_autonomy_modes SET receipt_json='{}'; END")
        with self.assertRaises(ValueError):change(self.con,grant())
        self.assertEqual(status(self.con,environ=env(grant()),now=NOW)["effective_mode"],"OFF")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_autonomy_modes").fetchone()[0],0)

    def test_final_history_slot_reserved_for_off(self):
        from unittest.mock import patch
        self.con.execute("BEGIN IMMEDIATE")
        with patch("services.fabric.msc_autonomy_modes.MAX_TRANSITIONS",2):
            change(self.con,grant())
            with self.assertRaisesRegex(PermissionError,"final_slot_reserved_for_off"):
                change(self.con,grant(1,"PROPOSE"))
            self.assertEqual(change(self.con,grant(1,"OFF"))["mode"],"OFF")
            self.assertEqual(status(self.con,environ=env(grant(1,"OFF")),now=NOW)["effective_mode"],"OFF")
