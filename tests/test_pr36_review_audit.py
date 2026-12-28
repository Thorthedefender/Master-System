import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from ops.maintenance.msc_ingest_review_audit import audit


class ReviewAuditTests(unittest.TestCase):
    def test_counts_only_current_staged_work_and_redacts_unknown_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "ingest.sqlite3"
            with sqlite3.connect(db) as conn:
                conn.execute("CREATE TABLE artifacts(status, disposition, reason, job_id)")
                conn.executemany("INSERT INTO artifacts VALUES(?,?,?,?)", [
                    ("STAGED", "REVIEW_REQUIRED", "route; manifest requested review", "j1"),
                    ("STAGED", "REVIEW_REQUIRED", "route; person attribution unresolved", "j1"),
                    ("STAGED", "REVIEW_REQUIRED", "private arbitrary note", "j2"),
                    ("APPROVED", "REVIEW_REQUIRED", "manifest requested review", "j3"),
                    ("STAGED", "QUARANTINE", "no confident route marker", "j4"),
                ])
            before = db.read_bytes()
            result = audit(db)
            self.assertEqual(result["historical_disposition_counts"]["REVIEW_REQUIRED"], 4)
            self.assertEqual(result["current_staged_totals"]["REVIEW_REQUIRED"], {"artifacts": 3, "distinct_jobs": 2})
            self.assertEqual(result["current_staged_totals"]["QUARANTINE"]["artifacts"], 1)
            self.assertIn("other_or_legacy", json.dumps(result))
            self.assertNotIn("private arbitrary note", json.dumps(result))
            self.assertEqual(before, db.read_bytes())
            comparison = result["baseline_comparison"]
            self.assertEqual(comparison["historical"]["reported_review_required"], 1493)
            self.assertEqual(comparison["fresh"]["active_staged_review_required_artifacts"], 3)
            self.assertEqual(comparison["fresh"]["active_staged_review_required_distinct_jobs"], 2)
            self.assertFalse(comparison["comparable"])
            self.assertIsNone(comparison["delta"])
            self.assertTrue(comparison["fresh"]["captured_at_utc"].endswith("+00:00"))

    def test_missing_database_is_not_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "missing.sqlite3"
            with self.assertRaises(FileNotFoundError):
                audit(db)
            self.assertFalse(db.exists())

    def test_wrong_schema_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "wrong.sqlite3"
            with sqlite3.connect(db) as conn:
                conn.execute("CREATE TABLE unrelated(id)")
            with self.assertRaises(ValueError):
                audit(db)
