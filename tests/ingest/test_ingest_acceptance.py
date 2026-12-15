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


ARTIFACT_IDS = ("art-1", "art-2")


def create_ingest_db(
    path: Path,
    *,
    review: bool = False,
    external: str = "none",
) -> str:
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
                status TEXT,
                receipt_id TEXT
            );
            CREATE TABLE artifact_workflow (
                artifact_id TEXT PRIMARY KEY,
                stage TEXT,
                work_state TEXT,
                pass_no INTEGER,
                recycle_count INTEGER,
                max_recycles INTEGER
            );
            """
        )
        summary = {
            "handoff": {
                "status": (
                    "DELIVERED"
                    if external == "delivered"
                    else "BLOCKED_NOT_CONFIGURED"
                    if external == "unconfigured"
                    else "FAILED"
                    if external == "failed"
                    else "NOT_REQUIRED"
                )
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
        for artifact_id in ARTIFACT_IDS:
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
            con.execute(
                "INSERT INTO artifact_workflow VALUES(?,?,?,?,?,?)",
                (
                    artifact_id,
                    "review" if is_review else "complete",
                    "active" if is_review else "completed",
                    1,
                    0,
                    3,
                ),
            )

        if external == "unconfigured":
            for artifact_id in ARTIFACT_IDS:
                con.execute(
                    "INSERT INTO delivery_attempts(job_id,artifact_id,status,receipt_id) VALUES(?,?,?,NULL)",
                    (job_id, artifact_id, "BLOCKED_NOT_CONFIGURED"),
                )
        elif external == "delivered":
            for index, artifact_id in enumerate(ARTIFACT_IDS, start=1):
                con.execute(
                    "INSERT INTO delivery_attempts(job_id,artifact_id,status,receipt_id) VALUES(?,?,?,?)",
                    (job_id, artifact_id, "DELIVERED", f"receipt-{index}"),
                )
        elif external == "failed":
            con.execute(
                "INSERT INTO delivery_attempts(job_id,artifact_id,status,receipt_id) VALUES(?,?,?,?)",
                (job_id, "art-1", "DELIVERED", "receipt-1"),
            )
            con.execute(
                "INSERT INTO delivery_attempts(job_id,artifact_id,status,receipt_id) VALUES(?,?,?,NULL)",
                (job_id, "art-2", "FAILED"),
            )
        elif external == "delivered_missing_receipt":
            con.execute(
                "INSERT INTO delivery_attempts(job_id,artifact_id,status,receipt_id) VALUES(?,?,?,?)",
                (job_id, "art-1", "DELIVERED", "receipt-1"),
            )
            con.execute(
                "INSERT INTO delivery_attempts(job_id,artifact_id,status,receipt_id) VALUES(?,?,?,NULL)",
                (job_id, "art-2", "DELIVERED"),
            )
    return job_id


def create_learning_db(
    path: Path,
    job_id: str,
    *,
    missing_artifact: str | None = None,
    retired_artifact: str | None = None,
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
        for index, artifact_id in enumerate(ARTIFACT_IDS, start=1):
            if artifact_id == missing_artifact:
                continue
            con.execute(
                "INSERT INTO sources VALUES(?,?,?,?,?)",
                (
                    f"src-{index}",
                    "ingest_artifact",
                    artifact_id,
                    "superseded" if artifact_id == retired_artifact else "registered",
                    json.dumps({"job_id": job_id}),
                ),
            )


def create_memory_db(
    path: Path,
    *,
    missing_artifact: str | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as con:
        con.execute(
            """
            CREATE TABLE memories(
                memory_id TEXT PRIMARY KEY,
                kind TEXT,
                source_kind TEXT,
                source_ref TEXT,
                status TEXT
            )
            """
        )
        for index, artifact_id in enumerate(ARTIFACT_IDS, start=1):
            if artifact_id == missing_artifact:
                continue
            con.execute(
                "INSERT INTO memories VALUES(?,?,?,?,?)",
                (
                    f"memory-{index}",
                    "provenance",
                    "ingest_artifact",
                    artifact_id,
                    "active",
                ),
            )


def create_world_db(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as con:
        con.execute(
            """
            CREATE TABLE world_entities(
                entity_id TEXT PRIMARY KEY,
                kind TEXT,
                source_kind TEXT,
                source_ref TEXT
            )
            """
        )
        for index, artifact_id in enumerate(ARTIFACT_IDS, start=1):
            con.execute(
                "INSERT INTO world_entities VALUES(?,?,?,?)",
                (
                    f"world-source-{index}",
                    "source_artifact",
                    "ingest_artifact",
                    artifact_id,
                ),
            )


def create_projection_db(
    path: Path,
    *,
    missing_destination: tuple[str, str] | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as con:
        con.executescript(
            """
            CREATE TABLE ingest_evidence(
                artifact_id TEXT PRIMARY KEY
            );
            CREATE TABLE ingest_projections(
                artifact_id TEXT,
                destination TEXT,
                status TEXT
            );
            """
        )
        for artifact_id in ARTIFACT_IDS:
            con.execute("INSERT INTO ingest_evidence VALUES(?)", (artifact_id,))
            for destination, status in acceptance.CORE_PROJECTIONS.items():
                if missing_destination == (artifact_id, destination):
                    continue
                con.execute(
                    "INSERT INTO ingest_projections VALUES(?,?,?)",
                    (artifact_id, destination, status),
                )


def create_receipt_db(
    path: Path,
    job_id: str,
    *,
    missing_artifact: str | None = None,
) -> None:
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
        for index, artifact_id in enumerate(ARTIFACT_IDS, start=1):
            if artifact_id == missing_artifact:
                continue
            con.execute(
                "INSERT INTO receipts VALUES(?,?,?)",
                (f"receipt-{index}", job_id, artifact_id),
            )


def create_native_stores(
    root: Path,
    job_id: str,
    *,
    missing_projection: tuple[str, str] | None = None,
    missing_learning: str | None = None,
    retired_learning: str | None = None,
    missing_memory: str | None = None,
) -> None:
    create_projection_db(
        root / "master" / "ingest-projections.sqlite3",
        missing_destination=missing_projection,
    )
    create_learning_db(
        root / "master" / "learning-fabric.sqlite3",
        job_id,
        missing_artifact=missing_learning,
        retired_artifact=retired_learning,
    )
    create_memory_db(
        root / "master" / "memory-fabric.sqlite3",
        missing_artifact=missing_memory,
    )
    create_world_db(root / "master" / "world-model.sqlite3")


class IngestAcceptanceTests(unittest.TestCase):
    def test_clean_native_learning_thor_run_passes_without_external_adapters(self):
        with tempfile.TemporaryDirectory(prefix="msc-acceptance-") as td:
            root = Path(td)
            job_id = create_ingest_db(root / "ingest" / "data" / "ingest.sqlite3")
            create_native_stores(root, job_id)

            report = acceptance.inspect_latest_project(root, project="Learning Thor")
            self.assertTrue(report["ok"], json.dumps(report, indent=2))
            self.assertEqual(report["status"], "COMPLETE")
            self.assertEqual(report["counts"]["artifacts"], 2)
            self.assertEqual(report["counts"]["native_evidence"], 2)
            self.assertEqual(report["counts"]["native_core_complete"], 2)
            self.assertEqual(report["counts"]["learning_active_sources"], 2)
            self.assertEqual(report["counts"]["memory_active_provenance"], 2)
            self.assertEqual(report["counts"]["external_delivered"], 0)
            self.assertFalse(
                report["external_adapter_policy"]["required_for_native_completion"]
            )
            self.assertEqual(report["failures"], [])

    def test_unconfigured_optional_external_handoff_is_attention_not_native_failure(self):
        with tempfile.TemporaryDirectory(prefix="msc-acceptance-") as td:
            root = Path(td)
            job_id = create_ingest_db(
                root / "ingest" / "data" / "ingest.sqlite3",
                external="unconfigured",
            )
            create_native_stores(root, job_id)

            report = acceptance.inspect_latest_project(root, project="Learning Thor")
            self.assertTrue(report["ok"], json.dumps(report, indent=2))
            self.assertEqual(report["status"], "COMPLETE_WITH_ATTENTION")
            self.assertEqual(report["counts"]["external_unconfigured"], 2)
            self.assertTrue(report["attention"])
            self.assertEqual(report["failures"], [])

            strict = acceptance.inspect_latest_project(
                root,
                project="Learning Thor",
                require_external=True,
            )
            self.assertFalse(strict["ok"])
            self.assertIn("external delivery required", "\n".join(strict["failures"]))

    def test_review_residue_fails_acceptance(self):
        with tempfile.TemporaryDirectory(prefix="msc-acceptance-") as td:
            root = Path(td)
            job_id = create_ingest_db(
                root / "ingest" / "data" / "ingest.sqlite3",
                review=True,
            )
            create_native_stores(root, job_id)

            report = acceptance.inspect_latest_project(root, project="Learning Thor")
            self.assertFalse(report["ok"])
            combined = "\n".join(report["failures"])
            self.assertIn("require review", combined)
            self.assertIn("approved artifact count", combined)

    def test_missing_native_projection_learning_or_memory_fails(self):
        with tempfile.TemporaryDirectory(prefix="msc-acceptance-") as td:
            root = Path(td)
            job_id = create_ingest_db(root / "ingest" / "data" / "ingest.sqlite3")
            create_native_stores(
                root,
                job_id,
                missing_projection=("art-2", "memory_provenance"),
                retired_learning="art-2",
                missing_memory="art-2",
            )

            report = acceptance.inspect_latest_project(root, project="Learning Thor")
            self.assertFalse(report["ok"])
            combined = "\n".join(report["failures"])
            self.assertIn("required native Evidence/Learning/Memory projection", combined)
            self.assertIn("active Learning provenance", combined)
            self.assertIn("active provenance Memory", combined)

    def test_failed_external_attempt_or_missing_receipt_id_fails_clean_acceptance(self):
        for external, expected in (
            ("failed", "failed validation or delivery"),
            ("delivered_missing_receipt", "no receipt id"),
        ):
            with self.subTest(external=external):
                with tempfile.TemporaryDirectory(prefix="msc-acceptance-") as td:
                    root = Path(td)
                    job_id = create_ingest_db(
                        root / "ingest" / "data" / "ingest.sqlite3",
                        external=external,
                    )
                    create_native_stores(root, job_id)
                    report = acceptance.inspect_latest_project(
                        root,
                        project="Learning Thor",
                    )
                    self.assertFalse(report["ok"])
                    self.assertIn(expected, "\n".join(report["failures"]))

    def test_explicit_external_and_receipt_reconciliation_can_be_required(self):
        with tempfile.TemporaryDirectory(prefix="msc-acceptance-") as td:
            root = Path(td)
            job_id = create_ingest_db(
                root / "ingest" / "data" / "ingest.sqlite3",
                external="delivered",
            )
            create_native_stores(root, job_id)
            create_receipt_db(
                root / "receipt-sandbox" / "receipts.sqlite3",
                job_id,
            )

            report = acceptance.inspect_latest_project(
                root,
                project="Learning Thor",
                require_external=True,
                require_receipts=True,
            )
            self.assertTrue(report["ok"], json.dumps(report, indent=2))
            self.assertEqual(report["counts"]["external_delivered"], 2)
            self.assertEqual(report["counts"]["receipt_sandbox"], 2)

            (root / "receipt-sandbox" / "receipts.sqlite3").unlink()
            missing = acceptance.inspect_latest_project(
                root,
                project="Learning Thor",
                require_external=True,
                require_receipts=True,
            )
            self.assertFalse(missing["ok"])
            self.assertIn(
                "receipt sandbox database is missing",
                "\n".join(missing["failures"]),
            )


if __name__ == "__main__":
    unittest.main()
