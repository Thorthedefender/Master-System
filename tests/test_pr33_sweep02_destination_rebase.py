"""Static transaction 318 ledger rebase integrity; not executable source parity."""
import json
import re
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs/migrations"
AUDIT = DOCS / "source-audit/PR33-TXN-318-SWEEP02-DESTINATION-REBASE.json"


def load():
    return json.loads(AUDIT.read_text(encoding="utf-8"))


class Sweep02DestinationRebaseTests(unittest.TestCase):
    def test_all_340_capability_ids_once(self):
        rows = load()["rows"]
        self.assertEqual(len(rows), 340)
        self.assertEqual({r["capability_id"] for r in rows}, {f"CAP-{i:03d}" for i in range(1,341)})
        self.assertEqual(len({r["transaction"] for r in rows}), 340)

    def test_original_source_coverage_categories_reconciled(self):
        data = load()
        counts = Counter(row["source_audit_coverage"] for row in data["rows"])
        self.assertEqual(dict(counts), data["source_audit_coverage_counts"])
        self.assertEqual(dict(counts), {"FULLY_CAPTURED":238, "PARTIALLY_CAPTURED":13,
            "OUTDATED":7, "MISCLASSIFIED":3, "MISSING_FROM_PRIOR_AUDIT":44,
            "ADDED_AFTER_PRIOR_AUDIT":35})

    def test_dispositions_do_not_promote_overlay_or_additions(self):
        data = load()
        counts = Counter(row["disposition"] for row in data["rows"])
        self.assertEqual(dict(counts), data["disposition_counts"])
        self.assertEqual(dict(counts), {"LEGACY_IMPLEMENTATION_DISPOSITION_RETAINED":238,
            "OVERLAY_IMPLEMENTATION_RECONCILED_PARITY_PENDING":12,
            "OVERLAY_SOURCE_RECONCILIATION_OPEN":10, "FRESH_RETEST_REQUIRED":1,
            "INDIVIDUAL_SWEEP_TRANSACTION_PENDING":79})
        self.assertEqual(sum(r["overlay_line"] is not None for r in data["rows"]),23)
        self.assertEqual([r["transaction"] for r in data["rows"] if r["disposition"]=="FRESH_RETEST_REQUIRED"],[40])

    def test_each_identity_remains_linked_to_ledger_and_build_transaction(self):
        build = (DOCS / "PR33-LEARNING-THOR-BUILD-LEDGER.md").read_text(encoding="utf-8")
        coverage = (DOCS / "PR33-LEARNING-THOR-FORENSIC-COVERAGE.md").read_text(encoding="utf-8")
        for row in load()["rows"]:
            with self.subTest(capability=row["capability_id"]):
                tx = row["transaction"]
                unit = row["sweep_id"] if tx >= 322 else "LT-AUDIT-MIG-" + row["capability_id"][4:]
                self.assertTrue(re.search(r"^- \[[x ]\] \*\*" + str(tx) + " — " + unit + " —", build,re.M))
                self.assertTrue(any(line.startswith(f"| {tx} | {unit} |") for line in coverage.splitlines()))

    def test_snapshot_is_not_current_parity_or_exhaustive_code_audit(self):
        data = load()
        self.assertEqual(data["inspected_head_commit"], "f229486db454a701779d824f81241e29869d09c0")
        for flag in ("raw_sweep_register_independently_recovered","source_parity_verified",
                     "executable_validation_current_head_verified","all_native_implementations_independently_inspected"):
            self.assertFalse(data[flag])
        for row in data["rows"]:
            self.assertFalse(row["source_parity_verified"])
            self.assertFalse(row["executable_validation_current_head_verified"])


if __name__ == "__main__":
    unittest.main()
