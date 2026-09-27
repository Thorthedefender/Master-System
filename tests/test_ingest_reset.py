from __future__ import annotations

import importlib.util
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HELPER_PATH = ROOT / "ops" / "maintenance" / "reset_ingest_state.py"
RESET_SH = ROOT / "deploy" / "unraid" / "reset-ingest.sh"

spec = importlib.util.spec_from_file_location("msc_reset_ingest_state", HELPER_PATH)
reset = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(reset)


def make_learning_db(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(path)
    try:
        c.executescript(
            """
            PRAGMA foreign_keys=ON;
            CREATE TABLE sources (
                source_id TEXT PRIMARY KEY,
                source_kind TEXT NOT NULL,
                source_ref TEXT NOT NULL,
                person_id TEXT,
                modality TEXT NOT NULL,
                content_sha256 TEXT,
                authorization_scope TEXT NOT NULL,
                status TEXT NOT NULL,
                metadata_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(source_kind, source_ref)
            );
            CREATE TABLE source_people (
                source_id TEXT NOT NULL,
                person_id TEXT NOT NULL,
                relationship_kind TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY(source_id, person_id),
                FOREIGN KEY(source_id) REFERENCES sources(source_id) ON DELETE CASCADE
            );
            CREATE TABLE observations (
                observation_id TEXT PRIMARY KEY,
                source_id TEXT NOT NULL,
                feature_type TEXT NOT NULL,
                value_json TEXT NOT NULL,
                confidence REAL NOT NULL,
                derivation_type TEXT NOT NULL,
                extractor TEXT NOT NULL,
                review_state TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(source_id) REFERENCES sources(source_id)
            );
            CREATE TABLE observation_reviews (
                review_id TEXT PRIMARY KEY,
                observation_id TEXT NOT NULL,
                action TEXT NOT NULL,
                reviewer TEXT NOT NULL,
                note TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(observation_id) REFERENCES observations(observation_id)
            );
            """
        )
        rows = [
            (
                "src-ingest", "ingest_artifact", "art-bad", "person-a", "image",
                "a" * 64, "owner", "registered", "{}", "t", "t",
            ),
            (
                "src-manual", "manual_note", "note-1", "person-a", "text",
                "b" * 64, "owner", "registered", "{}", "t", "t",
            ),
        ]
        c.executemany(
            """
            INSERT INTO sources(
                source_id,source_kind,source_ref,person_id,modality,
                content_sha256,authorization_scope,status,metadata_json,
                created_at,updated_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
            """,
            rows,
        )
        c.executemany(
            "INSERT INTO source_people VALUES(?,?,?,?)",
            [
                ("src-ingest", "person-a", "primary", "t"),
                ("src-manual", "person-a", "primary", "t"),
            ],
        )
        c.executemany(
            """
            INSERT INTO observations(
                observation_id,source_id,feature_type,value_json,confidence,
                derivation_type,extractor,review_state,created_at,updated_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?)
            """,
            [
                ("obs-ingest", "src-ingest", "image.test", "{}", 0.5, "inferred", "old", "approved", "t", "t"),
                ("obs-manual", "src-manual", "note.test", "{}", 1.0, "documented", "owner", "approved", "t", "t"),
            ],
        )
        c.executemany(
            "INSERT INTO observation_reviews VALUES(?,?,?,?,?,?)",
            [
                ("rev-ingest", "obs-ingest", "approved", "owner", "", "t"),
                ("rev-manual", "obs-manual", "approved", "owner", "", "t"),
            ],
        )
        c.commit()
    finally:
        c.close()


class IngestResetTests(unittest.TestCase):
    def test_reset_quarantines_ingest_state_and_preserves_unrelated_learning(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-reset-") as td:
            root = Path(td)
            data_root = root / "msc"
            quarantine_root = data_root / "reset-quarantine" / "ingest"

            ingest_data = data_root / "ingest" / "data"
            ingest_data.mkdir(parents=True)
            (ingest_data / "ingest.sqlite3").write_bytes(b"old-ingest-db")
            (ingest_data / "staged").mkdir()
            (ingest_data / "staged" / "artifact.bin").write_bytes(b"bad")
            (ingest_data / "source-archive").mkdir()
            (ingest_data / "source-archive" / "source.zip").write_bytes(b"source")

            legacy_staging = data_root / "ingest" / "staging"
            legacy_staging.mkdir(parents=True)
            (legacy_staging / "legacy.bin").write_bytes(b"legacy")

            sandbox = data_root / "receipt-sandbox"
            sandbox.mkdir(parents=True)
            (sandbox / "receipts.sqlite3").write_bytes(b"old-receipts")

            connector = data_root / "connector"
            connector.mkdir(parents=True)
            (connector / "connector.sqlite3").write_bytes(b"preserve-me")
            identity = data_root / "master" / "human-identity.sqlite3"
            identity.parent.mkdir(parents=True)
            identity.write_bytes(b"preserve-identity")

            learning = data_root / "master" / "learning-fabric.sqlite3"
            make_learning_db(learning)
            projection = data_root / "master" / "ingest-projections.sqlite3"
            projection.write_bytes(b"old-native-projection-ledger")

            plan = reset.build_plan(data_root, quarantine_root, "20260927T030000Z")
            self.assertEqual(plan["learning"]["ingest_derived"]["sources"], 1)
            self.assertEqual(plan["learning"]["ingest_derived"]["observations"], 1)
            self.assertTrue(plan["targets"]["ingest_data"]["exists"])
            self.assertFalse(plan["drop_directory_touched"])

            result = reset.apply_reset(plan)
            quarantine = Path(result["quarantine_dir"])
            self.assertTrue((quarantine / "ingest_data" / "ingest.sqlite3").is_file())
            self.assertTrue((quarantine / "ingest_legacy_staging" / "legacy.bin").is_file())
            self.assertTrue((quarantine / "receipt_sandbox" / "receipts.sqlite3").is_file())
            self.assertEqual(
                (quarantine / "ingest_projection_db").read_bytes(),
                b"old-native-projection-ledger",
            )
            self.assertFalse(projection.exists())
            self.assertTrue((quarantine / "learning-fabric.pre-reset.sqlite3").is_file())
            self.assertTrue((quarantine / "reset-manifest.json").is_file())

            self.assertTrue((data_root / "ingest" / "data").is_dir())
            self.assertEqual(list((data_root / "ingest" / "data").iterdir()), [])
            self.assertFalse(
                (data_root / "ingest" / "staging").exists(),
                "legacy /staging bind root should be retired after quarantine",
            )
            self.assertTrue((data_root / "receipt-sandbox").is_dir())
            self.assertEqual(list((data_root / "receipt-sandbox").iterdir()), [])

            self.assertEqual((connector / "connector.sqlite3").read_bytes(), b"preserve-me")
            self.assertEqual(identity.read_bytes(), b"preserve-identity")

            c = sqlite3.connect(learning)
            try:
                sources = c.execute(
                    "SELECT source_kind,source_ref FROM sources ORDER BY source_kind"
                ).fetchall()
                observations = c.execute(
                    "SELECT observation_id FROM observations ORDER BY observation_id"
                ).fetchall()
                reviews = c.execute(
                    "SELECT review_id FROM observation_reviews ORDER BY review_id"
                ).fetchall()
            finally:
                c.close()
            self.assertEqual(sources, [("manual_note", "note-1")])
            self.assertEqual(observations, [("obs-manual",)])
            self.assertEqual(reviews, [("rev-manual",)])
            self.assertEqual(result["learning_purged"]["sources"], 1)
            self.assertEqual(result["learning_purged"]["observations"], 1)
            self.assertEqual(result["learning_purged"]["reviews"], 1)

            manifest = json.loads(
                (quarantine / "reset-manifest.json").read_text(encoding="utf-8")
            )
            self.assertTrue(manifest["applied"])
            self.assertFalse(manifest["drop_directory_touched"])

    def test_unraid_wrapper_requires_explicit_apply_confirmation_and_full_backup(self):
        text = RESET_SH.read_text(encoding="utf-8")
        self.assertIn('--apply --confirm RESET-INGEST', text)
        self.assertIn('"$SCRIPT_DIR/backup.sh"', text)
        self.assertIn('stop msc-secure-connector master-system msc-ingest-node msc-receipt-sandbox', text)
        self.assertIn('chown -R 10001:10001 "$MSC_DATA_ROOT/ingest/data"', text)
        self.assertIn('chown -R 10002:10002', text)
        self.assertNotIn("rm -rf", text)


if __name__ == "__main__":
    unittest.main()
