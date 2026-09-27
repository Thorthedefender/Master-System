import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from ops.maintenance.msc_ingest_reset import apply_reset, snapshot_state


class IngestResetMaintenanceTests(unittest.TestCase):
    def _seed_ingest(self, root: Path) -> Path:
        data = root / "ingest" / "data"
        data.mkdir(parents=True)
        db = data / "ingest.sqlite3"
        with sqlite3.connect(db) as con:
            con.executescript(
                """
                CREATE TABLE jobs(id TEXT PRIMARY KEY);
                CREATE TABLE artifacts(id TEXT PRIMARY KEY);
                CREATE TABLE audit_events(seq INTEGER PRIMARY KEY);
                CREATE TABLE review_decisions(id TEXT PRIMARY KEY);
                CREATE TABLE delivery_attempts(id TEXT PRIMARY KEY);
                INSERT INTO jobs VALUES('job-old');
                INSERT INTO artifacts VALUES('art-old');
                INSERT INTO audit_events VALUES(1);
                INSERT INTO review_decisions VALUES('dec-old');
                INSERT INTO delivery_attempts VALUES('del-old');
                """
            )
        for name in ("staged", "source-archive", "incoming", "incoming-folder-batches"):
            folder = data / name
            folder.mkdir()
            (folder / "payload.bin").write_bytes(b"dirty-ingest-state")
        legacy = root / "ingest" / "staging"
        legacy.mkdir()
        (legacy / "legacy.bin").write_bytes(b"legacy")
        return db

    def _seed_learning(self, root: Path) -> Path:
        db = root / "master" / "learning-fabric.sqlite3"
        db.parent.mkdir(parents=True)
        with sqlite3.connect(db) as con:
            con.execute("PRAGMA foreign_keys=ON")
            con.executescript(
                """
                CREATE TABLE sources(
                    source_id TEXT PRIMARY KEY,
                    source_kind TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    status TEXT NOT NULL
                );
                CREATE TABLE source_people(
                    source_id TEXT NOT NULL REFERENCES sources(source_id) ON DELETE CASCADE,
                    person_id TEXT NOT NULL,
                    PRIMARY KEY(source_id,person_id)
                );
                CREATE TABLE observations(
                    observation_id TEXT PRIMARY KEY,
                    source_id TEXT NOT NULL REFERENCES sources(source_id)
                );
                CREATE TABLE observation_reviews(
                    review_id TEXT PRIMARY KEY,
                    observation_id TEXT NOT NULL REFERENCES observations(observation_id)
                );

                INSERT INTO sources VALUES('src-ingest','ingest_artifact','art-old','registered');
                INSERT INTO source_people VALUES('src-ingest','person-a');
                INSERT INTO observations VALUES('obs-ingest','src-ingest');
                INSERT INTO observation_reviews VALUES('rev-ingest','obs-ingest');

                INSERT INTO sources VALUES('src-manual','manual_note','note-1','registered');
                INSERT INTO source_people VALUES('src-manual','person-b');
                INSERT INTO observations VALUES('obs-manual','src-manual');
                INSERT INTO observation_reviews VALUES('rev-manual','obs-manual');
                """
            )
        return db

    def _seed_receipts(self, root: Path) -> Path:
        db = root / "receipt-sandbox" / "receipts.sqlite3"
        db.parent.mkdir(parents=True)
        with sqlite3.connect(db) as con:
            con.executescript(
                """
                CREATE TABLE receipts(
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    receipt_id TEXT
                );
                INSERT INTO receipts(receipt_id) VALUES('receipt-old');
                """
            )
        return db

    def test_clean_reset_is_scoped_and_backed_up(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-reset-") as td:
            root = Path(td)
            ingest_db = self._seed_ingest(root)
            learning_db = self._seed_learning(root)
            receipts_db = self._seed_receipts(root)

            master = root / "master"
            (master / "unrelated.sqlite3").write_bytes(b"do-not-touch")
            notification = master / "notification-fabric.json"
            notification.write_text(
                json.dumps(
                    {
                        "schema": "MSC-NOTIFICATION-FABRIC-1.0",
                        "dedupe": {
                            "ingest.job.job-old": "REVIEW_REQUIRED",
                            "runtime.update.problem": "CURRENT:abc",
                        },
                    }
                ),
                encoding="utf-8",
            )

            before = snapshot_state(root)
            self.assertEqual(before["ingest"]["counts"]["jobs"], 1)
            self.assertEqual(before["learning"]["ingest_artifact_sources"], 1)
            self.assertEqual(before["receipt_sandbox"]["counts"]["receipts"], 1)

            backup = root / "backup-under-test"
            result = apply_reset(root, backup_root=backup)

            self.assertTrue(result["ok"])
            self.assertFalse(ingest_db.exists())
            self.assertTrue((backup / "ingest.sqlite3").is_file())
            self.assertTrue((backup / "learning-fabric.sqlite3").is_file())
            self.assertTrue((backup / "receipts.sqlite3").is_file())
            self.assertTrue((backup / "before.json").is_file())
            self.assertTrue((backup / "reset-result.json").is_file())
            self.assertTrue((backup / "notification-fabric.json").is_file())
            self.assertTrue((backup / "backup-manifest.json").is_file())
            manifest = json.loads(
                (backup / "backup-manifest.json").read_text(encoding="utf-8")
            )
            manifest_paths = {
                item["relative_path"] for item in manifest["files"]
            }
            self.assertIn("ingest.sqlite3", manifest_paths)
            self.assertIn("learning-fabric.sqlite3", manifest_paths)
            self.assertIn("receipts.sqlite3", manifest_paths)
            self.assertIn("notification-fabric.json", manifest_paths)
            self.assertIn("reset-result.json", manifest_paths)
            self.assertTrue(
                all(len(item["sha256"]) == 64 for item in manifest["files"])
            )

            for name in ("staged", "source-archive", "incoming", "incoming-folder-batches"):
                folder = root / "ingest" / "data" / name
                self.assertTrue(folder.is_dir())
                self.assertEqual(list(folder.iterdir()), [])
            legacy = root / "ingest" / "staging"
            self.assertTrue(legacy.is_dir())
            self.assertEqual(list(legacy.iterdir()), [])

            with sqlite3.connect(learning_db) as con:
                self.assertEqual(
                    con.execute("SELECT COUNT(*) FROM sources").fetchone()[0],
                    1,
                )
                self.assertEqual(
                    con.execute(
                        "SELECT source_kind FROM sources"
                    ).fetchone()[0],
                    "manual_note",
                )
                self.assertEqual(
                    con.execute("SELECT COUNT(*) FROM observations").fetchone()[0],
                    1,
                )
                self.assertEqual(
                    con.execute("SELECT COUNT(*) FROM observation_reviews").fetchone()[0],
                    1,
                )
                self.assertEqual(
                    con.execute("SELECT COUNT(*) FROM source_people").fetchone()[0],
                    1,
                )

            with sqlite3.connect(receipts_db) as con:
                self.assertEqual(
                    con.execute("SELECT COUNT(*) FROM receipts").fetchone()[0],
                    0,
                )

            self.assertEqual(
                (master / "unrelated.sqlite3").read_bytes(),
                b"do-not-touch",
            )
            dedupe = json.loads(notification.read_text(encoding="utf-8"))["dedupe"]
            self.assertNotIn("ingest.job.job-old", dedupe)
            self.assertEqual(dedupe["runtime.update.problem"], "CURRENT:abc")

            self.assertEqual(result["learning"]["sources_deleted"], 1)
            self.assertEqual(result["learning"]["source_people_deleted"], 1)
            self.assertEqual(result["learning"]["observations_deleted"], 1)
            self.assertEqual(result["learning"]["reviews_deleted"], 1)
            self.assertEqual(result["receipt_rows_deleted"], 1)
            self.assertEqual(result["notification_dedupe_keys_cleared"], 1)

    def test_receipt_sandbox_can_be_preserved(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-reset-") as td:
            root = Path(td)
            self._seed_ingest(root)
            self._seed_learning(root)
            receipts_db = self._seed_receipts(root)

            result = apply_reset(
                root,
                backup_root=root / "backup-under-test",
                reset_receipt_sandbox=False,
            )
            self.assertTrue(result["ok"])
            self.assertFalse(result["receipt_sandbox_reset"])
            with sqlite3.connect(receipts_db) as con:
                self.assertEqual(
                    con.execute("SELECT COUNT(*) FROM receipts").fetchone()[0],
                    1,
                )


if __name__ == "__main__":
    unittest.main()
