from __future__ import annotations

import importlib.util
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.identity.msc_identity_store import HumanIdentityStore
from services.system.msc_system_registry import SystemRegistry


ROOT = Path(__file__).resolve().parents[1]
HELPER_PATH = ROOT / "ops" / "maintenance" / "reset_ingest_state.py"
RESET_SH = ROOT / "deploy" / "unraid" / "reset-ingest.sh"
PREFLIGHT_SH = ROOT / "deploy" / "unraid" / "learning-thor-corpus-preflight.sh"

spec = importlib.util.spec_from_file_location("msc_reset_ingest_state", HELPER_PATH)
reset = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(reset)


def make_memory_db(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(path)
    try:
        c.executescript(
            """
            PRAGMA foreign_keys=ON;
            CREATE TABLE memories (
                memory_id TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                subject TEXT NOT NULL,
                content TEXT NOT NULL,
                tags_json TEXT NOT NULL,
                importance REAL NOT NULL,
                confidence REAL NOT NULL,
                salience REAL NOT NULL,
                status TEXT NOT NULL,
                source_kind TEXT,
                source_ref TEXT,
                person_ref TEXT,
                session_ref TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                last_accessed_at TEXT,
                access_count INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE memory_links (
                source_id TEXT NOT NULL,
                target_id TEXT NOT NULL,
                relation TEXT NOT NULL,
                weight REAL NOT NULL,
                evidence TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY(source_id,target_id,relation),
                FOREIGN KEY(source_id) REFERENCES memories(memory_id),
                FOREIGN KEY(target_id) REFERENCES memories(memory_id)
            );
            CREATE TABLE memory_events (
                event_id TEXT PRIMARY KEY,
                event_type TEXT NOT NULL,
                memory_id TEXT,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        c.executemany(
            """
            INSERT INTO memories(
                memory_id,kind,subject,content,tags_json,importance,confidence,
                salience,status,source_kind,source_ref,person_ref,session_ref,
                created_at,updated_at,last_accessed_at,access_count
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            [
                (
                    "mem-ingest", "provenance", "Ingest evidence", "{}",
                    '["ingest","evidence"]', 0.8, 1.0, 0.9, "active",
                    "ingest_artifact", "art-bad", None, None, "t", "t", None, 0,
                ),
                (
                    "mem-manual", "semantic", "Manual memory", "keep me",
                    '["manual"]', 0.9, 1.0, 0.9, "active",
                    "manual", "manual-1", None, None, "t", "t", None, 0,
                ),
            ],
        )
        c.execute(
            """
            INSERT INTO memory_links(
                source_id,target_id,relation,weight,evidence,created_at,updated_at
            ) VALUES(?,?,?,?,?,?,?)
            """,
            ("mem-ingest", "mem-manual", "supports", 0.8, "old ingest evidence", "t", "t"),
        )
        c.executemany(
            "INSERT INTO memory_events VALUES(?,?,?,?,?)",
            [
                ("evt-ingest", "PROVENANCE_ENCODE", "mem-ingest", "{}", "t"),
                ("evt-manual", "ENCODE", "mem-manual", "{}", "t"),
            ],
        )
        c.commit()
    finally:
        c.close()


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
            CREATE TABLE training_candidates (
                observation_id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                reason TEXT NOT NULL,
                metadata_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(observation_id) REFERENCES observations(observation_id) ON DELETE CASCADE
            );
            CREATE TABLE training_candidate_reviews (
                review_id TEXT PRIMARY KEY,
                observation_id TEXT NOT NULL,
                action TEXT NOT NULL,
                reviewer TEXT NOT NULL,
                note TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(observation_id) REFERENCES training_candidates(observation_id) ON DELETE CASCADE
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
        c.executemany(
            "INSERT INTO training_candidates VALUES(?,?,?,?,?,?)",
            [
                ("obs-ingest", "approved", "ingest candidate", "{}", "t", "t"),
                ("obs-manual", "approved", "manual candidate", "{}", "t", "t"),
            ],
        )
        c.executemany(
            "INSERT INTO training_candidate_reviews VALUES(?,?,?,?,?,?)",
            [
                ("train-rev-ingest", "obs-ingest", "approved", "owner", "", "t"),
                ("train-rev-manual", "obs-manual", "approved", "owner", "", "t"),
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
            identity_store = HumanIdentityStore(identity)
            identity_store.create_person(
                "Preserved Person",
                "self",
                person_id="person-preserved",
            )
            identity_store.add_alias(
                "person-preserved",
                "Preserved Alias",
                source="owner_declared",
            )
            ingest_mention = identity_store.register_mention(
                "Historical Ingest Name",
                source_kind="ingest_artifact",
                source_ref="art-bad",
                relationship_role="mentioned",
                confidence=0.7,
            )
            manual_mention = identity_store.register_mention(
                "Manual Reference",
                source_kind="manual_note",
                source_ref="note-manual",
                relationship_role="mentioned",
                confidence=1.0,
            )

            learning = data_root / "master" / "learning-fabric.sqlite3"
            make_learning_db(learning)
            memory = data_root / "master" / "memory-fabric.sqlite3"
            make_memory_db(memory)
            projection = data_root / "master" / "ingest-projections.sqlite3"
            projection.write_bytes(b"old-native-projection-ledger")
            systems = data_root / "master" / "system-registry.sqlite3"
            system_store = SystemRegistry(systems)
            system_store.register_candidate(
                source_project="Learning Thor",
                source_artifact_id="art-bad",
                source_sha256="f" * 64,
                relative_path="engines/old/config.json",
                learning_observation_id="obs-ingest",
                content_analysis={
                    "status": "parsed",
                    "format": "json",
                    "parser": "json",
                    "system_signals": ["engine"],
                    "structure": {
                        "top_level_keys": ["engine"],
                        "key_paths": ["engine", "engine.name"],
                        "safe_scalar_values": {"engine.name": "Old Engine"},
                    },
                    "symbols": {},
                },
            )

            plan = reset.build_plan(data_root, quarantine_root, "20260927T030000Z")
            self.assertEqual(plan["learning"]["ingest_derived"]["sources"], 1)
            self.assertEqual(plan["learning"]["ingest_derived"]["observations"], 1)
            self.assertEqual(plan["learning"]["ingest_derived"]["training_candidates"], 1)
            self.assertEqual(plan["learning"]["ingest_derived"]["training_reviews"], 1)
            self.assertEqual(plan["memory"]["ingest_derived"]["memories"], 1)
            self.assertEqual(plan["memory"]["ingest_derived"]["links"], 1)
            self.assertEqual(plan["memory"]["ingest_derived"]["events"], 1)
            self.assertEqual(plan["identity"]["ingest_derived"]["mentions"], 1)
            self.assertGreaterEqual(plan["identity"]["ingest_derived"]["mention_events"], 1)
            self.assertTrue(plan["targets"]["system_registry_db"]["exists"])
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
            self.assertTrue((quarantine / "memory-fabric.pre-reset.sqlite3").is_file())
            self.assertTrue((quarantine / "human-identity.pre-reset.sqlite3").is_file())
            self.assertTrue((quarantine / "system_registry_db").is_file())
            self.assertFalse(systems.exists())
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
            preserved_identity = HumanIdentityStore(identity)
            self.assertEqual(
                preserved_identity.get_person("person-preserved")["person"]["display_name"],
                "Preserved Person",
            )
            self.assertEqual(
                preserved_identity.get_person("person-preserved")["aliases"][0]["alias"],
                "Preserved Alias",
            )
            remaining_mentions = preserved_identity.list_mentions(limit=50)
            self.assertEqual(
                [item["mention_id"] for item in remaining_mentions],
                [manual_mention["mention_id"]],
            )
            self.assertNotIn(
                ingest_mention["mention_id"],
                {item["mention_id"] for item in remaining_mentions},
            )
            self.assertEqual(result["identity_purged"]["mentions"], 1)
            self.assertGreaterEqual(result["identity_purged"]["mention_events"], 1)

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
                training = c.execute(
                    "SELECT observation_id FROM training_candidates ORDER BY observation_id"
                ).fetchall()
                training_reviews = c.execute(
                    "SELECT review_id FROM training_candidate_reviews ORDER BY review_id"
                ).fetchall()
            finally:
                c.close()
            self.assertEqual(sources, [("manual_note", "note-1")])
            self.assertEqual(observations, [("obs-manual",)])
            self.assertEqual(reviews, [("rev-manual",)])
            self.assertEqual(training, [("obs-manual",)])
            self.assertEqual(training_reviews, [("train-rev-manual",)])
            self.assertEqual(result["learning_purged"]["sources"], 1)
            self.assertEqual(result["learning_purged"]["observations"], 1)
            self.assertEqual(result["learning_purged"]["reviews"], 1)
            self.assertEqual(result["learning_purged"]["training_candidates"], 1)
            self.assertEqual(result["learning_purged"]["training_reviews"], 1)

            c = sqlite3.connect(memory)
            try:
                memories = c.execute(
                    "SELECT memory_id,source_kind,source_ref FROM memories ORDER BY memory_id"
                ).fetchall()
                links = c.execute(
                    "SELECT source_id,target_id FROM memory_links"
                ).fetchall()
                events = c.execute(
                    "SELECT event_id,memory_id FROM memory_events ORDER BY event_id"
                ).fetchall()
            finally:
                c.close()
            self.assertEqual(
                memories,
                [("mem-manual", "manual", "manual-1")],
            )
            self.assertEqual(links, [])
            self.assertEqual(events, [("evt-manual", "mem-manual")])
            self.assertEqual(result["memory_purged"]["memories"], 1)
            self.assertEqual(result["memory_purged"]["links"], 1)
            self.assertEqual(result["memory_purged"]["events"], 1)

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
        self.assertIn('-v "$ROOT:/msc-code:ro"', text)
        self.assertIn('-v "$MSC_DATA_ROOT:/msc-data"', text)
        self.assertIn('-v "$MSC_DATA_ROOT/master:/data"', text)
        self.assertIn('python /msc-code/ops/maintenance/reset_ingest_state.py', text)
        self.assertIn('run --rm --no-deps', text)
        self.assertNotIn('command -v python3', text)
        self.assertNotIn('exec python3', text)
        self.assertNotIn("rm -rf", text)


    def test_learning_thor_preflight_is_containerized_and_read_only(self):
        text = PREFLIGHT_SH.read_text(encoding="utf-8")
        self.assertIn("run --rm --no-deps", text)
        self.assertIn('-v "$ROOT:/msc-code:ro"', text)
        self.assertIn('-v "$MSC_DATA_ROOT/master:/data:ro"', text)
        self.assertIn('-v "$ZIP_PATH:/private-corpus/learning-thor.zip:ro"', text)
        # The preflight runs source-lock and migration tests before the
        # private corpus fixture using a shell argument array (one token per line).
        for token in (
            "python -m unittest",
            "tests.test_learning_thor_source_inventory",
            "tests.test_learning_thor_migration",
            "tests.ingest.test_learning_thor_external_corpus",
        ):
            self.assertIn(token, text)
        self.assertLess(
            text.index("tests.test_learning_thor_migration"),
            text.index("tests.ingest.test_learning_thor_external_corpus"),
        )
        self.assertNotIn("command -v python3", text)
        self.assertNotIn("rm -rf", text)


if __name__ == "__main__":
    unittest.main()
