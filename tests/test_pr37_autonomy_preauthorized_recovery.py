import hashlib
import json
import sqlite3
import unittest
from datetime import timedelta
from services.fabric import msc_autonomy_preauthorized_recovery as r
from services.fabric import msc_autonomy_tasks as t
from services.fabric import msc_autonomy_conflict_locks as c
from services.fabric import msc_autonomy_pause as p
from tests.test_pr37_autonomy_attempts import AttemptTests

TOKEN="recovery-fixture-"+"x"*32

class RecoveryTests(unittest.TestCase):
    claim=AttemptTests.claim
    start=AttemptTests.start
    ack=AttemptTests.ack
    transition=AttemptTests.transition
    def setUp(self):
        AttemptTests.setUp(self)
        self.con.commit();self.con.executescript(r.DDL);self.con.execute("BEGIN IMMEDIATE")
    def prepared(self):
        claim=self.claim(seconds=1)
        self.now+=timedelta(seconds=1)
        pin=r.preview(self.con,claim["task"]["task_id"],self.now,environ=self.e)
        grant={"grant_id":"recovery-one","operator":"operator-one","token_sha256":hashlib.sha256(TOKEN.encode()).hexdigest(),
            "action":r.ACTION,"task_id":pin["task_id"],"preview_sha256":pin["preview_sha256"],
            "expires_at":(self.now+timedelta(seconds=20)).isoformat()}
        return claim,pin,{**self.e,r.ENV:json.dumps([grant])}
    def apply(self,pin,env,action=r.ACTION,token=TOKEN):
        return r.apply(self.con,pin["task_id"],action,pin["preview_sha256"],token,self.now,environ=env)
    def test_recovery_holds_without_requeue_and_verifies(self):
        claim,pin,env=self.prepared();out=self.apply(pin,env)
        self.assertTrue(out["new_recovery"])
        self.assertEqual(t.load(self.con,pin["task_id"])["state"],"HELD")
        self.assertIsNone(c.load(self.con,pin["task_id"]))
        self.assertFalse(out["receipt"]["external_effect_verified"])
        self.assertEqual(self.apply(pin,env),{"receipt":out["receipt"],"new_recovery":False,"execution_allowed":False})
    def test_unknown_action_or_missing_grant_denied(self):
        claim,pin,env=self.prepared()
        for action,e in (("delete_files",env),(r.ACTION,self.e)):
            with self.assertRaises(PermissionError):self.apply(pin,e,action)
        self.assertEqual(t.load(self.con,pin["task_id"]),claim["task"])
    def test_wrong_token_and_expired_grant_denied(self):
        claim,pin,env=self.prepared()
        with self.assertRaises(PermissionError):self.apply(pin,env,token="z"*40)
        self.now+=timedelta(seconds=20)
        with self.assertRaises(PermissionError):self.apply(pin,env)
    def test_live_lease_not_recoverable(self):
        claim=self.claim()
        with self.assertRaises(PermissionError):r.preview(self.con,claim["task"]["task_id"],self.now,environ=self.e)
    def test_started_attempt_never_clean_recovery(self):
        claim=self.claim(seconds=1);self.start(claim);self.now+=timedelta(seconds=1)
        with self.assertRaises(PermissionError):r.preview(self.con,claim["task"]["task_id"],self.now,environ=self.e)
    def test_pause_fences_preapproved_operation(self):
        claim,pin,env=self.prepared();p.pause(self.con,0,0,self.now)
        with self.assertRaises(PermissionError):self.apply(pin,env)
    def test_budget_exhaustion_before_mutation(self):
        from unittest.mock import patch
        claim,pin,env=self.prepared()
        with patch.object(r,"MAX_PER_HOUR",0):
            with self.assertRaises(PermissionError):self.apply(pin,env)
        self.assertEqual(t.load(self.con,pin["task_id"]),claim["task"])
    def test_restart_verifies_backing_events(self):
        claim,pin,env=self.prepared();out=self.apply(pin,env);self.con.commit()
        with sqlite3.connect(self.path) as peer:
            self.assertEqual(r.load(peer,"recovery-one"),out["receipt"])
    def test_deleted_receipt_cannot_reset_recovery_budget(self):
        claim,pin,env=self.prepared();self.apply(pin,env)
        self.con.execute("DELETE FROM cognitive_autonomy_recovery_receipts")
        with self.assertRaises(ValueError):self.apply(pin,env)

    def test_failed_receipt_insert_rolls_back_hold_and_lock_release(self):
        claim,pin,env=self.prepared()
        self.con.execute("CREATE TEMP TRIGGER reject_recovery BEFORE INSERT ON cognitive_autonomy_recovery_receipts BEGIN SELECT RAISE(ABORT,'failed'); END")
        with self.assertRaises(sqlite3.IntegrityError):self.apply(pin,env)
        self.assertEqual(t.load(self.con,pin["task_id"]),claim["task"])
        self.assertIsNotNone(c.load(self.con,pin["task_id"]))
        self.assertEqual(r.validate_budget_history(self.con),[])
        self.con.execute("DROP TRIGGER reject_recovery")
        self.assertTrue(self.apply(pin,env)["new_recovery"])

    def test_resealed_recovery_lease_pin_cannot_change(self):
        from services.fabric.msc_goal_normalization import digest
        claim,pin,env=self.prepared();receipt=self.apply(pin,env)["receipt"]
        receipt["lease_sha256"]="0"*64
        receipt["receipt_sha256"]=digest({k:v for k,v in receipt.items() if k!="receipt_sha256"})
        self.con.execute("UPDATE cognitive_autonomy_recovery_receipts SET receipt_json=?",(json.dumps(receipt,sort_keys=True),))
        with self.assertRaisesRegex(ValueError,"lease_binding_invalid"):
            r.load(self.con,"recovery-one")
