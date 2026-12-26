import json
import sqlite3
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from services.fabric import msc_autonomy_scheduler as s
from services.fabric import msc_autonomy_modes as m
from services.fabric.msc_goal_normalization import digest
from tests.test_pr37_autonomy_modes import NOW,grant,change,env

def definition(**kwargs):
    return {"schedule_id":"schedule-one","owner":"operator-one","project":"legacy-shared",
        "action":"inspect_runtime_contract","interval_seconds":60,"enabled":True,**kwargs}
class SchedulerTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"scheduler.sqlite3"
        self.con=sqlite3.connect(self.path);self.addCleanup(self.con.close)
        self.con.execute("PRAGMA foreign_keys=ON")
        self.con.executescript(m.DDL+s.DDL)
        self.con.execute("BEGIN IMMEDIATE")
        self.g=grant(mode="OBSERVE");change(self.con,self.g)
    def policy(self,*rows):return {**env(self.g),s.ENV:json.dumps(list(rows))}
    def apply(self,rows,rev=0,now=NOW):return s.reconcile(self.con,rev,now,environ=self.policy(*rows))
    def nominate(self,pin=None,now=NOW+timedelta(seconds=60),environ=None):
        pin=pin or s.schedule_row(self.con,"schedule-one")[0]
        return s.nominate(self.con,"schedule-one",pin["config_revision"],pin["schedule_sha256"],now,
            environ=self.policy(definition()) if environ is None else environ)
    def test_absent_policy_does_not_register(self):
        with self.assertRaises(PermissionError):s.reconcile(self.con,0,NOW,environ={})
        self.assertEqual(s.config(self.con)["revision"],0)
    def test_duplicate_logical_job_rejected(self):
        with self.assertRaises(PermissionError):self.apply([definition(),definition(schedule_id="other")])
    def test_stale_scheduler_cannot_nominate_same_slot(self):
        self.apply([definition()]);pin=s.schedule_row(self.con,"schedule-one")[0]
        self.con.commit()
        with sqlite3.connect(self.path) as peer:
            peer.execute("BEGIN IMMEDIATE")
            r=s.nominate(peer,"schedule-one",1,pin["schedule_sha256"],NOW+timedelta(seconds=60),environ=self.policy(definition()))
            self.assertFalse(r["worker_claimed"])
        self.con.execute("BEGIN IMMEDIATE")
        with self.assertRaises(PermissionError):self.nominate(pin)
    def test_disabled_or_removed_schedule_denied(self):
        self.apply([definition()]);self.apply([],1)
        with self.assertRaises(PermissionError):self.nominate(environ=self.policy())
    def test_owner_change_rejected(self):
        self.apply([definition()])
        with self.assertRaises(PermissionError):self.apply([definition(owner="other")],1)
    def test_rename_cannot_reset_job(self):
        self.apply([definition()])
        with self.assertRaises(PermissionError):self.apply([definition(schedule_id="other")],1)
    def test_mode_revocation_denies_nomination(self):
        self.apply([definition()])
        with self.assertRaises(PermissionError):self.nominate(environ={s.ENV:json.dumps([definition()])})
    def test_policy_change_without_reconcile_denied(self):
        self.apply([definition()])
        with self.assertRaises(PermissionError):self.nominate(environ=self.policy(definition(interval_seconds=120)))
    def test_late_tick_does_not_catch_up(self):
        self.apply([definition()])
        now=NOW+timedelta(seconds=180)
        r=self.nominate(now=now)
        self.assertEqual(r["sequence"],1)
        with self.assertRaises(PermissionError):self.nominate(now=now)
    def test_deleted_registry_row_cannot_reset_schedule(self):
        self.apply([definition()]);self.con.execute('DELETE FROM cognitive_autonomy_schedules')
        with self.assertRaises(ValueError):self.apply([definition()],1)
    def test_deleted_tombstone_cannot_reset_schedule(self):
        self.apply([definition()]);self.apply([],1);self.con.execute('DELETE FROM cognitive_autonomy_schedules')
        with self.assertRaises(ValueError):self.apply([definition()],2)
    def test_resealed_definition_change_denied(self):
        self.apply([definition()]);r=s.schedule_row(self.con,'schedule-one')[0]
        r['definition']['interval_seconds']=120;r['schedule_sha256']=digest({k:v for k,v in r.items() if k!='schedule_sha256'})
        self.con.execute('UPDATE cognitive_autonomy_schedules SET receipt_json=?',(json.dumps(r,sort_keys=True),))
        with self.assertRaises(ValueError):s.schedule_row(self.con,'schedule-one')
    def test_boolean_config_pin_denied(self):
        self.apply([definition()]);pin=s.schedule_row(self.con,'schedule-one')[0]
        with self.assertRaises(PermissionError):s.nominate(self.con,'schedule-one',True,pin['schedule_sha256'],NOW+timedelta(seconds=60),environ=self.policy(definition()))
    def test_corrupted_schedule_fails_closed(self):
        self.apply([definition()])
        self.con.execute("UPDATE cognitive_autonomy_schedules SET receipt_json='{}'")
        with self.assertRaises(ValueError):s.schedule_row(self.con,"schedule-one")

    def test_failed_nomination_archive_preserves_due_slot(self):
        self.apply([definition()])
        before=s.schedule_row(self.con,"schedule-one")
        self.con.execute("CREATE TRIGGER reject_archive BEFORE INSERT ON cognitive_autonomy_nomination_history BEGIN SELECT RAISE(ABORT,'fixture'); END")
        with self.assertRaises(sqlite3.IntegrityError):self.nominate()
        self.assertEqual(s.schedule_row(self.con,"schedule-one"),before)
        self.assertTrue(self.con.in_transaction)

    def test_failed_registry_write_preserves_config(self):
        self.con.execute("CREATE TRIGGER reject_schedule BEFORE INSERT ON cognitive_autonomy_schedules BEGIN SELECT RAISE(ABORT,'fixture'); END")
        with self.assertRaises(sqlite3.IntegrityError):self.apply([definition()])
        self.assertEqual(s.config(self.con)["revision"],0)

    def test_corrupt_middle_nomination_blocks_current_head(self):
        self.apply([definition()])
        for sec in (60,120,180):
            self.nominate(now=NOW+timedelta(seconds=sec))
        raw=self.con.execute("SELECT receipt_json FROM cognitive_autonomy_nomination_history WHERE sequence=2").fetchone()[0]
        receipt=json.loads(raw);receipt["previous_nomination_sha256"]="0"*64
        receipt["nomination_sha256"]=digest({k:v for k,v in receipt.items() if k!="nomination_sha256"})
        self.con.execute("UPDATE cognitive_autonomy_nomination_history SET receipt_json=? WHERE sequence=2",(json.dumps(receipt),))
        with self.assertRaises(ValueError):s.schedule_row(self.con,"schedule-one")

    def test_middle_nomination_resealed_config_pin_denied(self):
        self.apply([definition()])
        for sec in (60,120):
            self.nominate(now=NOW+timedelta(seconds=sec))
        # Reseal the complete chain and head, leaving the original config intact.
        first,second=[json.loads(raw) for (raw,) in self.con.execute(
            "SELECT receipt_json FROM cognitive_autonomy_nomination_history ORDER BY sequence")]
        first["definition_sha256"]="0"*64
        first=s.seal({k:v for k,v in first.items() if k!="nomination_sha256"},"nomination_sha256")
        second["previous_nomination_sha256"]=first["nomination_sha256"]
        second=s.seal({k:v for k,v in second.items() if k!="nomination_sha256"},"nomination_sha256")
        head=json.loads(self.con.execute("SELECT receipt_json FROM cognitive_autonomy_schedules").fetchone()[0])
        head["last_nomination_sha256"]=second["nomination_sha256"]
        head=s.seal({k:v for k,v in head.items() if k!="schedule_sha256"},"schedule_sha256")
        for row in (first,second):
            self.con.execute("UPDATE cognitive_autonomy_nomination_history SET receipt_json=? WHERE sequence=?",(json.dumps(row),row["sequence"]))
        self.con.execute("UPDATE cognitive_autonomy_schedules SET receipt_json=?,last_nomination_json=?",(json.dumps(head),json.dumps(second)))
        with self.assertRaisesRegex(ValueError,"history_config_changed"):s.schedule_row(self.con,"schedule-one")
