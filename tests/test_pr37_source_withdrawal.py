import hashlib
import json
import sqlite3
import tempfile
import unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from services.fabric import msc_source_withdrawal as w
from services.fabric.msc_context_manifest import ContextHold
from services.fabric.msc_source_dependencies import index,validate_current
from tests.test_pr37_source_dependencies import fixture

TOKEN="withdraw-fixture-"+"x"*32

class WithdrawalTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"cycles.sqlite"
        self.con=sqlite3.connect(self.path);self.addCleanup(self.con.close)
        self.con.executescript("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY);"+w.DDL)
        self.con.execute("BEGIN IMMEDIATE")
        self.engine,self.state,self.args=fixture()
        self.receipt=w.manifest(index(**self.args))
        self.con.execute("INSERT INTO cognitive_cycles VALUES('cycle-one')")
        w.register(self.con,"cycle-one",self.receipt)
        self.now=datetime.now(timezone.utc)
        self.grant={"grant_id":"withdraw-one","operator":"operator","source_key":w.key("memory","m"),
            "token_sha256":hashlib.sha256(TOKEN.encode()).hexdigest(),"expires_at":(self.now+timedelta(minutes=5)).isoformat()}
        self.env={w.ENV:json.dumps([self.grant])}
    def withdraw(self,token=TOKEN,reference="m"):
        return w.withdraw(self.con,"memory",reference,token,self.now,environ=self.env)
    def test_exact_withdrawal_and_reverse_index(self):
        r=self.withdraw();self.assertEqual(self.withdraw(),r)
        self.assertEqual(w.affected(self.con,"memory","m")["cycle_ids"],["cycle-one"])
        with self.assertRaises(ContextHold):w.require_keys(self.con,self.receipt["source_keys"])
        w.require_keys(self.con,[w.key("memory","different")])
    def test_grant_cannot_withdraw_other_source(self):
        for token,ref in ((TOKEN,"other"),("x"*40,"m")):
            with self.assertRaises(PermissionError):self.withdraw(token,ref)
        w.require_keys(self.con,self.receipt["source_keys"])
    def test_restart_retains_withdrawal_even_after_grant_removed(self):
        self.withdraw();self.con.commit()
        with sqlite3.connect(self.path) as peer:
            with self.assertRaises(ContextHold):w.require_keys(peer,self.receipt["source_keys"])
    def test_registration_denies_withdrawn_sources(self):
        self.withdraw();self.con.execute("INSERT INTO cognitive_cycles VALUES('cycle-two')")
        with self.assertRaises(ContextHold):w.register(self.con,"cycle-two",self.receipt)
    def test_missing_reverse_index_row_fails(self):
        self.con.execute("DELETE FROM cognitive_source_reverse_dependencies WHERE source_key=?",(w.key("memory","m"),))
        with self.assertRaises(ContextHold):w.verify_registered(self.con,"cycle-one",self.receipt)
    def test_native_revalidation_holds_even_when_source_unchanged(self):
        self.withdraw();self.con.commit()
        self.engine.db_path=self.path
        self.engine._connect=lambda:sqlite3.connect(self.path)
        with self.assertRaises(ContextHold):validate_current(self.engine,**self.args)
    def test_tampered_receipt_fails_closed(self):
        self.withdraw()
        self.con.execute("UPDATE cognitive_source_withdrawals SET receipt_json='{}'")
        with self.assertRaises(ValueError):w.require_keys(self.con,self.receipt["source_keys"])
    def test_deleted_withdrawal_receipt_does_not_restore_access(self):
        self.withdraw()
        self.con.execute("DELETE FROM cognitive_source_withdrawals")
        with self.assertRaises(ContextHold):w.require_keys(self.con,self.receipt["source_keys"])
    def test_deleted_tombstone_does_not_restore_access(self):
        self.withdraw()
        self.con.execute("DELETE FROM cognitive_source_withdrawal_tombstones")
        with self.assertRaises(ContextHold):w.require_keys(self.con,self.receipt["source_keys"])
