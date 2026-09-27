import importlib.util
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "ops" / "maintenance" / "msc_ingest_reset.py"
SPEC = importlib.util.spec_from_file_location("msc_ingest_reset", SCRIPT)
reset = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(reset)


def create_ingest_db(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as con:
        con.executescript(
            """
            CREATE TABLE jobs(id TEXT PRIMARY KEY);
            CREATE TABLE artifacts(id TEXT PRIMARY KEY);
            CREATE TABLE audit_events(seq INTEGER PRIMARY KEY);
            CREATE TABLE review_decisions(id TEXT PRIMARY KEY);
            CREATE TABLE delivery_attempts(seq INTEGER PRIMARY KEY);
            """
        )
        con.execute("INSERT INTO jobs VALUES('job-old')")
        con.execute("INSERT INTO artifacts VALUES('art-old')")
        con.execute("INSERT INTO audit_events VALUES(1)")
        con.execute("INSERT INTO review_decisions VALUES('dec-old')")
        con.execute("INSERT INTO delivery_attempts VALUES(1)")


def create_learning_db(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as con:
        con.executescript(
            """
            PRAGMA foreign_keys=ON;
            CREATE TABLE sources (
                source_id TEXT PRIMARY KEY,
                source_kind TEXT NOT NULL,
                source_ref TEXT NOT NULL,
                metadata_json TEXT NOT NULL
            );
            CREATE TABLE source_people (
                source_id TEXT NOT NULL,
                person_id TEXT NOT NULL,
                PRIMARY KEY(source_id, person_id)
            );
            CREATE TABLE observations (
                observation_id TEXT PRIMARY KEY,
                source_id TEXT NOT NULL
            );
            CREATE TABLE observation_reviews (
                review_id TEXT PRIMARY KEY,
                observation_id TEXT NOT NULL
            );
            """
        )
        con.execute(
            "INSERT INTO sources VALUES(?,?,?,?)",
            ("src-ingest", "ingest_artifact", "art-old", json.dumps({"job_id": "job-old"})),
        )
        con.execute(
            "INSERT INTO sources VALUES(?,?,?,?)",
            ("src-manual", "manual_note", "note-1", json.dumps({"title": "preserve"})),
        )
        con.execute("INSERT INTO source_people VALUES(?,?)", ("src-ingest", "Thor"))
        con.execute("INSERT INTO observations VALUES(?,?)", ("obs-ingest", "src-ingest"))
        con.execute("INSERT INTO observation_reviews VALUES(?,?)", ("rev-ingest", "obs-ingest"))
        con.execute("INSERT INTO observations VALUES(?,?)", ("obs-manual", "src-manual"))


def create_receipt_db(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as con:
        con.execute(
            """
            CREATE TABLE receipts(
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                receipt_id TEXT NOT NULL UNIQUE
            )
            """
        )
        con.execute("INSERT INTO receipts(receipt_id) VALUES('rcpt-old')")


class IngestResetTests(unittest.TestCase):
    def test_snapshot_is_non_destructive_and_reports_scope(self):
        with tempfile.TemporaryDirectory(prefix="msc-reset-") as td:
            root = Path(td) / "msc"
            ingest_data = root / "ingest" / "data"
            (ingest_data / "staged").mkdir(parents=True)
            (ingest_data / "source-archive").mkdir(parents=True)
            (ingest_data / "incoming").mkdir(parents=True)
            (ingest_data / "incoming-folder-batches").mkdir(parents=True)
            (root / "ingest" / "staging").mkdir(parents=True)
            (ingest_data / "staged" / "stale.bin").write_bytes(b"stale")
            create_ingest_db(ingest_data / "ingest.sqlite3")
            create_learning_db(root / "master" / "learning-fabric.sqlite3")
            create_receipt_db(root / "receipt-sandbox" / "receipts.sqlite3")

            state = reset.snapshot_state(root)
            self.assertEqual(state["ingest"]["counts"]["jobs"], 1)
            self.assertEqual(state["learning"]["ingest_artifact_sources"], 1)
            self.assertEqual(state["receipt_sandbox"]["counts"]["receipts"], 1)
            self.assertTrue((ingest_data / "ingest.sqlite3").is_file())
            self.assertTrue((ingest_data / "staged" / "stale.bin").is_file())

    def test_apply_reset_preserves_unrelated_state_and_backs_up_reset_inputs(self):
        with tempfile.TemporaryDirectory(prefix="msc-reset-") as td:
            root = Path(td) / "msc"
            ingest_data = root / "ingest" / "data"
            for name in ("staged", "source-archive", "incoming", "incoming-folder-batches"):
                (ingest_data / name).mkdir(parents=True, exist_ok=True)
                (ingest_data / name / f"{name}.bin").write_bytes(name.encode())
            legacy_staging = root / "ingest" / "staging"
            legacy_staging.mkdir(parents=True)
            (legacy_staging / "legacy.bin").write_bytes(b"legacy")

            create_ingest_db(ingest_data / "ingest.sqlite3")
            learning_db = root / "master" / "learning-fabric.sqlite3"
            create_learning_db(learning_db)
            receipt_db = root / "receipt-sandbox" / "receipts.sqlite3"
            create_receipt_db(receipt_db)

            master_root = root / "master"
            notification = master_root / "notification-fabric.json"
            notification.write_text(
                json.dumps(
                    {
                        "schema": "MSC-NOTIFICATION-FABRIC-1.0",
                        "dedupe": {
                            "ingest.job.job-old": "REVIEW_REQUIRED",
                            "runtime.update.problem": "CURRENT",
                        },
                    }
                ),
                encoding="utf-8",
            )

            backup = root / "round-backups" / "ingest-reset-test"
            result = reset.apply_reset(
                root,
                backup_root=backup,
                backup_payload=False,
                reset_receipt_sandbox=True,
            )
            self.assertTrue(result["ok"])
            self.assertEqual(Path(result["backup"]), backup)

            self.assertFalse((ingest_data / "ingest.sqlite3").exists())
            for name in ("staged", "source-archive", "incoming", "incoming-folder-batches"):
                self.assertTrue((ingest_data / name).is_dir())
                self.assertEqual(list((ingest_data / name).iterdir()), [])
            self.assertTrue(legacy_staging.is_dir())
            self.assertEqual(list(legacy_staging.iterdir()), [])

            with sqlite3.connect(learning_db) as con:
                kinds = {row[0] for row in con.execute("SELECT source_kind FROM sources")}
                self.assertEqual(kinds, {"manual_note"})
                obs = {row[0] for row in con.execute("SELECT observation_id FROM observations")}
                self.assertEqual(obs, {"obs-manual"})

            with sqlite3.connect(receipt_db) as con:
                self.assertEqual(con.execute("SELECT COUNT(*) FROM receipts").fetchone()[0], 0)

            notification_state = json.loads(notification.read_text(encoding="utf-8"))
            self.assertNotIn("ingest.job.job-old", notification_state["dedupe"])
            self.assertEqual(notification_state["dedupe"]["runtime.update.problem"], "CURRENT")

            self.assertTrue((backup / "ingest.sqlite3").is_file())
            self.assertTrue((backup / "learning-fabric.sqlite3").is_file())
            self.assertTrue((backup / "receipts.sqlite3").is_file())
            self.assertTrue((backup / "before.json").is_file())
            self.assertTrue((backup / "backup-manifest.json").is_file())
            self.assertTrue((backup / "reset-result.json").is_file())
            self.assertTrue((backup / "staged-inventory.json").is_file())
            self.assertTrue((backup / "source-archive-inventory.json").is_file())
            self.assertTrue((backup / "folder-batches-inventory.json").is_file())

    def test_receipt_history_can_be_preserved_explicitly(self):
        with tempfile.TemporaryDirectory(prefix="msc-reset-") as td:
            root = Path(td) / "msc"
            (root / "ingest" / "data").mkdir(parents=True)
            create_receipt_db(root / "receipt-sandbox" / "receipts.sqlite3")
            result = reset.apply_reset(
                root,
                backup_root=root / "round-backups" / "keep-receipts",
                reset_receipt_sandbox=False,
            )
            self.assertFalse(result["receipt_sandbox_reset"])
            with sqlite3.connect(root / "receipt-sandbox" / "receipts.sqlite3") as con:
                self.assertEqual(con.execute("SELECT COUNT(*) FROM receipts").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
