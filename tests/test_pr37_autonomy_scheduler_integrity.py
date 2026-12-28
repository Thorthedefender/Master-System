"""PR37-155 regressions for independent scheduler cadence evidence."""
import json
import unittest
from datetime import timedelta
from services.fabric import msc_autonomy_scheduler as s
from tests import test_pr37_autonomy_scheduler as fixtures
definition=fixtures.definition
NOW=fixtures.NOW

class SchedulerIntegrityTests(unittest.TestCase):
    setUp=fixtures.SchedulerTests.setUp
    policy=fixtures.SchedulerTests.policy
    apply=fixtures.SchedulerTests.apply
    nominate=fixtures.SchedulerTests.nominate

    def reseal_head(self,**updates):
        raw=self.con.execute("SELECT receipt_json FROM cognitive_autonomy_schedules WHERE schedule_id='schedule-one'").fetchone()[0]
        head=json.loads(raw)
        head.update(updates)
        head=s.seal({k:v for k,v in head.items() if k!="schedule_sha256"},"schedule_sha256")
        self.con.execute("UPDATE cognitive_autonomy_schedules SET receipt_json=?,next_due=? WHERE schedule_id='schedule-one'",
            (json.dumps(head,sort_keys=True),head["next_due"]))
        return head

    def test_initial_resealed_early_due_rejected_before_nomination(self):
        self.apply([definition()])
        head=self.reseal_head(next_due=s.stamp(NOW+timedelta(seconds=1)))
        with self.assertRaises(ValueError):
            self.nominate(pin=head,now=NOW+timedelta(seconds=1))
        self.assertEqual(self.con.execute("SELECT count(*) FROM cognitive_autonomy_nomination_history").fetchone()[0],0)

    def test_initial_resealed_late_due_rejected(self):
        self.apply([definition()])
        self.reseal_head(next_due=s.stamp(NOW+timedelta(days=1)))
        with self.assertRaises(ValueError):s.schedule_row(self.con,"schedule-one")

    def test_resealed_changed_at_rejected(self):
        self.apply([definition()])
        self.reseal_head(changed_at=s.stamp(NOW-timedelta(seconds=1)))
        with self.assertRaises(ValueError):s.schedule_row(self.con,"schedule-one")

    def test_updated_schedule_cannot_shorten_due(self):
        self.apply([definition()])
        revised=definition(interval_seconds=120)
        self.apply([revised],1,NOW+timedelta(seconds=1))
        head=self.reseal_head(next_due=s.stamp(NOW+timedelta(seconds=60)))
        with self.assertRaises(ValueError):
            self.nominate(pin=head,now=NOW+timedelta(seconds=60),environ=self.policy(revised))

    def test_resealed_future_delay_after_nomination_is_rejected(self):
        self.apply([definition()]);self.nominate()
        self.reseal_head(next_due=s.stamp(NOW+timedelta(hours=1)))
        with self.assertRaises(ValueError):s.schedule_row(self.con,"schedule-one")

    def test_resealed_full_nomination_with_early_due_rejected(self):
        self.apply([definition()]);nomination=self.nominate()
        due=s.stamp(NOW+timedelta(seconds=1))
        changed={**nomination,"due_at":due,**s.missed_runs.assess(definition(),due,NOW+timedelta(seconds=60))}
        changed=s.seal({k:v for k,v in changed.items() if k!="nomination_sha256"},"nomination_sha256")
        self.con.execute("UPDATE cognitive_autonomy_nomination_history SET receipt_json=?",(json.dumps(changed,sort_keys=True),))
        self.con.execute("UPDATE cognitive_autonomy_schedules SET last_nomination_json=?",(json.dumps(changed,sort_keys=True),))
        self.reseal_head(last_nomination_sha256=changed["nomination_sha256"])
        with self.assertRaises(ValueError):s.schedule_row(self.con,"schedule-one")

    def test_resealed_config_history_does_not_anchor_current_head(self):
        self.apply([definition()]);self.apply([definition(interval_seconds=120)],1,NOW+timedelta(seconds=1))
        config=s.config(self.con)
        broken=s.seal({**{k:v for k,v in config.items() if k!="config_sha256"},"previous_sha256":"0"*64},"config_sha256")
        self.con.execute("UPDATE cognitive_autonomy_schedule_config SET receipt_json=? WHERE revision=2",(json.dumps(broken,sort_keys=True),))
        self.reseal_head(config_sha256=broken["config_sha256"])
        with self.assertRaises(ValueError):s.schedule_row(self.con,"schedule-one")

    def test_legacy_config_unchanged_definition_extension_remains_readable(self):
        # Original 155 config receipts (before the 156 impact preview) always
        # extended due on reconcile, even when another definition alone changed.
        first=self.apply([definition()])
        extra=definition(schedule_id="second",action="inspect_feature_matrix",interval_seconds=120)
        second=self.apply([definition(),extra],1,NOW+timedelta(seconds=10))
        old1=s.seal({k:v for k,v in first.items() if k not in ("impact_preview_sha256","config_sha256")},"config_sha256")
        old2=s.seal({**{k:v for k,v in second.items() if k not in ("impact_preview_sha256","config_sha256")},
                     "previous_sha256":old1["config_sha256"]},"config_sha256")
        for row in (old1,old2):
            self.con.execute("UPDATE cognitive_autonomy_schedule_config SET receipt_json=? WHERE revision=?",
                             (json.dumps(row,sort_keys=True),row["revision"]))
        due=s.stamp(NOW+timedelta(seconds=70))
        head=self.reseal_head(config_sha256=old2["config_sha256"],next_due=due)
        self.assertEqual(s.schedule_row(self.con,"schedule-one")[0],head)

    def test_legacy_truncated_nomination_history_retains_future_cadence(self):
        self.apply([definition()]);self.nominate();second=self.nominate(now=NOW+timedelta(seconds=120))
        # Legacy stores kept only the last nomination, with no config pin or history floor.
        original={"schema","schedule_id","owner","job_key","sequence","config_revision","schedule_sha256",
                  "due_at","nominated_at","mode_sha256","worker_claimed","dispatch_performed","execution_allowed","grants_authority"}
        legacy=s.seal({k:v for k,v in second.items() if k in original},"nomination_sha256")
        raw=self.con.execute("SELECT receipt_json FROM cognitive_autonomy_schedules WHERE schedule_id='schedule-one'").fetchone()[0]
        head=json.loads(raw);head.pop("history_start_sequence")
        head["last_nomination_sha256"]=legacy["nomination_sha256"]
        head=s.seal({k:v for k,v in head.items() if k!="schedule_sha256"},"schedule_sha256")
        self.con.execute("DELETE FROM cognitive_autonomy_nomination_history")
        self.con.execute("UPDATE cognitive_autonomy_schedules SET receipt_json=?,last_nomination_json=?",
                         (json.dumps(head,sort_keys=True),json.dumps(legacy,sort_keys=True)))
        self.assertEqual(s.schedule_row(self.con,"schedule-one"),(head,legacy))
        nominal=self.nominate(now=NOW+timedelta(seconds=180))
        self.assertEqual(nominal["sequence"],3)
        self.assertEqual(s.historical_nomination(self.con,"schedule-one",2),legacy)
        self.assertEqual(s.historical_nomination(self.con,"schedule-one",3),nominal)

    def test_invalid_oversized_last_receipt_is_not_absent(self):
        self.apply([definition()]);self.nominate()
        self.con.execute("UPDATE cognitive_autonomy_schedules SET last_nomination_json=?",(" "*131073,))
        with self.assertRaises(ValueError):s.schedule_row(self.con,"schedule-one")

    def test_same_clock_later_config_change_preserves_original_nomination(self):
        self.apply([definition()]);first=self.nominate()
        revised=definition(interval_seconds=120)
        self.apply([revised],1,NOW+timedelta(seconds=60))
        head,_=s.schedule_row(self.con,"schedule-one")
        self.assertEqual(head["next_due"],s.stamp(NOW+timedelta(seconds=180)))
        self.assertEqual(s.historical_nomination(self.con,"schedule-one",1),first)
        self.assertEqual(self.nominate(now=NOW+timedelta(seconds=180),environ=self.policy(revised))["sequence"],2)

    def test_direct_read_rejects_replayed_old_registry_revision(self):
        self.apply([definition()])
        old=self.con.execute("SELECT config_revision,next_due,receipt_json FROM cognitive_autonomy_schedules").fetchone()
        self.apply([definition(interval_seconds=120)],1,NOW+timedelta(seconds=1))
        self.con.execute("UPDATE cognitive_autonomy_schedules SET config_revision=?,next_due=?,receipt_json=?",old)
        with self.assertRaises(ValueError):s.schedule_row(self.con,"schedule-one")

    def test_equivalent_noncanonical_due_text_cannot_hide_indexed_slot(self):
        from datetime import timezone
        self.apply([definition()])
        equivalent=(NOW+timedelta(seconds=60)).astimezone(timezone(timedelta(hours=1))).isoformat(timespec="microseconds")
        self.reseal_head(next_due=equivalent)
        with self.assertRaises(ValueError):s.schedule_row(self.con,"schedule-one")
