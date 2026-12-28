import json
import sqlite3
import unittest
from datetime import timedelta
from services.fabric import msc_autonomy_scheduler as s
from services.fabric import msc_autonomy_cadence as c
from services.fabric import msc_autonomy_modes as m
from tests.test_pr37_autonomy_modes import NOW
from tests.test_pr37_autonomy_scheduler import definition

class CadenceTests(unittest.TestCase):
    def setUp(self):
        self.con=sqlite3.connect(":memory:");self.addCleanup(self.con.close)
        self.con.executescript(m.DDL+s.DDL);self.con.execute("BEGIN IMMEDIATE")
    def env(self,*rows):return {s.ENV:json.dumps(list(rows))}
    def preview(self,*rows):return s.preview(self.con,environ=self.env(*rows))
    def apply(self,*rows,rev=0,now=NOW):
        e=self.env(*rows);p=s.preview(self.con,environ=e)
        return s.reconcile(self.con,rev,now,environ=e,expected_preview_sha256=p["preview_sha256"])
    def test_invalid_cadence_no_mutation(self):
        for seconds in (0,-1,59,86401,True,60.0,"60"):
            with self.assertRaises(PermissionError):self.preview(definition(interval_seconds=seconds))
        self.assertEqual(s.config(self.con)["revision"],0)
    def test_proposal_minimum(self):
        with self.assertRaises(PermissionError):self.preview(definition(action="propose_candidate_review",interval_seconds=299))
        self.assertEqual(self.preview(definition(action="propose_candidate_review",interval_seconds=300))["cadence"]["enabled_count"],1)
    def test_combined_rate_conflict(self):
        rows=[definition(),definition(schedule_id="two",owner="two",action="inspect_feature_matrix"),
            definition(schedule_id="three",owner="three",action="inspect_component_contracts"),
            definition(schedule_id="four",owner="four",action="propose_candidate_review",interval_seconds=300)]
        with self.assertRaises(PermissionError):self.preview(*rows)
    def test_owner_rate_conflict(self):
        rows=[definition(),definition(schedule_id="two",action="inspect_feature_matrix"),
            definition(schedule_id="three",action="inspect_component_contracts")]
        with self.assertRaises(PermissionError):self.preview(*rows)
    def test_preview_read_only_and_exact_apply(self):
        p=self.preview(definition())
        self.assertEqual(p["changes"][0]["change"],"add")
        self.assertEqual(s.config(self.con)["revision"],0)
        r=self.apply(definition())
        self.assertEqual(r["revision"],1)
    def test_stale_preview_denied(self):
        p=self.preview(definition())
        self.apply(definition())
        with self.assertRaises(PermissionError):
            s.reconcile(self.con,1,NOW,environ=self.env(definition(interval_seconds=120)),expected_preview_sha256=p["preview_sha256"])
        self.assertEqual(s.config(self.con)["revision"],1)
    def test_unrelated_change_keeps_due_slot(self):
        self.apply(definition())
        before=s.schedule_row(self.con,"schedule-one")[0]["next_due"]
        other=definition(schedule_id="two",action="inspect_feature_matrix")
        self.apply(definition(),other,rev=1,now=NOW+timedelta(seconds=20))
        self.assertEqual(s.schedule_row(self.con,"schedule-one")[0]["next_due"],before)
    def test_interval_reduction_does_not_accelerate_existing_due(self):
        self.apply(definition(interval_seconds=120))
        before=s.schedule_row(self.con,"schedule-one")[0]["next_due"]
        self.apply(definition(interval_seconds=60),rev=1,now=NOW+timedelta(seconds=10))
        self.assertEqual(s.schedule_row(self.con,"schedule-one")[0]["next_due"],before)
    def test_removed_schedule_preview_disabled(self):
        self.apply(definition())
        self.assertEqual(self.preview()["changes"][0]["change"],"remove_disable")
    def test_disabled_invalid_still_denied(self):
        with self.assertRaises(PermissionError):self.preview(definition(enabled=False,interval_seconds=0))
