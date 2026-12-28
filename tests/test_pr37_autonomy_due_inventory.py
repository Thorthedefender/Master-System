import json
import sqlite3
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from services.fabric import msc_autonomy_due_inventory as d
from services.fabric import msc_autonomy_scheduler as s
from services.fabric import msc_autonomy_modes as m
from tests.test_pr37_autonomy_modes import NOW,grant,change,env
from tests.test_pr37_autonomy_scheduler import definition

class DueInventoryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"due.sqlite3";self.con=sqlite3.connect(self.path);self.addCleanup(self.con.close)
        self.con.executescript(m.DDL+s.DDL+d.DDL);self.con.execute("BEGIN IMMEDIATE")
        self.g=grant(mode="OBSERVE");change(self.con,self.g)
        self.rows=[definition(schedule_id="a"),definition(schedule_id="b",action="inspect_feature_matrix")]
        self.e={**env(self.g),s.ENV:json.dumps(self.rows)}
        s.reconcile(self.con,0,NOW,environ=self.e)
        self.now=NOW+timedelta(seconds=60)
    def page(self,rev,now=None,limit=1):
        return d.page(self.con,rev,now or self.now,limit=limit,environ=self.e)
    def test_keyset_equal_due_times(self):
        p=self.page(0);q=self.page(1)
        self.assertEqual([p["items"][0]["schedule_id"],q["items"][0]["schedule_id"]],["a","b"])
        self.assertFalse(p["checkpoint"]["complete"]);self.assertTrue(q["checkpoint"]["complete"])
    def test_restart_preserves_cursor(self):
        self.page(0);self.con.commit()
        with sqlite3.connect(self.path) as other:
            other.execute("BEGIN IMMEDIATE")
            q=d.page(other,1,self.now,limit=1,environ=self.e)
            self.assertEqual(q["items"][0]["schedule_id"],"b")
    def test_next_sweep_revisits_unconsumed_row(self):
        self.page(0);self.page(1)
        q=self.page(2)
        self.assertEqual(q["checkpoint"]["sweep"],2)
        self.assertEqual(q["items"][0]["schedule_id"],"a")
    def test_config_edit_restarts_sweep_and_new_row_seen(self):
        self.page(0)
        self.rows.append(definition(schedule_id="c",owner="other",action="inspect_component_contracts"))
        self.e={**env(self.g),s.ENV:json.dumps(self.rows)}
        s.reconcile(self.con,1,self.now,environ=self.e)
        q=self.page(1,self.now+timedelta(seconds=60),limit=8)
        self.assertEqual(q["checkpoint"]["sweep"],2)
        self.assertEqual({x["schedule_id"] for x in q["items"]},{"a","b","c"})
    def test_stale_revision_and_invalid_limit(self):
        self.page(0)
        with self.assertRaises(PermissionError):self.page(0)
        with self.assertRaises(ValueError):self.page(1,limit=9)
    def test_disabled_row_not_returned(self):
        self.rows[0]["enabled"]=False
        self.e={**env(self.g),s.ENV:json.dumps(self.rows)}
        s.reconcile(self.con,1,NOW,environ=self.e)
        q=self.page(0,limit=8)
        self.assertEqual([r["schedule_id"] for r in q["items"]],["b"])
    def test_revoked_mode_denied(self):
        self.e={s.ENV:json.dumps(self.rows)}
        with self.assertRaises(PermissionError):self.page(0)
    def test_corrupt_cursor_fails_closed(self):
        self.page(0);self.con.execute("UPDATE cognitive_autonomy_due_checkpoint SET receipt_json='{}'")
        with self.assertRaises(ValueError):self.page(1)
    def test_inventory_does_not_consume_slot(self):
        before=s.schedule_row(self.con,"a")[0]
        self.page(0)
        self.assertEqual(s.schedule_row(self.con,"a")[0],before)
