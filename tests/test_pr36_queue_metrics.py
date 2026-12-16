import json
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from ops.maintenance.msc_ingest_review_audit import audit
from services.ingest.msc_ingest_queue_metrics import active_queue_fields, classify_reason

ROOT = Path(__file__).resolve().parents[1]


class QueueMetricsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "ingest.sqlite3"
        self.conn = sqlite3.connect(self.db)
        self.addCleanup(self.conn.close)
        self.conn.execute("CREATE TABLE artifacts(status, disposition, reason, job_id)")
        self.conn.executemany("INSERT INTO artifacts VALUES(?,?,?,?)", [
            ("STAGED", "REVIEW_REQUIRED", "route; manifest requested review", "a"),
            ("STAGED", "REVIEW_REQUIRED", "person attribution unresolved", "a"),
            ("STAGED", "REVIEW_REQUIRED", "private arbitrary note", "b"),
            ("STAGED", "QUARANTINE", "no confident route marker", "a"),
            ("STAGED", "QUARANTINE", "explicit ingest manifest domain; explicit staging destination", "c"),
            ("APPROVED", "REVIEW_REQUIRED", "manifest requested review", "d"),
            ("REJECTED", "QUARANTINE", "no confident route marker", "e"),
            ("SUPERSEDED", "REVIEW_REQUIRED", "manifest requested review", "f"),
            ("STAGED", "AUTO_STAGE", "other", "g"),
        ])
        self.conn.commit()

    def test_active_and_historical_counts(self):
        before = self.db.read_bytes()
        report = audit(self.db)
        self.assertEqual(report["historical_disposition_counts"]["REVIEW_REQUIRED"], 5)
        self.assertEqual(report["historical_disposition_counts"]["QUARANTINE"], 3)
        self.assertEqual(report["current_staged_totals"]["REVIEW_REQUIRED"]["artifacts"], 3)
        self.assertEqual(report["current_staged_totals"]["QUARANTINE"]["artifacts"], 2)
        self.assertNotIn("private arbitrary note", json.dumps(report))
        self.assertEqual(before, self.db.read_bytes())

    def test_active_jobs_not_double_counted_across_dispositions(self):
        fields = active_queue_fields(self.conn)
        self.assertEqual(fields, {
            "artifacts_active_review_required": 3,
            "artifacts_active_quarantine": 2,
            "jobs_active_review_required": 2,
            "jobs_active_quarantine": 2,
            "artifacts_active_review_or_quarantine": 5,
            "jobs_active_review_or_quarantine": 3,
        })
        self.assertEqual(audit(self.db)["current_staged_combined"], {"artifacts": 5, "distinct_jobs": 3})

    def test_empty_active_backlog_has_explicit_zeros(self):
        self.conn.execute("UPDATE artifacts SET status='APPROVED'")
        self.conn.commit()
        self.assertEqual(set(active_queue_fields(self.conn).values()), {0})
        self.assertEqual(audit(self.db)["reason_counts"], [])

    def test_reason_taxonomy_and_unknowns(self):
        cases = {
            "calibration candidates are never auto-promoted": "protected_calibration",
            "calibration always requires review": "protected_calibration",
            "native domain intake is candidate-only and owner-reviewed": "protected_native_domain",
            "multimodal semantic extraction and identity attribution remain review-gated": "protected_multimodal",
            "person attribution unresolved": "unresolved_attribution",
            "manifest requested review": "explicit_review_request",
            "no confident route marker": "unclassified",
            "manifest requested review but later canceled": "other_or_legacy",
            "": "other_or_legacy",
        }
        for reason, code in cases.items():
            with self.subTest(reason=reason):
                self.assertEqual(classify_reason(reason), code)
        self.assertEqual(classify_reason("route; MANIFEST REQUESTED REVIEW"), "explicit_review_request")
        self.assertEqual(classify_reason("explicit ingest manifest domain", "QUARANTINE"), "unclassified")
        self.assertEqual(classify_reason("explicit ingest manifest domain", "REVIEW_REQUIRED"), "other_or_legacy")
        report = audit(self.db)
        self.assertEqual(sum(row["artifacts"] for row in report["reason_counts"]), 5)
        self.assertIn("other_or_legacy", {row["category"] for row in report["reason_counts"]})

    def test_direct_cli_from_outside_checkout(self):
        as_of = datetime(2026, 1, 1, tzinfo=timezone.utc)
        result = subprocess.run([sys.executable, str(ROOT / "ops/maintenance/msc_ingest_review_audit.py"), str(self.db), "--as-of", as_of.isoformat()],
                                cwd=self.temp.name, capture_output=True, text=True, check=True)
        actual, expected = json.loads(result.stdout), audit(self.db, as_of=as_of)
        for report in (actual, expected):
            captured = report["baseline_comparison"]["fresh"].pop("captured_at_utc")
            self.assertIsNotNone(datetime.fromisoformat(captured).tzinfo)
        self.assertEqual(actual, expected)

    def test_missing_db_and_wrong_schema_fail_closed(self):
        missing = Path(self.temp.name) / "missing.sqlite3"
        with self.assertRaises(FileNotFoundError):
            audit(missing)
        self.assertFalse(missing.exists())
        with sqlite3.connect(missing) as conn:
            conn.execute("CREATE TABLE unrelated(id)")
        with self.assertRaises(ValueError):
            audit(missing)
