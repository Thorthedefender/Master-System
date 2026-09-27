import importlib.util
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "ops" / "maintenance" / "msc_ingest_acceptance.py"
SPEC = importlib.util.spec_from_file_location("msc_ingest_acceptance", SCRIPT)
acceptance = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(acceptance)


def create_ingest_db(
    path: Path,
    *,
    review: bool = False,
    blocked: bool = False,
) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    job_id = "ing-learning-thor"
    artifact_count = 2
    delivered = 0 if review else (1 if blocked else 2)
    handoff_status = "BLOCKED" if blocked else ("NO_AUTO_STAGE" if review else "DELIVERED")
    with sqlite3.connect(path) as con:
        con.executescript(
            """
            CREATE TABLE jobs (
                id TEXT PRIMARY KEY,
                source_name TEXT,
                source_project TEXT,
                status TEXT,
                disposition TEXT,
                summary_json TEXT,
                created_at TEXT,
                updated_at TEXT
            );
            CREATE TABLE artifacts (
                id TEXT PRIMARY KEY,
                job_id TEXT,
                status TEXT,
                disposition TEXT
            );
            CREATE TABLE delivery_attempts (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT,
                artifact_id TEXT,
                status TEXT
            );
            """
        )
        summary = {
            "handoff": {
                "status": handoff_status,
                "auto_approved_count": 1 if review else artifact_count,
                "delivered_count": delivered,
                "blocked_count": 1 if blocked else 0,
            }
        }
        con.execute(
            "INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?)",
            (
                job_id,
                "MSC_Learning_Thor_Full_Ingest.zip",
                "Learning Thor",
                "STAGED" if review else "APPROVED",
                "REVIEW_REQUIRED" if review else "APPROVED_FOR_DOWNSTREAM_IMPORT",
                json.dumps(summary),
                "2026-09-27T00:00:00+00:00",
                "2026-09-27T00:00:01+00:00",
            ),
        )
        for artifact_id in ("art-1", "art-2"):
            is_review = review and artifact_id == "art-2"
            con.execute(
                "INSERT INTO artifacts VALUES(?,?,?,?)",
                (
                    artifact_id,
                    job_id,
                    "STAGED" if is_review else "APPROVED",
                    "REVIEW_REQUIRED" if is_review else "APPROVED_FOR_DOWNSTREAM_IMPORT",
                ),
            )
        if not review:
            con.execute(
                "INSERT INTO delivery_attempts(job_id,artifact_id,status) VALUES(?,?,?)",
                (job_id, "art-1", "DELIVERED"),
            )
            con.execute(
                "INSERT INTO delivery_attempts(job_id,artifact_id,status) VALUES(?,?,?)",
                (
                    job_id,
                    "art-2",
                    "BLOCKED_NOT_CONFIGURED" if blocked else "DELIVERED",
                ),
            )
    return job_id


def create_learning_db(
    path: Path,
    job_id: str,
    *,
    missing: bool = False,
    retired: bool = False,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as con:
        con.execute(
            """
            CREATE TABLE sources(
                source_id TEXT PRIMARY KEY,
                source_kind TEXT,
                source_ref TEXT,
                status TEXT,
                metadata_json TEXT
            )
            """
        )
        con.execute(
            "INSERT INTO sources VALUES(?,?,?,?,?)",
            (
                "src-1",
                "ingest_artifact",
                "art-1",
                "registered",
                json.dumps({"job_id": job_id}),
            ),
        )
        if not missing:
            con.execute(
                "INSERT INTO sources VALUES(?,?,?,?,?)",
                (
                    "src-2",
                    "ingest_artifact",
                    "art-2",
                    "superseded" if retired else "registered",
                    json.dumps({"job_id": job_id}),
                ),
            )


def create_receipt_db(path: Path, job_id: str, *, missing: bool = False) -> None:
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
            create_learning_db(root / "master" / "learning-fabric.sqlite3", job_id)
            create_receipt_db(root / "receipt-sandbox" / "receipts.sqlite3", job_id)

            report = acceptance.inspect_latest_project(root, project="Learning Thor")
            self.assertTrue(report["ok"], json.dumps(report, indent=2))
            self.assertEqual(report["counts"]["artifacts"], 2)
            self.assertEqual(report["counts"]["delivered"], 2)
            self.assertEqual(report["counts"]["learning_sources"], 2)
            self.assertEqual(report["counts"]["learning_active_sources"], 2)
            self.assertEqual(report["counts"]["receipts"], 2)
            self.assertEqual(report["failures"], [])

    def test_review_residue_fails_acceptance(self):
        with tempfile.TemporaryDirectory(prefix="msc-acceptance-") as td:
            root = Path(td)
            job_id = create_ingest_db(
                root / "ingest" / "data" / "ingest.sqlite3",
                review=True,
            )
            create_learning_db(root / "master" / "learning-fabric.sqlite3", job_id)
            create_receipt_db(
                root / "receipt-sandbox" / "receipts.sqlite3",
                job_id,
                missing=True,
            )

            report = acceptance.inspect_latest_project(root, project="Learning Thor")
            self.assertFalse(report["ok"])
            combined = "\n".join(report["failures"])
            self.assertIn("require review", combined)
            self.assertIn("approved artifact count", combined)

    def test_blocked_delivery_missing_learning_or_retired_source_fails(self):
        with tempfile.TemporaryDirectory(prefix="msc-acceptance-") as td:
            root = Path(td)
            job_id = create_ingest_db(
                root / "ingest" / "data" / "ingest.sqlite3",
                blocked=True,
            )
            create_learning_db(
                root / "master" / "learning-fabric.sqlite3",
                job_id,
                retired=True,
            )
            create_receipt_db(
                root / "receipt-sandbox" / "receipts.sqlite3",
                job_id,
                missing=True,
            )

            report = acceptance.inspect_latest_project(root, project="Learning Thor")
            self.assertFalse(report["ok"])
            combined = "\n".join(report["failures"])
            self.assertIn("failed/blocked delivery", combined)
            self.assertIn("delivered artifact count", combined)
            self.assertIn("active Learning provenance count", combined)
            self.assertIn("receipt count", combined)


if __name__ == "__main__":
    unittest.main()
