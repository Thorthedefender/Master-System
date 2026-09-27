import importlib.util
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "ops" / "ingest" / "verify_ingest_acceptance.py"
SPEC = importlib.util.spec_from_file_location("verify_ingest_acceptance", SCRIPT)
acceptance = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(acceptance)


def create_ingest_db(path: Path, *, review=False, blocked=False) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    job_id = "ing-learning-thor"
    with sqlite3.connect(path) as con:
        con.executescript(
            """
            CREATE TABLE jobs (
                id TEXT PRIMARY KEY,
                source_name TEXT,
                source_project TEXT,
                status TEXT,
                disposition TEXT,
                created_at TEXT,
                updated_at TEXT
            );
            CREATE TABLE artifacts (
                id TEXT PRIMARY KEY,
                job_id TEXT,
                status TEXT,
                disposition TEXT,
                domain TEXT
            );
            CREATE TABLE delivery_attempts (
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
                job_id,
                "MSC_Learning_Thor_Full_Ingest.zip",
                "Learning Thor",
                "APPROVED" if not review else "STAGED",
                "APPROVED_FOR_DOWNSTREAM_IMPORT" if not review else "REVIEW_REQUIRED",
                "2026-09-27T00:00:00+00:00",
                "2026-09-27T00:00:01+00:00",
            ),
        )
        for artifact_id in ("art-1", "art-2"):
            con.execute(
                "INSERT INTO artifacts VALUES(?,?,?,?,?)",
                (
                    artifact_id,
                    job_id,
                    "STAGED" if review and artifact_id == "art-2" else "APPROVED",
                    "REVIEW_REQUIRED" if review and artifact_id == "art-2"
                    else "APPROVED_FOR_DOWNSTREAM_IMPORT",
                    "knowledge",
                ),
            )
        if not review:
            con.execute(
                "INSERT INTO delivery_attempts(job_id,artifact_id,status) VALUES(?,?,?)",
                (job_id, "art-1", "DELIVERED"),
            )
            con.execute(
                "INSERT INTO delivery_attempts(job_id,artifact_id,status) VALUES(?,?,?)",
                (job_id, "art-2", "BLOCKED_NOT_CONFIGURED" if blocked else "DELIVERED"),
            )
    return job_id


def create_learning_db(path: Path, *, missing=False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as con:
        con.execute(
            """
            CREATE TABLE sources(
                source_id TEXT PRIMARY KEY,
                source_kind TEXT,
                source_ref TEXT,
                status TEXT
            )
            """
        )
        con.execute(
            "INSERT INTO sources VALUES(?,?,?,?)",
            ("src-1", "ingest_artifact", "art-1", "registered"),
        )
        if not missing:
            con.execute(
                "INSERT INTO sources VALUES(?,?,?,?)",
                ("src-2", "ingest_artifact", "art-2", "registered"),
            )


def create_receipt_db(path: Path, job_id: str, *, missing=False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as con:
        con.execute(
            """
            CREATE TABLE receipts(
                receipt_id TEXT PRIMARY KEY,
                job_id TEXT,
                artifact_id TEXT
            )
            """
        )
        con.execute(
            "INSERT INTO receipts VALUES(?,?,?)",
            ("rcpt-1", job_id, "art-1"),
        )
        if not missing:
            con.execute(
                "INSERT INTO receipts VALUES(?,?,?)",
                ("rcpt-2", job_id, "art-2"),
            )


class IngestAcceptanceTests(unittest.TestCase):
    def test_clean_learning_thor_run_reconciles_across_all_stores(self):
        with tempfile.TemporaryDirectory(prefix="msc-acceptance-") as td:
            root = Path(td)
            job_id = create_ingest_db(root / "ingest" / "data" / "ingest.sqlite3")
            create_learning_db(root / "master" / "learning-fabric.sqlite3")
            create_receipt_db(root / "receipt-sandbox" / "receipts.sqlite3", job_id)

            report = acceptance.inspect(root)
            self.assertTrue(report["ok"], json.dumps(report, indent=2))
            self.assertEqual(report["artifacts"]["total"], 2)
            self.assertEqual(report["delivery"]["delivered_artifacts"], 2)
            self.assertEqual(report["learning"]["active_sources"], 2)
            self.assertEqual(report["receipts"]["distinct_artifacts"], 2)
            self.assertEqual(report["failures"], [])

    def test_review_residue_fails_acceptance(self):
        with tempfile.TemporaryDirectory(prefix="msc-acceptance-") as td:
            root = Path(td)
            job_id = create_ingest_db(
                root / "ingest" / "data" / "ingest.sqlite3",
                review=True,
            )
            create_learning_db(root / "master" / "learning-fabric.sqlite3")
            create_receipt_db(
                root / "receipt-sandbox" / "receipts.sqlite3",
                job_id,
                missing=True,
            )

            report = acceptance.inspect(root)
            self.assertFalse(report["ok"])
            names = {row["name"] for row in report["failures"]}
            self.assertIn("no_review_required", names)
            self.assertIn("no_staged_residue", names)
            self.assertIn("all_artifacts_approved", names)

    def test_blocked_delivery_or_missing_learning_provenance_fails(self):
        with tempfile.TemporaryDirectory(prefix="msc-acceptance-") as td:
            root = Path(td)
            job_id = create_ingest_db(
                root / "ingest" / "data" / "ingest.sqlite3",
                blocked=True,
            )
            create_learning_db(
                root / "master" / "learning-fabric.sqlite3",
                missing=True,
            )
            create_receipt_db(
                root / "receipt-sandbox" / "receipts.sqlite3",
                job_id,
                missing=True,
            )

            report = acceptance.inspect(root)
            self.assertFalse(report["ok"])
            names = {row["name"] for row in report["failures"]}
            self.assertIn("all_approved_artifacts_delivered", names)
            self.assertIn("no_failed_or_blocked_delivery_attempts", names)
            self.assertIn("learning_provenance_complete", names)
            self.assertIn("receipt_count_matches_delivery", names)


if __name__ == "__main__":
    unittest.main()
