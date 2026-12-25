import shutil
import tempfile
import unittest
from pathlib import Path
from ops.maintenance.msc_pr37_scope_check import check

ROOT=Path(__file__).resolve().parents[1]


class LocalScopeCheckerTests(unittest.TestCase):
    def test_current_contiguous_scope_and_stale_frontier(self):
        # Derive the current reviewed frontier from the canonical ledger,
        # so future legitimate submitted transactions remain testable.
        report=check(ROOT,1)
        frontier=report["status_counts"].get("IMPLEMENTED_VALIDATION_PENDING",0)+report["status_counts"].get("PARTIAL_VALIDATION_PENDING",0)
        self.assertGreater(frontier,1)
        actual=check(ROOT,frontier)
        self.assertTrue(actual["valid"],actual)
        self.assertEqual(actual["ledger_rows"],500)
        self.assertFalse(actual["formal_acceptance_certified"])
        self.assertFalse(actual["actions_triggered"])
        self.assertFalse(check(ROOT,frontier-1)["valid"])
    def test_duplicate_and_workstream_mismatch_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            destination=root/"docs/planning/pr37"
            shutil.copytree(ROOT/"docs/planning/pr37",destination)
            ledger=destination/"README.md";raw=ledger.read_text()
            row=next(line for line in raw.splitlines() if line.startswith("| PR37-141 |"))
            ledger.write_text(raw+"\n"+row+"\n")
            report=check(root,184)
            self.assertFalse(report["valid"]);self.assertEqual(report["duplicates"],[141])
            ledger.write_text(raw)
            detail=next(destination.glob("workstream-01-*.md"))
            txt=detail.read_text()
            import re
            txt=re.sub(r"(^\| PR37-001 \|[^\n]+\| )([A-Z_]+)( \|\s*$)",r"\1OPEN\3",txt,count=1,flags=re.M)
            detail.write_text(txt)
            self.assertIn(1,check(root,184)["workstream_errors"])
    def test_invalid_frontier_denied(self):
        for value in (0,501,True):
            with self.assertRaises(ValueError):check(ROOT,value)
