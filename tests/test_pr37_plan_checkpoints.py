import json
import sqlite3
from services.fabric.msc_plan_checkpoints import seal
import unittest
from datetime import datetime,timezone
from unittest.mock import patch
from services.fabric.msc_plan_checkpoints import DDL,initialize,recovery,report_uncertain,reconciliation_model

NOW=datetime(2026,1,1,tzinfo=timezone.utc)
def fixture():
    return {"cycle_id":"a","evidence":{"plan_revision":{"declared":True,"scope_admitted":True,"revision_sha256":"rev"},
        "plan_graph":{"steps":[{"id":"a","depends_on":[]},{"id":"b","depends_on":["a"]},{"id":"c","depends_on":[]}],"order":["a","b","c"],"required_closure":["a","b"]}}}
class CheckpointsTests(unittest.TestCase):
    def setUp(self):
        self.con=sqlite3.connect(":memory:");self.addCleanup(self.con.close)
        self.con.execute("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY)")
        self.con.execute("INSERT INTO cognitive_cycles VALUES('a')")
        self.con.executescript(DDL)
        p=patch("services.fabric.msc_plan_checkpoints.verify_cycle_plan_revision",side_effect=lambda c:c["evidence"]["plan_revision"])
        p.start();self.addCleanup(p.stop)
        self.c=fixture()
    def test_idempotent_initialization(self):
        a=initialize(self.con,self.c,NOW)
        self.assertEqual(a,initialize(self.con,self.c,NOW))
        self.assertEqual(a["verified_completed_steps"],[])
    def test_uncertain_step_and_dependents_held(self):
        initialize(self.con,self.c,NOW)
        report_uncertain(self.con,self.c,"a",NOW)
        r=recovery(self.con,self.c)
        self.assertEqual(r["reconciliation_held_steps"],["a","b"])
        self.assertFalse(r["automatic_retry_allowed"])
        self.assertIsNone(r["resume_step"])
    def test_duplicate_report_idempotent(self):
        initialize(self.con,self.c,NOW)
        self.assertEqual(report_uncertain(self.con,self.c,"b",NOW),report_uncertain(self.con,self.c,"b",NOW))
    def test_uninitialized_or_unknown_step_denied(self):
        with self.assertRaises(ValueError):report_uncertain(self.con,self.c,"a",NOW)
        initialize(self.con,self.c,NOW)
        with self.assertRaises(ValueError):report_uncertain(self.con,self.c,"x",NOW)
    def test_tampered_checkpoint_rejected(self):
        initialize(self.con,self.c,NOW)
        self.con.execute("UPDATE cognitive_plan_checkpoints SET receipt_json='{}' WHERE step_id='a'")
        with self.assertRaises(ValueError):recovery(self.con,self.c)
    def test_resealed_uncertainty_cannot_claim_execution(self):
        initialize(self.con,self.c,NOW);r=report_uncertain(self.con,self.c,'a',NOW)
        r.pop('checkpoint_sha256');r['execution_confirmed']=True
        self.con.execute("UPDATE cognitive_checkpoint_uncertainties SET receipt_json=?",(json.dumps(seal(r)),))
        with self.assertRaises(ValueError):recovery(self.con,self.c)
    def test_duplicate_graph_and_forward_dependency_denied(self):
        g=self.c['evidence']['plan_graph'];g['steps'].append(dict(g['steps'][0]))
        with self.assertRaises(ValueError):initialize(self.con,self.c,NOW)
        g['steps'].pop();g['steps'][0]['depends_on']=['b']
        with self.assertRaises(ValueError):initialize(self.con,self.c,NOW)
        self.assertEqual(self.con.execute('SELECT count(*) FROM cognitive_plan_checkpoints').fetchone()[0],0)
    def test_changed_revision_rejected(self):
        initialize(self.con,self.c,NOW)
        self.c["evidence"]["plan_revision"]["revision_sha256"]="new"
        with self.assertRaises(ValueError):recovery(self.con,self.c)
    def test_crash_window_not_retried(self):
        self.assertEqual(reconciliation_model(True,"unknown")["model_state"],"uncertain")
        for result in ("applied","not_applied","unknown"):
            self.assertFalse(reconciliation_model(True,result)["retry_allowed"])

    def test_initialization_failure_does_not_leave_partial_baseline(self):
        self.con.execute("CREATE TRIGGER fail_checkpoint BEFORE INSERT ON cognitive_plan_checkpoints WHEN NEW.step_id='b' BEGIN SELECT RAISE(ABORT,'failed'); END")
        with self.assertRaises(sqlite3.IntegrityError):initialize(self.con,self.c,NOW)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_plan_checkpoints").fetchone()[0],0)

    def test_retained_divergence_prevents_deleted_uncertainty_from_disappearing(self):
        from services.fabric.msc_effect_divergence import DDL as divergence_ddl
        from services.fabric.msc_goal_normalization import digest
        self.con.execute(divergence_ddl)
        state=initialize(self.con,self.c,NOW)
        base=state["checkpoints"][0]
        report_uncertain(self.con,self.c,"a",NOW)
        from services.fabric.msc_effect_divergence import SCHEMA,compare
        self.c["evidence"]["plan_graph"]["declared"]=True
        self.c["observations"]={"plan_targets":{"schema":"MSC-DECISION-SCOPE-1.0","maximum_records":1,"steps":[{"step_id":"a","entity_ids":["one"]}]},
            "plan_expected_effects":{"schema":SCHEMA,"steps":[{"step_id":"a","targets":[{"entity_id":"one","expected_projection_sha256":"a"*64}]}]}}
        r={"schema":SCHEMA,"cycle_id":"a","step_id":"a","revision_sha256":"rev","checkpoint_sha256":base["checkpoint_sha256"],
            "review_receipt_sha256":"review","world_revision":2,"native_snapshot_available":True,
            **compare({"one":"a"*64},{"one":"b"*64}),"independent_effect_adapter_available":False,"automatic_progression_allowed":False}
        r["observation_sha256"]=digest(r)
        self.con.execute("INSERT INTO cognitive_effect_divergences VALUES(?,?,?,?,?,?)",("a","a","rev",r["observation_sha256"],json.dumps(r),NOW.isoformat()))
        self.assertEqual(recovery(self.con,self.c)["reconciliation_held_steps"],["a","b"])
        self.con.execute("DELETE FROM cognitive_checkpoint_uncertainties")
        with self.assertRaises(ValueError):recovery(self.con,self.c)

    def test_uncertainty_deletion_detected_without_divergence(self):
        initialize(self.con,self.c,NOW)
        report_uncertain(self.con,self.c,"a",NOW)
        self.con.execute("DELETE FROM cognitive_checkpoint_uncertainties")
        with self.assertRaisesRegex(ValueError,"journal_uncertainty_inventory_changed"):
            recovery(self.con,self.c)

    def test_journal_append_only_and_atomic_report(self):
        initialize(self.con,self.c,NOW)
        self.con.execute("CREATE TRIGGER fail_journal BEFORE INSERT ON cognitive_checkpoint_journal WHEN NEW.event_no=1 BEGIN SELECT RAISE(ABORT,'failed'); END")
        with self.assertRaises(sqlite3.IntegrityError):report_uncertain(self.con,self.c,"a",NOW)
        self.assertEqual(recovery(self.con,self.c)["uncertainties"],[])
        self.con.execute("DROP TRIGGER fail_journal")
        report_uncertain(self.con,self.c,"a",NOW)
        for sql in ("DELETE FROM cognitive_checkpoint_journal","UPDATE cognitive_checkpoint_journal SET receipt_json='{}'"):
            with self.assertRaises(sqlite3.IntegrityError):self.con.execute(sql)
        self.assertEqual(recovery(self.con,self.c)["reconciliation_held_steps"],["a","b"])

    def test_legacy_adoption_preserves_existing_uncertainty(self):
        from services.fabric.msc_plan_checkpoints import baseline,uncertainty_receipt,journal
        rows=baseline(self.c)
        self.con.executemany("INSERT INTO cognitive_plan_checkpoints VALUES(?,?,?,?,?)",
            [(r["cycle_id"],r["step_id"],r["revision_sha256"],json.dumps(r),NOW.isoformat()) for r in rows])
        self.con.execute("INSERT INTO cognitive_checkpoint_uncertainties VALUES(?,?,?,?)",
            ("a","a",json.dumps(uncertainty_receipt(rows[0])),NOW.isoformat()))
        self.assertIsNone(journal(self.con,self.c,rows))
        self.assertEqual(initialize(self.con,self.c,NOW)["reconciliation_held_steps"],["a","b"])
        self.assertEqual(journal(self.con,self.c,rows)["origin"],"legacy_adopted")
        report_uncertain(self.con,self.c,"c",NOW)
        self.assertEqual(journal(self.con,self.c,rows)["event_count"],2)

    def test_regressed_clock_and_orphan_journal_denied(self):
        from datetime import timedelta
        initialize(self.con,self.c,NOW)
        with self.assertRaisesRegex(ValueError,"clock_regressed"):
            report_uncertain(self.con,self.c,"a",NOW-timedelta(seconds=1))
        self.con.execute("DELETE FROM cognitive_plan_checkpoints")
        with self.assertRaisesRegex(ValueError,"journal_orphan"):
            recovery(self.con,self.c)

    def test_restart_retains_uncertainty_journal(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"checkpoints.sqlite"
            initialize(self.con,self.c,NOW)
            report_uncertain(self.con,self.c,"a",NOW)
            self.con.commit()
            with sqlite3.connect(path) as target:self.con.backup(target)
            with sqlite3.connect(path) as reopened:
                self.assertEqual(recovery(reopened,self.c)["reconciliation_held_steps"],["a","b"])
                reopened.execute("DELETE FROM cognitive_checkpoint_uncertainties")
                with self.assertRaises(ValueError):recovery(reopened,self.c)

    def test_timestamp_tampering_detected_against_retained_journal(self):
        from datetime import timedelta
        initialize(self.con,self.c,NOW)
        report_uncertain(self.con,self.c,"b",NOW+timedelta(seconds=1))
        self.con.execute("UPDATE cognitive_checkpoint_uncertainties SET created_at=?",(NOW.isoformat(),))
        with self.assertRaisesRegex(ValueError,"journal_uncertainty_changed"):
            recovery(self.con,self.c)
