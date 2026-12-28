import sqlite3
import tempfile
import unittest
from datetime import datetime,timezone
from pathlib import Path
from services.storage.msc_sqlite import durable_connect
from services.fabric.msc_decision_idempotency import DDL,bind,atomic_local,lookup,reconcile_deferred
from services.fabric.msc_goal_normalization import digest
import json

NOW=datetime(2026,1,1,tzinfo=timezone.utc)
KEY="restart-operation-0001"
REVIEW={"scope_sha256":"s","cycle_id":"c","revision_sha256":"r","receipt_sha256":"review",
        "operator_review_attested":True,"execution_approval":False}
class RestartTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.path=Path(folder.name)/"review.sqlite"
        con=durable_connect(self.path)
        try:
            con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
            con.execute("INSERT INTO cognitive_cycles VALUES('c')")
            con.execute("CREATE TABLE local_effects(effect_id TEXT PRIMARY KEY)")
            con.executescript(DDL);con.commit()
        finally:con.close()
        self.binding=bind(KEY,"plan_checkpoint_review",REVIEW,{"uncertain_step_id":"a"})
    def open(self):
        con=durable_connect(self.path);con.execute("BEGIN IMMEDIATE")
        return con
    def apply(self,con):
        con.execute("INSERT INTO local_effects VALUES('local-review')")
        return {"effect_id":"local-review","execution_allowed":False}
    def reconcile(self,con,result):
        if con.execute("SELECT 1 FROM local_effects WHERE effect_id=?",(result["effect_id"],)).fetchone() is None:
            raise ValueError("missing_local_effect")
    def run_operation(self,con):
        return atomic_local(con,self.binding,lambda:self.apply(con),lambda r:self.reconcile(con,r),NOW)
    def test_committed_retry_after_connection_restart(self):
        con=self.open()
        try:r=self.run_operation(con);con.commit()
        finally:con.close()
        con=self.open()
        try:
            self.assertEqual(self.run_operation(con),r)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM local_effects").fetchone()[0],1)
            self.assertFalse(r["native_effect_verified"])
            con.commit()
        finally:con.close()
    def test_uncommitted_crash_rolls_back_both(self):
        con=self.open();self.run_operation(con);con.close()
        con=self.open()
        try:
            self.assertIsNone(lookup(con,self.binding))
            self.assertEqual(con.execute("SELECT COUNT(*) FROM local_effects").fetchone()[0],0)
            self.run_operation(con);con.commit()
        finally:con.close()
    def test_failed_reconciliation_rolls_back_local_write(self):
        con=self.open()
        try:
            def fail(_):raise ValueError("missing")
            with self.assertRaises(ValueError):
                atomic_local(con,self.binding,lambda:self.apply(con),fail,NOW)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM local_effects").fetchone()[0],0)
            self.assertIsNone(lookup(con,self.binding));con.commit()
        finally:con.close()
    def test_corrupt_missing_backing_never_reexecutes(self):
        con=self.open()
        try:self.run_operation(con);con.execute("DELETE FROM local_effects");con.commit()
        finally:con.close()
        con=self.open()
        try:
            with self.assertRaises(ValueError):self.run_operation(con)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM local_effects").fetchone()[0],0)
        finally:con.close()
    def test_changed_step_key_conflicts(self):
        con=self.open()
        try:
            self.run_operation(con)
            changed=bind(KEY,"plan_checkpoint_review",REVIEW,{"uncertain_step_id":"b"})
            with self.assertRaises(PermissionError):lookup(con,changed)
        finally:con.close()
    def test_deferred_replay_checks_dependencies_and_preserves_terminal_state(self):
        con=self.open()
        try:
            con.execute("CREATE TABLE cognitive_deferred_decisions(cycle_id TEXT,receipt_json TEXT,status TEXT)")
            con.execute("CREATE TABLE cognitive_deferred_dependencies(cycle_id TEXT,dependency_sha256 TEXT,projection_sha256 TEXT)")
            r={"cycle_id":"c","dependency_count":1,"dependency_index_sha256":digest({"key":"value"})}
            r["receipt_sha256"]=digest(r)
            con.execute("INSERT INTO cognitive_deferred_decisions VALUES(?,?,'expired')",("c",json.dumps(r)))
            con.execute("INSERT INTO cognitive_deferred_dependencies VALUES('c','key','value')")
            reconcile_deferred(con,"c",{"receipt":r,"status":"waiting"})
            self.assertEqual(con.execute("SELECT status FROM cognitive_deferred_decisions").fetchone()[0],"expired")
            con.execute("DELETE FROM cognitive_deferred_dependencies")
            with self.assertRaises(ValueError):reconcile_deferred(con,"c",{"receipt":r})
        finally:con.close()
    def test_resealed_non_object_result_denied(self):
        con=self.open()
        try:
            r=self.run_operation(con);r['result']=[];r['operation_sha256']=digest({k:v for k,v in r.items() if k!='operation_sha256'})
            con.execute('UPDATE cognitive_decision_operations SET receipt_json=?',(json.dumps(r),))
            with self.assertRaises(ValueError):lookup(con,self.binding)
        finally:con.close()
    def test_duplicate_dependency_rows_denied(self):
        con=self.open()
        try:
            con.execute('CREATE TABLE cognitive_deferred_decisions(cycle_id TEXT,receipt_json TEXT,status TEXT)')
            con.execute('CREATE TABLE cognitive_deferred_dependencies(cycle_id TEXT,dependency_sha256 TEXT,projection_sha256 TEXT)')
            r={'cycle_id':'c','dependency_count':1,'dependency_index_sha256':digest({'key':'value'})};r['receipt_sha256']=digest(r)
            con.execute('INSERT INTO cognitive_deferred_decisions VALUES(?,?,?)',('c',json.dumps(r),'waiting'))
            con.executemany('INSERT INTO cognitive_deferred_dependencies VALUES(?,?,?)',[('c','key','value')]*2)
            with self.assertRaises(ValueError):reconcile_deferred(con,'c',{'receipt':r})
        finally:con.close()
    def test_action_conflict(self):
        con=self.open()
        try:
            self.run_operation(con)
            with self.assertRaises(PermissionError):lookup(con,bind(KEY,"defer_decision",REVIEW,{}))
        finally:con.close()

    def test_orphan_postcondition_blocks_recreating_operation_after_restart(self):
        from services.fabric.msc_local_postconditions import DDL as POST
        con=self.open()
        try:
            con.execute(POST)
            # Model a damaged legacy database without FK enforcement.
            con.execute("CREATE TABLE IF NOT EXISTS orphan_fixture(key TEXT)")
            con.commit()
            con.execute("PRAGMA foreign_keys=OFF")
            con.execute("BEGIN IMMEDIATE")
            con.execute("INSERT INTO cognitive_local_postconditions VALUES(?,?,?,?)",(self.binding["key_sha256"],"missing","{}",NOW.isoformat()))
            con.commit()
        finally:con.close()
        con=self.open()
        try:
            with self.assertRaises(ValueError):self.run_operation(con)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM local_effects").fetchone()[0],0)
        finally:con.close()

    def test_failed_final_postcondition_rolls_back_effect_and_operation(self):
        con=self.open()
        try:
            def fail(_):
                con.execute("CREATE TABLE finalization_marker(value TEXT)")
                raise ValueError("postcondition failed")
            with self.assertRaisesRegex(ValueError,"postcondition failed"):
                atomic_local(con,self.binding,lambda:self.apply(con),lambda r:self.reconcile(con,r),NOW,finalize=fail)
            self.assertIsNone(lookup(con,self.binding))
            self.assertEqual(con.execute("SELECT COUNT(*) FROM local_effects").fetchone()[0],0)
            self.assertIsNone(con.execute("SELECT 1 FROM sqlite_master WHERE name='finalization_marker'").fetchone())
            con.commit()
        finally:con.close()
        con=self.open()
        try:
            self.run_operation(con);con.commit()
        finally:con.close()

    def test_replay_finalizer_failure_preserves_committed_original(self):
        from datetime import timedelta
        con=self.open()
        try:r=self.run_operation(con);con.commit()
        finally:con.close()
        con=self.open()
        try:
            def fail(_):
                con.execute("DELETE FROM local_effects")
                raise ValueError("finalizer")
            with self.assertRaises(ValueError):
                atomic_local(con,self.binding,lambda:self.apply(con),lambda x:self.reconcile(con,x),NOW,finalize=fail)
            self.assertEqual(lookup(con,self.binding),r)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM local_effects").fetchone()[0],1)
            with self.assertRaisesRegex(ValueError,"clock_regressed"):
                atomic_local(con,self.binding,lambda:self.apply(con),lambda x:self.reconcile(con,x),NOW-timedelta(seconds=1))
        finally:con.close()
