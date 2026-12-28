import sqlite3
import tempfile
import unittest
from pathlib import Path
from services.system.msc_master_convergence import EXCLUSIONS,compare_isolated_boots

class ConvergenceExclusionTests(unittest.TestCase):
    def test_exclusion_policy_readonly_and_report_independent(self):
        with self.assertRaises(TypeError):EXCLUSIONS["settings"]=("all_rows",)
        with self.assertRaises(AttributeError):EXCLUSIONS["master_lifecycle"].append("stage")
        from test_pr37_runtime_convergence import RuntimeConvergenceTests
        fixture=RuntimeConvergenceTests()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            left,right=root/"left",root/"right"
            fixture.fixture(left);fixture.copy(left,right);fixture.boot(left);fixture.boot(right)
            report=compare_isolated_boots(left,right)
            self.assertTrue(report["equivalent"])
            report["excluded"]["master_lifecycle"].append("stage")
            report["excluded"]["settings"]=["all_rows"]
            with sqlite3.connect(right/"master.db") as db:
                db.execute("UPDATE settings SET value='fixture drift'")
            actual=compare_isolated_boots(left,right)
            self.assertFalse(actual["equivalent"])
            self.assertIn("settings",actual["differences"])
            self.assertEqual(actual["excluded"]["master_lifecycle"],["generation"])
