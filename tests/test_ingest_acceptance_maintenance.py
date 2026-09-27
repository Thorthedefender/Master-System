import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from ops.maintenance.msc_ingest_acceptance import inspect_latest_project


class IngestAcceptanceMaintenanceTests(unittest.TestCase):
    def _seed(self, root: Path, *, receipts: int = 2, learning_sources: int = 2) -> None:
        ingest = root / "ingest" / "data"
        ingest.mkdir(parents=True)
        ingest_db = ingest / "ingest.sqlite3"
        summary = {
            "artifact_count": 2,
            "approved_count": 2,
            "review_required_count": 0,
            "quarantine_count": 0,
            "handoff": {
                "status": "DELIVERED",
                "auto_approved_count": 2,
                "delivered_count": 2,
                "blocked_count": 0,
                "skipped_count": 0,
                "blocked_examples": [],
            },
        }
        with sqlite3.connect(ingest_db) as con:
            con.executescript(
                """
                CREATE TABLE jobs(
                    id TEXT PRIMARY KEY,
                    source_name TEXT,
                    source_project TEXT,
                    status TEXT,
                    disposition TEXT,
                    summary_json TEXT,
                    created_at TEXT
                );
                CREATE TABLE artifacts(
                    id TEXT PRIMARY KEY,
                    job_id TEXT,
                    status TEXT,
                    disposition TEXT
                );
                CREATE TABLE delivery_attempts(
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT,
                    artifact_id TEXT,
                    status TEXT
                );
                """
            )
            con.execute(
                "INSERT INTO jobs VALUES(?,?,?,?,?,?,?)",
                (
                    "ing-thor-clean",
                    "learning-thor.zip",
                    "Learning Thor",
                    "APPROVED",
                    "APPROVED_FOR_DOWNSTREAM_IMPORT",
                    json.dumps(summary),
                    "2026-09-27T00:00:00Z",
                ),
            )
            con.executemany(
                "INSERT INTO artifacts VALUES(?,?,?,?)",
                [
                    ("art-1", "ing-thor-clean", "APPROVED", "APPROVED_FOR_DOWNSTREAM_IMPORT"),
                    ("art-2", "ing-thor-clean", "APPROVED", "APPROVED_FOR_DOWNSTREAM_IMPORT"),
                ],
            )
            con.executemany(
                "INSERT INTO delivery_attempts(job_id,artifact_id,status) VALUES(?,?,?)",
                [
                    ("ing-thor-clean", "art-1", "DELIVERED"),
                    ("ing-thor-clean", "art-2", "DELIVERED"),
                ],
            )

        learning_db = root / "master" / "learning-fabric.sqlite3"
        learning_db.parent.mkdir(parents=True)
        with sqlite3.connect(learning_db) as con:
            con.execute(
                "CREATE TABLE sources(source_id TEXT,source_kind TEXT,metadata_json TEXT)"
            )
            for idx in range(learning_sources):
                con.execute(
                    "INSERT INTO sources VALUES(?,?,?)",
                    (
                        f"src-{idx}",
                        "ingest_artifact",
                        json.dumps({"job_id": "ing-thor-clean"}),
                    ),
                )

        sandbox_db = root / "receipt-sandbox" / "receipts.sqlite3"
        sandbox_db.parent.mkdir(parents=True)
        with sqlite3.connect(sandbox_db) as con:
            con.execute(
                "CREATE TABLE receipts(seq INTEGER PRIMARY KEY,job_id TEXT,artifact_id TEXT)"
            )
            for idx in range(receipts):
                con.execute(
                    "INSERT INTO receipts VALUES(?,?,?)",
                    (idx + 1, "ing-thor-clean", f"art-{idx + 1}"),
                )

    def test_clean_thor_run_reconciles_across_all_stores(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-acceptance-") as td:
            root = Path(td)
            self._seed(root)
            result = inspect_latest_project(root, project="Learning Thor")
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["counts"]["artifacts"], 2)
            self.assertEqual(result["counts"]["approved"], 2)
            self.assertEqual(result["counts"]["delivered"], 2)
            self.assertEqual(result["counts"]["receipts"], 2)
            self.assertEqual(result["counts"]["learning_sources"], 2)
            self.assertEqual(result["handoff"]["status"], "DELIVERED")
            self.assertEqual(result["failures"], [])

    def test_missing_downstream_receipt_fails_acceptance(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-acceptance-") as td:
            root = Path(td)
            self._seed(root, receipts=1)
            result = inspect_latest_project(root, project="Learning Thor")
            self.assertFalse(result["ok"])
            self.assertTrue(
                any("receipt count 1 does not match delivered 2" in item for item in result["failures"]),
                result,
            )

    def test_missing_learning_provenance_fails_acceptance(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-acceptance-") as td:
            root = Path(td)
            self._seed(root, learning_sources=1)
            result = inspect_latest_project(root, project="Learning Thor")
            self.assertFalse(result["ok"])
            self.assertTrue(
                any("Learning provenance count 1 does not match artifacts 2" in item for item in result["failures"]),
                result,
            )


if __name__ == "__main__":
    unittest.main()
