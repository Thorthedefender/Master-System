import hashlib
import json
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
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
        self.con.executescript("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY,result_json TEXT);"+w.DDL)
        self.con.execute("BEGIN IMMEDIATE")
        self.engine,self.state,self.args=fixture()
        self.receipt=w.manifest(index(**self.args))
        self.con.execute("INSERT INTO cognitive_cycles(cycle_id) VALUES('cycle-one')")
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
        self.withdraw();self.con.execute("INSERT INTO cognitive_cycles(cycle_id) VALUES('cycle-two')")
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
    def stored_cycle(self,cid,domain=None,registered=False):
        args=self.args
        deps=index(**args)
        evidence={"source_dependencies":deps}
        if domain is not None:evidence["domain_adapter"]=domain
        if registered:evidence["source_dependency_registry"]=w.manifest(deps)
        return {"cycle_id":cid,"goal":args["goal"],"memory_recall":args["memory"],
            "world_context":args["world"],"associative_reasoning":args["reasoning"],
            "logic":args["logical"],"evidence":evidence}
    def domain(self):
        return {"native_evidence":{"input_sha256":"a"*64,"source_revision_sha256":"b"*64,"grant_binding":"c"*64}}
    def test_historical_backfill_indexes_withdrawn_sources_without_reauthorizing(self):
        self.withdraw()
        old=self.stored_cycle("cycle-two")
        self.con.execute("INSERT INTO cognitive_cycles VALUES(?,?)",("cycle-two",json.dumps(old)))
        result=w.backfill(self.con,after="cycle-one",limit=1)
        self.assertEqual(result["indexed"],1)
        self.assertFalse(result["current_reuse_allowed"])
        self.assertEqual(w.affected(self.con,"memory","m")["cycle_ids"],["cycle-one","cycle-two"])
        with self.assertRaises(ContextHold):w.verify_cycle_registry(self.con,"cycle-two",index(**self.args),None,None)
        self.assertEqual(json.loads(self.con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id='cycle-two'").fetchone()[0]),old)
    def test_domain_backfill_preserves_original_receipt(self):
        domain=self.domain();old=self.stored_cycle("cycle-one",domain,True)
        self.con.execute("UPDATE cognitive_cycles SET result_json=? WHERE cycle_id='cycle-one'",(json.dumps(old),))
        result=w.backfill(self.con)
        self.assertEqual(result["indexed"],1)
        new=w.manifest(index(**self.args),domain)
        w.verify_registered(self.con,"cycle-one",new)
        w.verify_cycle_registry(self.con,"cycle-one",index(**self.args),domain,self.receipt)
        self.assertEqual(len(new["source_keys"]),len(self.receipt["source_keys"])+3)
        self.assertEqual(w.backfill(self.con)["indexed"],1)
    def test_domain_withdrawal_blocks_native_revalidation(self):
        domain=self.domain()
        grant={**self.grant,"source_key":w.key("domain_input","a"*64)}
        w.withdraw(self.con,"domain_input","a"*64,TOKEN,self.now,environ={w.ENV:json.dumps([grant])})
        self.con.commit()
        self.engine.db_path=self.path
        self.engine._connect=lambda:sqlite3.connect(self.path)
        with self.assertRaises(ContextHold):validate_current(self.engine,**self.args,domain=domain)
        validate_current(self.engine,**self.args)
    def test_backfill_does_not_repair_deleted_registered_manifest(self):
        old=self.stored_cycle("cycle-one",registered=True)
        self.con.execute("UPDATE cognitive_cycles SET result_json=? WHERE cycle_id='cycle-one'",(json.dumps(old),))
        self.con.execute("DELETE FROM cognitive_source_reverse_dependencies")
        self.con.execute("DELETE FROM cognitive_source_dependency_manifests")
        with self.assertRaises(ContextHold):w.backfill(self.con)
    def test_failed_tombstone_write_rolls_back_withdrawal(self):
        self.con.execute("CREATE TEMP TRIGGER reject_tombstone BEFORE INSERT ON cognitive_source_withdrawal_tombstones BEGIN SELECT RAISE(ABORT,'failed'); END")
        with self.assertRaises(sqlite3.IntegrityError):self.withdraw()
        self.assertIsNone(w.load(self.con,self.grant["source_key"]))
        self.assertTrue(self.con.in_transaction)
    def test_registration_failure_does_not_leave_partial_manifest(self):
        self.con.execute("INSERT INTO cognitive_cycles(cycle_id) VALUES('cycle-two')")
        self.con.execute("CREATE TEMP TRIGGER reject_reverse BEFORE INSERT ON cognitive_source_reverse_dependencies BEGIN SELECT RAISE(ABORT,'failed'); END")
        with self.assertRaises(sqlite3.IntegrityError):w.register(self.con,"cycle-two",self.receipt)
        self.assertIsNone(self.con.execute("SELECT manifest_sha256 FROM cognitive_source_dependency_manifests WHERE cycle_id='cycle-two'").fetchone())
        self.assertTrue(self.con.in_transaction)
    def test_backfill_rejects_downgraded_domain_manifest(self):
        domain=self.domain();old=self.stored_cycle("cycle-one",domain,True)
        old["evidence"]["source_dependency_registry"]=w.manifest(index(**self.args),domain)
        self.con.execute("UPDATE cognitive_cycles SET result_json=? WHERE cycle_id='cycle-one'",(json.dumps(old),))
        with self.assertRaises(ContextHold):w.backfill(self.con)
    def test_native_cycle_withdrawal_blocks_reuse_and_new_disposition(self):
        from contextlib import closing
        from services.fabric.msc_cognitive_cycle import CognitiveCycleEngine
        from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
        from services.fabric.msc_logic_rules import LogicRuleStore
        from services.fabric.msc_source_dependencies import verify_current_cycle
        from services.fabric import msc_replay_cache as cache
        root=self.path.parent
        fabric=ExpandedCognitiveFabricStore(root/"native-fabric.sqlite3")
        logic=LogicRuleStore(root/"native-logic.sqlite3")
        engine=CognitiveCycleEngine(root/"native-cycles.sqlite3",fabric,logic)
        logic.create_rule(name="withdrawal fixture",when=[{"fact":"fixture_input","op":"eq","value":True}],
                          then={"fixture_output":True},priority=50)
        args={"goal":"Review fixture evidence","observations":{"fixture_input":True},"constraints":[]}
        cycle=engine.run(**args)["cycle"]
        verify_current_cycle(engine,cycle)
        ref=cycle["evidence"]["source_dependencies"]["rule_revision"]
        grant={**self.grant,"source_key":w.key("rule_revision",ref)}
        cache.evict_shared()
        self.addCleanup(cache.evict_shared)
        cache.shared_put("withdrawal-fixture",b'{"facts":{}}')
        with patch.dict("os.environ",{w.ENV:json.dumps([grant])}):
            receipt=engine.withdraw_reasoning_source("rule_revision",ref,TOKEN)
        self.assertTrue(receipt["withdrawn"])
        self.assertIsNone(cache.shared_get("withdrawal-fixture"))
        self.assertIn(cycle["cycle_id"],engine.withdrawn_source_dependents("rule_revision",ref)["cycle_ids"])
        with self.assertRaises(ContextHold):verify_current_cycle(engine,cycle)
        with self.assertRaises(ContextHold):engine.run(**args)
        with closing(engine._connect()) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM cognitive_cycles").fetchone()[0],1)
    def test_offline_maintenance_preview_and_apply(self):
        from ops.maintenance.msc_source_index_backfill import maintain
        old=self.stored_cycle("cycle-two")
        self.con.execute("INSERT INTO cognitive_cycles VALUES(?,?)",("cycle-two",json.dumps(old)))
        self.con.commit()
        preview=maintain(self.path,after="cycle-one",limit=1)
        self.assertEqual(preview["indexed"],1)
        self.assertFalse(preview["committed"])
        self.assertIsNone(self.con.execute("SELECT manifest_sha256 FROM cognitive_source_dependency_manifests WHERE cycle_id='cycle-two'").fetchone())
        result=maintain(self.path,after="cycle-one",limit=1,apply=True)
        self.assertTrue(result["committed"])
        w.verify_registered(self.con,"cycle-two",self.receipt)
        self.assertEqual(json.loads(self.con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id='cycle-two'").fetchone()[0]),old)
        with self.assertRaises(FileNotFoundError):maintain(self.path.parent/"missing.sqlite")
        self.assertFalse((self.path.parent/"missing.sqlite").exists())
    def test_deleted_tombstone_does_not_restore_access(self):
        self.withdraw()
        self.con.execute("DELETE FROM cognitive_source_withdrawal_tombstones")
        with self.assertRaises(ContextHold):w.require_keys(self.con,self.receipt["source_keys"])
