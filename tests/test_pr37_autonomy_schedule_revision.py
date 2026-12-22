import sqlite3
import unittest
from datetime import timedelta
from services.fabric import msc_autonomy_scheduler as s
from tests.test_pr37_autonomy_scheduler import SchedulerTests,definition,NOW

class ScheduleRevisionTests(unittest.TestCase):
    setUp=SchedulerTests.setUp
    policy=SchedulerTests.policy
    apply=SchedulerTests.apply
    nominate=SchedulerTests.nominate
    def test_revision_preserves_nomination_and_original_expiry(self):
        self.apply([definition()]);first=self.nominate()
        revised=definition(interval_seconds=120)
        self.apply([revised],1,NOW+timedelta(seconds=61))
        self.assertEqual(s.historical_nomination(self.con,"schedule-one",1),first)
        pin=s.schedule_row(self.con,"schedule-one")[0]
        second=self.nominate(pin,now=NOW+timedelta(seconds=181),environ=self.policy(revised))
        self.assertEqual(second["config_revision"],2)
        self.assertEqual(second["previous_nomination_sha256"],first["nomination_sha256"])
        self.assertEqual(s.historical_nomination(self.con,"schedule-one",1),first)
        self.assertEqual(s.historical_nomination(self.con,"schedule-one",2),second)
    def test_disable_and_reenable_preserves_history(self):
        self.apply([definition()]);first=self.nominate()
        self.apply([],1,NOW+timedelta(seconds=61))
        self.apply([definition()],2,NOW+timedelta(seconds=62))
        self.assertEqual(s.historical_nomination(self.con,"schedule-one",1),first)
        self.assertEqual(s.schedule_row(self.con,"schedule-one")[0]["nomination_count"],1)
    def test_old_revision_pin_denied(self):
        self.apply([definition()]);pin=s.schedule_row(self.con,"schedule-one")[0]
        self.apply([definition(interval_seconds=120)],1,NOW+timedelta(seconds=1))
        with self.assertRaises(PermissionError):self.nominate(pin)
    def test_deleted_history_fails_closed(self):
        self.apply([definition()]);self.nominate()
        self.con.execute("DELETE FROM cognitive_autonomy_nomination_history")
        with self.assertRaises(ValueError):s.schedule_row(self.con,"schedule-one")
    def test_restart_preserves_history(self):
        self.apply([definition()]);first=self.nominate();self.con.commit()
        with sqlite3.connect(self.path) as peer:
            self.assertEqual(s.historical_nomination(peer,"schedule-one",1),first)
    def test_config_clock_regression_denied(self):
        self.apply([definition()])
        with self.assertRaises(PermissionError):self.apply([definition(interval_seconds=120)],1,NOW-timedelta(seconds=1))
    def test_legacy_head_is_archived_without_rewriting(self):
        import json
        self.apply([definition()]);first=self.nominate()
        head=s.schedule_row(self.con,"schedule-one")[0]
        legacy=s.seal({k:v for k,v in first.items() if k not in ("nomination_sha256","config_sha256","definition_sha256","expires_at","previous_nomination_sha256","missed_run_policy","lag_microseconds","elapsed_full_intervals","due_slot_count","skipped_slot_count","nomination_disposition","catch_up_count","automatic_replay")},"nomination_sha256")
        head=s.seal({**{k:v for k,v in head.items() if k not in ("schedule_sha256","history_start_sequence")},"last_nomination_sha256":legacy["nomination_sha256"]},"schedule_sha256")
        self.con.execute("DELETE FROM cognitive_autonomy_nomination_history")
        self.con.execute("UPDATE cognitive_autonomy_schedules SET receipt_json=?,last_nomination_json=?",(json.dumps(head,sort_keys=True),json.dumps(legacy,sort_keys=True)))
        self.apply([definition(interval_seconds=120)],1,NOW+timedelta(seconds=61))
        self.assertEqual(s.historical_nomination(self.con,"schedule-one",1),legacy)
    def test_resealed_old_nomination_rejected_by_successor(self):
        import json
        self.apply([definition()]);first=self.nominate()
        self.nominate(now=NOW+timedelta(seconds=120))
        forged=s.seal({**{k:v for k,v in first.items() if k!="nomination_sha256"},"mode_sha256":"changed"},"nomination_sha256")
        self.con.execute("UPDATE cognitive_autonomy_nomination_history SET receipt_json=? WHERE sequence=1",(json.dumps(forged,sort_keys=True),))
        with self.assertRaises(ValueError):s.historical_nomination(self.con,"schedule-one",1)

    def test_direct_read_rejects_resealed_disabled_tombstone(self):
        import json
        self.apply([definition()]);self.apply([],1,NOW+timedelta(seconds=1))
        head=s.schedule_row(self.con,"schedule-one")[0]
        head["definition"]["interval_seconds"]=120
        forged=s.seal({k:v for k,v in head.items() if k!="schedule_sha256"},"schedule_sha256")
        self.con.execute("UPDATE cognitive_autonomy_schedules SET receipt_json=?",(json.dumps(forged,sort_keys=True),))
        with self.assertRaisesRegex(ValueError,"tombstone_binding_invalid"):
            s.schedule_row(self.con,"schedule-one")

    def test_direct_read_rejects_shortened_retained_nomination_deadline(self):
        import json
        self.apply([definition()]);first=self.nominate()
        head=s.schedule_row(self.con,"schedule-one")[0]
        head["next_due"]=s.stamp(NOW+timedelta(seconds=61))
        forged=s.seal({k:v for k,v in head.items() if k!="schedule_sha256"},"schedule_sha256")
        self.con.execute("UPDATE cognitive_autonomy_schedules SET next_due=?,receipt_json=?",(head["next_due"],json.dumps(forged,sort_keys=True)))
        with self.assertRaisesRegex(ValueError,"nomination_binding_invalid"):
            s.schedule_row(self.con,"schedule-one")
