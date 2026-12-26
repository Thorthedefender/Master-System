import sqlite3
import unittest
from datetime import timedelta
from services.fabric import msc_autonomy_runs as r
from services.fabric.msc_goal_normalization import digest
from tests.test_pr37_autonomy_runs import RunTests,NOW,LIMIT,ENV

class ActiveRunTests(unittest.TestCase):
    setUp=RunTests.setUp
    open=RunTests.open
    def other(self,goal=None,scope=None):
        self.con.execute("INSERT INTO cognitive_cycles VALUES('other')")
        cycle={**self.c,"cycle_id":"other","goal":goal or self.c["goal"]}
        self.pin["revision_sha256"]=digest("other-revision")
        self.pin["objective_sha256"]=digest(cycle["goal"])
        if scope is not None:self.pin["scope_sha256"]=digest(scope)
        admission={**self.a,"cycle_id":"other","revision_sha256":self.pin["revision_sha256"],"scope_sha256":self.pin["scope_sha256"]}
        admission["admission_sha256"]=digest({k:v for k,v in admission.items() if k!="admission_sha256"})
        return cycle,admission
    def open_other(self,c,a,now=NOW):
        return r.open_run(self.con,"other-run",c,a,LIMIT,now+timedelta(seconds=5),now,environ=ENV)
    def test_equivalent_cross_cycle_is_denied_before_budget(self):
        self.open();c,a=self.other()
        with self.assertRaises(PermissionError):self.open_other(c,a)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_autonomy_budgets").fetchone()[0],1)
    def test_distinct_objective_can_open(self):
        self.open();c,a=self.other(goal="different objective")
        self.assertEqual(self.open_other(c,a)["run"]["run_id"],"other-run")
    def test_distinct_scope_can_open(self):
        self.open();c,a=self.other(scope="other-scope")
        self.assertEqual(self.open_other(c,a)["run"]["run_id"],"other-run")
    def test_expiry_does_not_implicitly_release_active_key(self):
        self.open();c,a=self.other()
        with self.assertRaises(PermissionError):self.open_other(c,a,NOW+timedelta(seconds=10))
    def test_explicit_terminal_releases_active_key(self):
        self.open();r.close(self.con,"run","cancelled",NOW);c,a=self.other()
        self.assertEqual(self.open_other(c,a)["run"]["run_id"],"other-run")
        self.assertIsNotNone(r.load(self.con,"run")[2])
    def test_restart_peer_cannot_open_duplicate(self):
        self.open();c,a=self.other();self.con.commit()
        with sqlite3.connect(self.path) as peer:
            peer.execute("BEGIN IMMEDIATE")
            with self.assertRaises(PermissionError):
                r.open_run(peer,"other-run",c,a,LIMIT,NOW+timedelta(seconds=5),NOW,environ=ENV)
    def test_material_revision_change_distinguishes_key(self):
        first=r.binding(self.c,self.a)["active_key_sha256"]
        self.pin["constraints_sha256"]=digest("changed")
        self.assertNotEqual(r.binding(self.c,self.a)["active_key_sha256"],first)
    def test_mode_change_does_not_reset_key(self):
        first=r.binding(self.c,self.a)["active_key_sha256"]
        self.a["mode_revision"]=2
        self.a["admission_sha256"]=digest({k:v for k,v in self.a.items() if k!="admission_sha256"})
        self.assertEqual(r.binding(self.c,self.a)["active_key_sha256"],first)

    def test_inconsistent_active_key_rolls_back_open_and_budget(self):
        from unittest.mock import patch
        binding=r.binding(self.c,self.a)
        self.assertEqual(binding["active_key_sha256"],r.active_key(binding,binding["active_revision_material"]))
        binding["active_key_sha256"]="0"*64
        with patch.object(r,"binding",return_value=binding):
            with self.assertRaisesRegex(ValueError,"active_run_key_invalid"):self.open()
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_autonomy_runs").fetchone()[0],0)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM cognitive_autonomy_budgets").fetchone()[0],0)
