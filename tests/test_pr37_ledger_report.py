"""Isolated tests of the documentation-only PR37 report."""
import contextlib
import hashlib
import io
import json
import shutil
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import pr37_ledger_report as ledger


class LedgerReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.master = self.root / "README.md"
        self.detail = self.root / "workstream-01-example.md"
        rows = [
            (i, f"Title {i:03d}", "VERIFIED" if i == 1 else
             "PARTIAL_VALIDATION_PENDING" if i == 2 else "OPEN")
            for i in range(1, 501)
        ]
        self.master.write_text(
            "# Example\n\n" + ledger.MASTER_HEADER + "\n|---|---|---|\n" +
            "\n".join(f"| PR37-{i:03d} | {status} | {title} |"
                      for i, title, status in rows) +
            "\n\n## Historical record\n\n| PR37-001 | OPEN | Historical |\n",
            encoding="utf-8",
        )
        for n in range(1, 11):
            subset = rows[(n - 1) * 50:n * 50]
            (self.root / f"workstream-{n:02d}-example.md").write_text(
                "# Example\n\n" + ledger.DETAIL_HEADER + "\n|---|---|---|---|\n" +
                "\n".join(f"| PR37-{i:03d} | {title} | Criterion {i:03d} | {status} |"
                          for i, title, status in subset) + "\n",
                encoding="utf-8",
            )

    def replace(self, path, old, new):
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1), encoding="utf-8")

    def test_counts_workstreams_and_next_open(self):
        result = ledger.report(self.root)
        self.assertEqual(result["counts"]["OPEN"], 498)
        self.assertEqual(result["counts"]["VERIFIED"], 1)
        self.assertEqual(result["first_open"], 3)
        self.assertEqual(result["partial_pending"], [2])
        self.assertEqual(len(result["workstreams"]), 10)
        self.assertEqual(result["workstreams"][0]["counts"]["OPEN"], 48)

    def test_read_only(self):
        def snapshot():
            return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in self.root.iterdir()}
        before = snapshot()
        ledger.report(self.root)
        self.assertEqual(snapshot(), before)

    def test_snapshot_fingerprints_exact_validated_bytes(self):
        snapshot = ledger.report(self.root)["snapshot"]
        expected = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in self.root.glob("*.md")}
        manifest = json.dumps(expected, sort_keys=True, separators=(",", ":"),
                              ensure_ascii=True).encode("ascii")
        self.assertEqual(snapshot["files"], expected)
        self.assertEqual(snapshot["manifest_sha256"], hashlib.sha256(manifest).hexdigest())
        self.assertEqual(len(snapshot["files"]), 11)

    def test_snapshot_identity_ignores_location_and_timestamp(self):
        baseline = self.baseline()
        result = ledger.report(self.root, baseline)
        self.assertEqual(result["snapshot_comparison"]["changed_files"], [])
        self.assertEqual(result["snapshot"]["manifest_sha256"],
                         result["snapshot_comparison"]["baseline_manifest_sha256"])

    def test_raw_byte_change_distinct_from_transaction_change(self):
        baseline = self.baseline()
        self.master.write_bytes(self.master.read_bytes() + b"Historical comment.\n")
        result = ledger.report(self.root, baseline)
        self.assertEqual(result["comparison"]["changed_count"], 0)
        self.assertEqual(result["snapshot_comparison"]["changed_files"], ["README.md"])
        self.assertNotEqual(result["snapshot"]["manifest_sha256"],
                            result["snapshot_comparison"]["baseline_manifest_sha256"])

    def test_snapshot_comparison_detects_file_rename(self):
        baseline = self.baseline()
        self.detail.rename(self.root / "workstream-01-renamed.md")
        result = ledger.report(self.root, baseline)
        self.assertEqual(result["comparison"]["changed_count"], 0)
        self.assertEqual(result["snapshot_comparison"]["changed_files"],
                         ["workstream-01-example.md", "workstream-01-renamed.md"])

    def test_snapshot_distinguishes_line_ending_bytes(self):
        baseline = self.baseline()
        self.master.write_bytes(self.master.read_bytes().replace(b"\n", b"\r\n"))
        result = ledger.report(self.root, baseline)
        self.assertEqual(result["comparison"]["changed_count"], 0)
        self.assertEqual(result["snapshot_comparison"]["changed_files"], ["README.md"])

    def test_duplicate_master_id_is_rejected(self):
        self.replace(self.master, "PR37-003", "PR37-002")
        with self.assertRaisesRegex(ledger.LedgerError, "consecutive unique"):
            ledger.report(self.root)

    def test_missing_master_row_is_rejected(self):
        self.replace(self.master, "| PR37-003 | OPEN | Title 003 |\n", "")
        with self.assertRaisesRegex(ledger.LedgerError, "consecutive unique"):
            ledger.report(self.root)

    def test_unknown_status_is_rejected(self):
        self.replace(self.master, "PARTIAL_VALIDATION_PENDING", "ALMOST_READY")
        with self.assertRaisesRegex(ledger.LedgerError, "unknown status"):
            ledger.report(self.root)

    def test_stale_workstream_status_is_rejected(self):
        self.replace(self.detail, "| VERIFIED |", "| OPEN |")
        with self.assertRaisesRegex(ledger.LedgerError, "PR37-001 differs"):
            ledger.report(self.root)

    def test_workstream_title_disagreement_is_rejected(self):
        self.replace(self.detail, "Title 002", "Changed title")
        with self.assertRaisesRegex(ledger.LedgerError, "PR37-002 differs"):
            ledger.report(self.root)

    def test_missing_workstream_is_rejected(self):
        self.detail.unlink()
        with self.assertRaisesRegex(ledger.LedgerError, "expected exactly one planning document"):
            ledger.report(self.root)

    def test_extra_workstream_is_rejected(self):
        (self.root / "workstream-11-extra.md").write_text("Extra", encoding="utf-8")
        with self.assertRaisesRegex(ledger.LedgerError, "unexpected additional"):
            ledger.report(self.root)

    def test_repeated_canonical_title_is_rejected(self):
        self.replace(self.master, "Title 003", "Title 002")
        with self.assertRaisesRegex(ledger.LedgerError, "titles must be distinct"):
            ledger.report(self.root)

    def test_missing_criterion_is_rejected(self):
        self.replace(self.detail, "Criterion 001", "")
        with self.assertRaisesRegex(ledger.LedgerError, "missing acceptance criterion"):
            ledger.report(self.root)

    def test_ambiguous_table_is_rejected(self):
        self.replace(self.master, "# Example", ledger.MASTER_HEADER)
        with self.assertRaisesRegex(ledger.LedgerError, "exactly one transaction table"):
            ledger.report(self.root)

    def test_malformed_separator_is_rejected(self):
        self.replace(self.master, "|---|---|---|", "|--|---|---|")
        with self.assertRaisesRegex(ledger.LedgerError, "invalid table separator"):
            ledger.report(self.root)

    def baseline(self):
        target = self.root / "baseline"
        target.mkdir()
        for source in self.root.glob("*.md"):
            shutil.copyfile(source, target / source.name)
        return target

    def test_comparison_reports_no_change_for_identical_snapshots(self):
        baseline = self.baseline()
        result = ledger.report(self.root, baseline)["comparison"]
        self.assertEqual(result["changed_count"], 0)
        self.assertEqual(result["changes"], [])
        self.assertTrue(all(value == 0 for value in result["status_count_delta"].values()))

    def test_comparison_reports_explicit_status_changes(self):
        baseline = self.baseline()
        self.replace(self.master, "| PR37-003 | OPEN |", "| PR37-003 | IN_PROGRESS |")
        self.replace(self.detail, "| Criterion 003 | OPEN |", "| Criterion 003 | IN_PROGRESS |")
        result = ledger.report(self.root, baseline)["comparison"]
        self.assertEqual(result["changed_count"], 1)
        self.assertEqual(result["changes"], [{
            "transaction": 3, "previous_status": "OPEN",
            "current_status": "IN_PROGRESS", "title_changed": False
        }])
        self.assertEqual(result["status_count_delta"]["OPEN"], -1)
        self.assertEqual(result["status_count_delta"]["IN_PROGRESS"], 1)

    def test_title_only_change_is_distinguished(self):
        baseline = self.baseline()
        self.replace(self.master, "Title 003", "Refined title")
        self.replace(self.detail, "Title 003", "Refined title")
        result = ledger.report(self.root, baseline)["comparison"]
        self.assertEqual(result["changed_count"], 1)
        self.assertTrue(result["changes"][0]["title_changed"])
        self.assertEqual(result["changes"][0]["current_status"], "OPEN")

    def test_comparison_detects_inconsistent_older_snapshot(self):
        baseline = self.baseline()
        self.replace(baseline / self.detail.name, "| VERIFIED |", "| OPEN |")
        with self.assertRaisesRegex(ledger.LedgerError, "differs"):
            ledger.report(self.root, baseline)

    def test_cli_includes_comparison_in_json(self):
        baseline = self.baseline()
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            status = ledger.main(["--plans-dir", str(self.root),
                                  "--baseline-plans-dir", str(baseline),
                                  "--format", "json"])
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(buffer.getvalue())["comparison"]["changed_count"], 0)

    def test_json_and_error_exit_codes(self):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            status = ledger.main(["--plans-dir", str(self.root), "--format", "json"])
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(buffer.getvalue())["transaction_count"], 500)
        self.replace(self.detail, "Title 001", "Disagrees")
        error = io.StringIO()
        with contextlib.redirect_stderr(error):
            status = ledger.main(["--plans-dir", str(self.root)])
        self.assertEqual(status, 1)
        self.assertIn("LEDGER INVALID", error.getvalue())


    def add_heavy_packages(self):
        header = "| Transaction | Repair investigation and correction | Major upgrade deliverable | Required adverse scenario / evidence |"
        for n in range(1, 11):
            p = self.root / f"workstream-{n:02d}-example.md"
            with p.open("a", encoding="utf-8") as f:
                f.write("\n" + header + "\n|---|---|---|---|\n")
                for i in range((n - 1) * 50 + 1, n * 50 + 1):
                    f.write(f"| PR37-{i:03d} | Repair {i:03d} | Upgrade {i:03d} | Adverse {i:03d} |\n")

    def test_scope_audit_counts_complete_fields(self):
        self.add_heavy_packages()
        result = ledger.report(self.root, audit_scope=True)
        self.assertEqual(result["scope_audit"]["transaction_count"], 500)
        self.assertEqual(result["scope_audit"]["nonempty_field_count"], 2000)
        self.assertEqual(result["counts"]["OPEN"], 498)

    def test_scope_audit_reports_criterion_and_package_changes_separately(self):
        self.add_heavy_packages()
        baseline = self.baseline()
        self.replace(self.detail, "Criterion 003", "Refined criterion")
        self.replace(self.detail, "Repair 004", "Refined repair")
        self.replace(self.detail, "Adverse 004", "Refined adverse")
        result = ledger.report(self.root, baseline, audit_scope=True)
        self.assertEqual(result["comparison"]["changed_count"], 0)
        self.assertEqual(result["scope_audit"]["comparison"], {
            "changed_count": 2,
            "changes": [
                {"transaction": 3, "changed_fields": ["acceptance_criterion"]},
                {"transaction": 4, "changed_fields": ["repair_investigation", "adverse_scenario"]},
            ]
        })

    def test_scope_audit_rejects_missing_heavy_table(self):
        with self.assertRaisesRegex(ledger.LedgerError, "exactly one transaction table"):
            ledger.report(self.root, audit_scope=True)

    def test_scope_audit_rejects_incomplete_heavy_row(self):
        self.add_heavy_packages()
        self.replace(self.detail, "Upgrade 001", "")
        with self.assertRaisesRegex(ledger.LedgerError, "incomplete heavy package"):
            ledger.report(self.root, audit_scope=True)

    def test_scope_audit_rejects_wrong_heavy_sequence(self):
        self.add_heavy_packages()
        self.replace(self.detail, "PR37-001 | Repair", "PR37-002 | Repair")
        with self.assertRaisesRegex(ledger.LedgerError, "heavy packages must match"):
            ledger.report(self.root, audit_scope=True)

    def test_scope_audit_validates_baseline_and_cli(self):
        self.add_heavy_packages()
        baseline = self.baseline()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            status = ledger.main(["--plans-dir", str(self.root), "--baseline-plans-dir", str(baseline),
                                  "--audit-scope", "--format", "json"])
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(buf.getvalue())["scope_audit"]["comparison"]["changed_count"], 0)
        self.replace(baseline / self.detail.name, "Adverse 001", "")
        with self.assertRaisesRegex(ledger.LedgerError, "incomplete heavy package"):
            ledger.report(self.root, baseline, audit_scope=True)

if __name__ == "__main__":
    unittest.main()
