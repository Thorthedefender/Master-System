"""GAP-021 static representative mapping integrity; no runtime imports."""
import ast
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "docs/migrations/source-audit/PR33-TXN-295-DESTINATION-BASELINE-AUDIT.json"
LEDGER = ROOT / "docs/migrations/PR33-LEARNING-THOR-FORENSIC-COVERAGE.md"


def load():
    return json.loads(AUDIT.read_text(encoding="utf-8"))


def has_symbol(path, symbol):
    node = ast.parse((ROOT / path).read_text(encoding="utf-8"))
    for name in symbol.split("."):
        node = next((item for item in node.body
                     if isinstance(item, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                     and item.name == name), None)
        if node is None:
            return False
    return True


class DestinationBaselineAuditTests(unittest.TestCase):
    def test_pinned_baseline_and_inspected_head(self):
        report = load()
        self.assertEqual(report["baseline_commit"], "1d5db6ae2878581fd979dabe2152e6d8f5df353c")
        self.assertEqual(report["inspected_head_commit"], "9294c80b51859d61b023e6c3a15db0452c935949")
        self.assertEqual(report["baseline_role"], "PR33_MERGE_BASE_CONFIRMED_ANCESTOR")

    def test_representative_mappings_are_unique_and_ledger_bound(self):
        report = load()
        rows = report["mappings"]
        self.assertEqual(len(rows), report["audited_mapping_count"])
        self.assertEqual(len(rows), 5)
        self.assertEqual(len({row["capability"] for row in rows}), 5)
        ledger = LEDGER.read_text(encoding="utf-8")
        for row in rows:
            with self.subTest(capability=row["capability"]):
                self.assertTrue(any(line.startswith(f'| {row["transaction"]} |')
                                    and row["capability"] in line
                                    for line in ledger.splitlines()))

    def test_current_checkout_foundation_and_destination_symbols_exist(self):
        for row in load()["mappings"]:
            with self.subTest(capability=row["capability"]):
                self.assertTrue(has_symbol(row["foundation_path"], row["foundation_symbol"]))
                self.assertTrue(has_symbol(row["destination_path"], row["destination_symbol"]))

    def test_partial_foundation_not_global_absence(self):
        report = load()
        self.assertEqual({row["baseline_exact_symbol_status"] for row in report["mappings"]},
                         {"PRESENT_PARTIAL", "NOT_FOUND_IN_INSPECTED_MODULE", "PATH_NOT_FOUND_AT_BASELINE"})
        self.assertEqual(report["uninspected_preexisting_equivalence"], "UNKNOWN")
        self.assertFalse(report["global_symbol_absence_verified"])

    def test_static_mapping_never_grants_parity_or_acceptance(self):
        report = load()
        for flag in ("complete_destination_audit_verified", "executable_parity_verified",
                     "owner_acceptance_granted"):
            self.assertFalse(report[flag])
        for row in report["mappings"]:
            self.assertFalse(row["semantic_equivalence_verified"])
            self.assertFalse(row["source_parity_verified"])


if __name__ == "__main__":
    unittest.main()
