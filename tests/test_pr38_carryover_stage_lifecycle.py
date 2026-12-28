import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from services.fabric.msc_cognitive_lifecycle import DDL,STAGES,StageJournal,read_receipts,require_stage_binding

class StageBindingTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"fixture.db"
        with closing(self.connect()) as c:c.executescript(DDL)
    def connect(self):
        return sqlite3.connect(self.path)
    def report(self,run):
        with closing(self.connect()) as c:return read_receipts(c,run)
    def test_core_without_original_binding_never_completes(self):
        j=StageJournal(self.connect,"fixture-unbound","core")
        for stage in STAGES[:3]:j.advance(stage)
        with self.assertRaises(ValueError):j.advance("disposition","cycle")
        self.assertEqual(self.report("fixture-unbound")["core"]["status"],"incomplete")
    def test_exact_core_and_executive_complete_without_final_certification(self):
        for lane in ("core","executive"):
            j=StageJournal(self.connect,"fixture",lane)
            for i,stage in enumerate(STAGES):
                receipt=j.advance(stage,None if lane=="executive" and i==0 else "cycle")
            self.assertEqual(receipt["status"],"candidate_complete")
            self.assertFalse(receipt["final_conclusion_verified"])
            with closing(self.connect()) as c:require_stage_binding(c,"fixture","cycle",lane)
        report=self.report("fixture")
        self.assertTrue(all(x["status"]=="candidate_complete" for x in report.values()))
        self.assertTrue(all(not x["automatic_resume_allowed"] for x in report.values()))
    def test_historical_unbound_full_stage_rows_held(self):
        with closing(self.connect()) as c,c:
            for i,stage in enumerate(STAGES):
                c.execute("INSERT INTO cognitive_stage_receipts VALUES(?,?,?,?,?,?)",
                          ("historical","core",i,stage,None,"fixture"))
        self.assertEqual(self.report("historical")["core"]["stage"],"invalid_receipts")
        self.assertEqual(self.report("historical")["core"]["status"],"incomplete")
    def test_failed_stage_survives_reopen_never_resumes(self):
        j=StageJournal(self.connect,"interrupted","core")
        j.advance("context","cycle");j.advance("inference","cycle");j.fail()
        self.assertEqual(self.report("interrupted")["core"]["status"],"incomplete")
        with self.assertRaises(ValueError):j.advance("verification","cycle")
    def test_disposition_rollback_remains_incomplete(self):
        j=StageJournal(self.connect,"fixture-rollback","core")
        for stage in STAGES[:3]:j.advance(stage,"cycle")
        with self.assertRaises(RuntimeError):
            with closing(self.connect()) as c,c:
                c.execute("BEGIN IMMEDIATE")
                j.advance("disposition","cycle",con=c)
                raise RuntimeError("synthetic interruption")
        self.assertEqual(self.report("fixture-rollback")["core"]["status"],"incomplete")
