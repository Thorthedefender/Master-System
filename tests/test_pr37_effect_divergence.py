import unittest
import sqlite3
from datetime import datetime,timezone
from unittest.mock import patch
from services.fabric.msc_effect_divergence import DDL,SCHEMA,parse,compare,inspect

H="a"*64
J="b"*64
NOW=datetime(2026,1,1,tzinfo=timezone.utc)
def fixture():
    graph={"declared":True,"steps":[{"id":"a"}]}
    o={"plan_targets":{"schema":"MSC-DECISION-SCOPE-1.0","maximum_records":1,"steps":[{"step_id":"a","entity_ids":["one"]}]},
       "plan_expected_effects":{"schema":SCHEMA,"steps":[{"step_id":"a","targets":[{"entity_id":"one","expected_projection_sha256":H}]}]}}
    return graph,o
class DivergenceTests(unittest.TestCase):
    def test_exact_match_not_effect_verification(self):
        r=compare({"one":H},{"one":H})
        self.assertEqual(r["status"],"matched_projection_only")
        self.assertFalse(r["postcondition_verified"])
        self.assertTrue(r["review_hold"])
    def test_unexpected_projection(self):
        self.assertEqual(compare({"one":H},{"one":J})["status"],"diverged")
    def test_missing_projection_unknown(self):
        self.assertEqual(compare({"one":H},{})["status"],"unknown")
    def test_foreign_or_invalid_projection_denied(self):
        for observed in ({'other':H},{'one':'invalid'},{'one':None}):
            with self.assertRaises(ValueError):compare({'one':H},observed)
    def test_no_target_substitution(self):
        g,o=fixture();o["plan_expected_effects"]["steps"][0]["targets"][0]["entity_id"]="other"
        with self.assertRaises(ValueError):parse(o,g)
    def test_bad_hash_rejected(self):
        g,o=fixture();o["plan_expected_effects"]["steps"][0]["targets"][0]["expected_projection_sha256"]="guess"
        with self.assertRaises(ValueError):parse(o,g)
    def test_duplicate_target_rejected(self):
        g,o=fixture();o["plan_expected_effects"]["steps"][0]["targets"]*=2
        with self.assertRaises(ValueError):parse(o,g)
    def test_durable_divergence_reports_uncertainty_once_per_observation(self):
        g,o=fixture();c={"cycle_id":"c","observations":o,"evidence":{"plan_graph":g}}
        rev={"scope_admitted":True,"revision_sha256":"r"}
        review={"cycle_id":"c","revision_sha256":"r","operator_review_attested":True,"execution_approval":False,"receipt_sha256":"review"}
        with sqlite3.connect(":memory:") as con:
            con.execute("CREATE TABLE cognitive_plan_checkpoints(cycle_id TEXT,step_id TEXT,PRIMARY KEY(cycle_id,step_id))")
            con.execute(DDL);con.execute('BEGIN IMMEDIATE')
            with patch("services.fabric.msc_effect_divergence.verify_cycle_plan_revision",return_value=rev),patch("services.fabric.msc_effect_divergence.load",return_value=[{"step_id":"a","revision_sha256":"r","checkpoint_sha256":"base"}]),patch("services.fabric.msc_effect_divergence.native_observations",return_value=({"one":J},2)),patch("services.fabric.msc_effect_divergence.initialize"),patch("services.fabric.msc_effect_divergence.report_uncertain") as hold:
                a=inspect(con,None,c,"a",review,NOW);b=inspect(con,None,c,"a",review,NOW)
                self.assertEqual(a,b)
                self.assertEqual(con.execute("SELECT COUNT(*) FROM cognitive_effect_divergences").fetchone()[0],1)
                self.assertEqual(hold.call_count,2)
                self.assertFalse(a["automatic_progression_allowed"])
                hold.side_effect=ValueError('checkpoint write failed')
                with patch('services.fabric.msc_effect_divergence.native_observations',return_value=({},3)):
                    with self.assertRaises(ValueError):inspect(con,None,c,'a',review,NOW)
                self.assertEqual(con.execute('SELECT COUNT(*) FROM cognitive_effect_divergences').fetchone()[0],1)
    def test_inspection_requires_transaction(self):
        with sqlite3.connect(':memory:') as con:
            with self.assertRaises(RuntimeError):inspect(con,None,{},'a',{},NOW)

    def test_exact_target_snapshot_not_limited_by_salience(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from services.fabric.msc_world_model import WorldModelStore
        with TemporaryDirectory() as folder:
            world=WorldModelStore(Path(folder)/"world.sqlite")
            world.observe(kind="sensor",name="Target",entity_id="target",state={"ready":True},salience=0.1)
            world.observe(kind="sensor",name="Other",entity_id="other",state={"ready":True},salience=0.9)
            self.assertNotEqual(world.state(limit=1)["entities"][0]["entity_id"],"target")
            with sqlite3.connect(world.db_path) as con:before=list(con.iterdump())
            result=world.targeted_entities(["target","missing"])
            self.assertEqual([r["entity_id"] for r in result["entities"]],["target"])
            self.assertIn("freshness",result["entities"][0])
            self.assertIn("temporal",result["entities"][0])
            with sqlite3.connect(world.db_path) as con:self.assertEqual(before,list(con.iterdump()))

    def test_invalidated_source_records_unknown_without_native_read(self):
        from services.fabric.msc_effect_divergence import verify_observation
        from services.fabric.msc_goal_normalization import digest
        g,o=fixture();c={"cycle_id":"c","observations":o,"evidence":{"plan_graph":g}}
        rev={"scope_admitted":True,"revision_sha256":"r"}
        base={"step_id":"a","revision_sha256":"r","checkpoint_sha256":"base"}
        review={"cycle_id":"c","revision_sha256":"r","operator_review_attested":True,"execution_approval":False,"receipt_sha256":"review"}
        with sqlite3.connect(":memory:") as con:
            con.execute("CREATE TABLE cognitive_plan_checkpoints(cycle_id TEXT,step_id TEXT,PRIMARY KEY(cycle_id,step_id))")
            con.execute(DDL);con.execute("BEGIN IMMEDIATE")
            with patch("services.fabric.msc_effect_divergence.verify_cycle_plan_revision",return_value=rev),patch("services.fabric.msc_effect_divergence.load",return_value=[base]),patch("services.fabric.msc_effect_divergence.native_observations") as read,patch("services.fabric.msc_effect_divergence.initialize"),patch("services.fabric.msc_effect_divergence.report_uncertain") as hold:
                r=inspect(con,None,c,"a",review,NOW,source_current=False)
                read.assert_not_called();hold.assert_called_once()
                self.assertEqual(r["status"],"unknown")
                self.assertFalse(r["source_revalidation_passed"])
                self.assertIsNone(r["world_revision"])
                self.assertEqual(verify_observation(c,base,r),r)
                changed={**r,"status":"matched_projection_only"}
                changed["observation_sha256"]=digest({k:v for k,v in changed.items() if k!="observation_sha256"})
                with self.assertRaises(ValueError):verify_observation(c,base,changed)
