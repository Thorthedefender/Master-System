import importlib.util
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "ops" / "ingest" / "reset_ingest_state.py"
SPEC = importlib.util.spec_from_file_location("reset_ingest_state", SCRIPT)
reset = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(reset)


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
                "src-ingest",
                "ingest_artifact",
                "art-old",
                None,
                "image",
                "a" * 64,
                "owner",
                "registered",
                json.dumps({"relative_path": "old.jpg"}),
                "now",
                "now",
            ),
            (
                "src-manual",
                "manual_note",
                "manual-1",
                None,
                "text",
                None,
                "owner",
                "registered",
                json.dumps({"title": "keep me"}),
                "now",
                "now",
            ),
        ]
        con.executemany(
            """
            INSERT INTO sources(
                source_id,source_kind,source_ref,person_id,modality,
                content_sha256,authorization_scope,status,metadata_json,
                created_at,updated_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
            """,
            rows,
        )
        con.execute(
            "INSERT INTO source_people VALUES(?,?,?,?)",
            ("src-ingest", "Thor", "related", "now"),
        )
        con.execute(
            "INSERT INTO observations VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                "obs-ingest",
                "src-ingest",
                "image.visual",
                "{}",
                0.5,
                "inferred",
                "legacy",
                "approved",
                "now",
                "now",
            ),
        )
        con.execute(
            "INSERT INTO observation_reviews VALUES(?,?,?,?,?,?)",
            ("rev-ingest", "obs-ingest", "approved", "owner", "", "now"),
        )
        con.execute(
            "INSERT INTO observations VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                "obs-manual",
                "src-manual",
                "note.fact",
                '"keep"',
                1.0,
                "observed",
                "owner",
                "approved",
                "now",
                "now",
            ),
        )


def create_ingest_db(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as con:
        con.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY)")
        con.execute("CREATE TABLE artifacts(id TEXT PRIMARY KEY)")
        con.execute("CREATE TABLE events(seq INTEGER PRIMARY KEY)")
        con.execute("INSERT INTO jobs VALUES('job-old')")
        con.execute("INSERT INTO artifacts VALUES('art-old')")
        con.execute("INSERT INTO events VALUES(1)")


class IngestResetTests(unittest.TestCase):
    def test_plan_is_non_destructive_and_scoped(self):
        with tempfile.TemporaryDirectory(prefix="msc-reset-") as td:
            root = Path(td) / "msc"
            ingest_data = root / "ingest" / "data"
            ingest_staging = root / "ingest" / "staging"
            ingest_staging.mkdir(parents=True)
            (ingest_staging / "stale.bin").write_bytes(b"stale")
            create_ingest_db(ingest_data / "ingest.sqlite3")
            create_learning_db(root / "master" / "learning-fabric.sqlite3")

            plan = reset.build_plan(root)
            self.assertEqual(plan["mode"], "dry-run")
            self.assertEqual(plan["before"]["ingest_tables"]["jobs"], 1)
            self.assertEqual(plan["before"]["learning_ingest"]["ingest_sources"], 1)
            self.assertTrue((ingest_data / "ingest.sqlite3").is_file())
            self.assertTrue((ingest_staging / "stale.bin").is_file())

    def test_apply_moves_ingest_state_backs_up_learning_and_preserves_non_ingest_learning(self):
        with tempfile.TemporaryDirectory(prefix="msc-reset-") as td:
            root = Path(td) / "msc"
            ingest_data = root / "ingest" / "data"
            ingest_staging = root / "ingest" / "staging"
            ingest_staging.mkdir(parents=True)
            (ingest_staging / "stale.bin").write_bytes(b"stale")
            create_ingest_db(ingest_data / "ingest.sqlite3")
            learning_db = root / "master" / "learning-fabric.sqlite3"
            create_learning_db(learning_db)

            result = reset.apply_reset(
                root,
                confirm=reset.CONFIRM_TOKEN,
                stamp="20260927T000000Z",
            )
            backup_dir = Path(result["backup_dir"])
            self.assertTrue((backup_dir / "ingest" / "data" / "ingest.sqlite3").is_file())
            self.assertTrue((backup_dir / "ingest" / "staging" / "stale.bin").is_file())
            self.assertTrue((backup_dir / "master" / "learning-fabric.sqlite3").is_file())
            self.assertTrue((backup_dir / "reset-manifest.json").is_file())

            self.assertTrue(ingest_data.is_dir())
            self.assertTrue(ingest_staging.is_dir())
            self.assertEqual(list(ingest_data.iterdir()), [])
            self.assertEqual(list(ingest_staging.iterdir()), [])

            with sqlite3.connect(learning_db) as con:
                kinds = {
                    row[0]
                    for row in con.execute("SELECT source_kind FROM sources").fetchall()
                }
                self.assertEqual(kinds, {"manual_note"})
                observations = {
                    row[0]
                    for row in con.execute("SELECT observation_id FROM observations").fetchall()
                }
                self.assertEqual(observations, {"obs-manual"})

            backup_counts = reset.learning_ingest_counts(
                backup_dir / "master" / "learning-fabric.sqlite3"
            )
            self.assertEqual(backup_counts["ingest_sources"], 1)
            live_counts = reset.learning_ingest_counts(learning_db)
            self.assertEqual(live_counts["ingest_sources"], 0)

    def test_apply_requires_explicit_confirmation(self):
        with tempfile.TemporaryDirectory(prefix="msc-reset-") as td:
            with self.assertRaisesRegex(ValueError, "RESET-INGEST"):
                reset.apply_reset(Path(td), confirm="nope")


if __name__ == "__main__":
    unittest.main()
