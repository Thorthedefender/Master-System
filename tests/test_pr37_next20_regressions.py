"""PR37 next partial-repair batch: local safety and recovery regressions."""
import sqlite3
import unittest
from datetime import timedelta
from unittest.mock import patch
from types import SimpleNamespace
from services.fabric import msc_decision_idempotency as ops
from services.fabric import msc_planning_fairness as fair
from services.fabric import msc_selective_replanning as replan
from services.fabric import msc_effect_divergence as effect
from services.fabric import msc_autonomy_modes as modes
from tests import test_pr37_decision_idempotency as operation_fixture
from tests import test_pr37_planning_fairness as fairness_fixture
from tests import test_pr37_selective_replanning as graph_fixture
from tests import test_pr37_autonomy_modes as mode_fixture

class NextBatchTests(unittest.TestCase):
    def test_required_closure_must_include_prerequisites(self):
        old=graph_fixture.graph()
        for bad in (["b"],["a","a"],["missing"]):
            with self.assertRaises(ValueError):
                replan.compare(old,{**old,"required_closure":bad},global_change=False)

    def test_provider_cannot_return_unrequested_or_duplicate_targets(self):
        admitted={"entity_id":"target","freshness":{"current_evidence_eligible":True}}
        cycle={"goal":"goal","world_context":{"relevant_entities":[admitted]}}
        for rows in ([{"entity_id":"other"}],[admitted,admitted]):
            engine=SimpleNamespace(world=SimpleNamespace(targeted_entities=lambda targets:{"snapshot":{"revision":1},"entities":rows}))
            with patch.object(effect,"scope_allowed",return_value=True),patch.object(effect,"overlap",return_value=True):
                with self.assertRaises(ValueError):effect.native_observations(engine,cycle,{"target":"a"*64})

    def test_finalizer_corruption_rolls_back_local_effect(self):
        with sqlite3.connect(":memory:") as con:
            con.executescript("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY);CREATE TABLE native_effect(value TEXT);"+ops.DDL)
            con.execute("BEGIN IMMEDIATE")
            binding=operation_fixture.binding()
            def apply():
                con.execute("INSERT INTO native_effect VALUES('original')")
                return {"record":"original"}
            def reconcile(result):
                if con.execute("SELECT value FROM native_effect").fetchone()!= (result["record"],):
                    raise ValueError("backing effect changed")
            def corrupt(receipt):
                con.execute("UPDATE native_effect SET value='corrupt'")
            with self.assertRaises(ValueError):
                ops.atomic_local(con,binding,apply,reconcile,operation_fixture.NOW,finalize=corrupt)
            self.assertIsNone(ops.lookup(con,binding))
            self.assertEqual(con.execute("SELECT COUNT(*) FROM native_effect").fetchone()[0],0)

    def test_unrelated_corrupt_fairness_history_holds_new_project(self):
        with sqlite3.connect(":memory:") as con:
            con.executescript(fair.DDL);con.execute("BEGIN IMMEDIATE")
            fair.nominate(con,[fairness_fixture.row("old",1)],fairness_fixture.NOW)
            con.execute("UPDATE cognitive_fair_review_nominations SET receipt_json='null'")
            with self.assertRaises(ValueError):
                fair.nominate(con,[fairness_fixture.row("new",2,project="new")],fairness_fixture.NOW)

    def test_mode_policy_changes_inside_transition_roll_back(self):
        with sqlite3.connect(":memory:") as con:
            con.execute(modes.DDL);con.execute("BEGIN IMMEDIATE")
            g=mode_fixture.grant()
            with patch.object(modes,"policy",side_effect=[[g],[]]):
                with self.assertRaises(PermissionError):mode_fixture.change(con,g)
            self.assertEqual(modes.stored(con)["mode"],"OFF")
