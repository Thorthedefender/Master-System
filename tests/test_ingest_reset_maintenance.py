import json
import subprocess
import sys
import sqlite3
import tempfile
import unittest
from pathlib import Path

from ops.maintenance.msc_ingest_reset import canonical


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

            plan = canonical.build_plan(root, root / "backup-under-test", "fixture")
            self.assertTrue(plan["targets"]["ingest_data"]["exists"])
            self.assertEqual(plan["learning"]["ingest_derived"]["sources"], 1)
            self.assertTrue(plan["targets"]["receipt_sandbox"]["exists"])
            self.assertFalse(plan["drop_directory_touched"])

            result = canonical.apply_reset(plan)
            backup = Path(plan["quarantine_dir"])
            self.assertTrue(result["applied"])
            self.assertFalse(ingest_db.exists())
            self.assertTrue((backup / "ingest_data" / "ingest.sqlite3").is_file())
            self.assertTrue((backup / "learning-fabric.pre-reset.sqlite3").is_file())
            self.assertTrue((backup / "receipt_sandbox" / "receipts.sqlite3").is_file())
            self.assertTrue((backup / "reset-manifest.json").is_file())
            for name in ("staged", "source-archive", "incoming", "incoming-folder-batches"):
                self.assertTrue((backup / "ingest_data" / name / "payload.bin").is_file())
            self.assertTrue((backup / "ingest_legacy_staging" / "legacy.bin").is_file())
            self.assertEqual(list((root / "ingest" / "data").iterdir()), [])
            self.assertEqual(list((root / "receipt-sandbox").iterdir()), [])
            self.assertFalse((root / "ingest" / "staging").exists())
            with sqlite3.connect(backup / "learning-fabric.pre-reset.sqlite3") as con:
                self.assertEqual(con.execute("SELECT COUNT(*) FROM sources").fetchone()[0], 2)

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

            self.assertFalse(receipts_db.exists())
            with sqlite3.connect(backup / "receipt_sandbox" / "receipts.sqlite3") as con:
                self.assertEqual(con.execute("SELECT COUNT(*) FROM receipts").fetchone()[0], 1)
            self.assertEqual((master / "unrelated.sqlite3").read_bytes(), b"do-not-touch")
            # Canonical reset quarantines ingest/receipt state and preserves
            # the notification file. It does not promise the former wrapper's
            # dedupe-key mutation or manifest-hash layout.
            dedupe = json.loads(notification.read_text(encoding="utf-8"))["dedupe"]
            self.assertEqual(dedupe["runtime.update.problem"], "CURRENT:abc")
            self.assertEqual(dedupe["ingest.job.job-old"], "REVIEW_REQUIRED")
            for key in ("sources", "source_people", "observations", "reviews"):
                self.assertEqual(result["learning_purged"][key], 1)
            with self.assertRaises(RuntimeError):
                canonical.apply_reset(plan)

    def test_compatibility_wrapper_rejects_receipt_sandbox_preservation(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-reset-") as td:
            root = Path(td)
            ingest_db = self._seed_ingest(root)
            self._seed_learning(root)
            receipts_db = self._seed_receipts(root)
            wrapper = Path(__file__).resolve().parents[1] / "ops/maintenance/msc_ingest_reset.py"
            result = subprocess.run([sys.executable, str(wrapper), "--data-root", str(root),
                "--keep-receipt-sandbox"], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("not supported", result.stderr)
            self.assertTrue(ingest_db.is_file())
            with sqlite3.connect(receipts_db) as con:
                self.assertEqual(con.execute("SELECT COUNT(*) FROM receipts").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
