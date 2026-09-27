import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.storage.msc_ingest_candidates import (
    ensure_ingest_candidate_schema,
    list_ingest_candidates,
    register_ingest_candidate,
    retire_ingest_candidate,
    review_ingest_candidate,
)


class NativeIngestCandidateLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "candidates.sqlite3"

    def tearDown(self):
        self.temp.cleanup()

    def connect(self):
        con = sqlite3.connect(self.db_path)
        con.row_factory = sqlite3.Row
        return con

    def register(self, artifact_id, payload=None):
        return register_ingest_candidate(
            self.connect,
            prefix="test-ingest",
            artifact_id=artifact_id,
            job_id="job-test",
            source_name="source.json",
            source_project="Generic",
            relative_path=f"{artifact_id}.json",
            artifact_sha256="a" * 64,
            person_id="person-test",
            confidence=0.9,
            payload=payload or {"revision": 1},
        )

    def test_schema_upgrade_adds_source_lifecycle_to_existing_candidate_table(self):
        with self.connect() as con:
            con.executescript(
                """
                CREATE TABLE ingest_artifact_candidates (
                    candidate_id TEXT PRIMARY KEY,
                    artifact_id TEXT NOT NULL UNIQUE,
                    job_id TEXT,
                    source_name TEXT,
                    source_project TEXT,
                    relative_path TEXT NOT NULL,
                    artifact_sha256 TEXT NOT NULL,
                    person_id TEXT,
                    confidence REAL NOT NULL,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    reviewed_by TEXT,
                    review_note TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                INSERT INTO ingest_artifact_candidates VALUES(
                    'candidate-old','artifact-old','job-old','old.json','Old',
                    'old.json','aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',
                    NULL,0.5,'{}','approved','owner-admin','verified',
                    '2026-09-27T00:00:00+00:00','2026-09-27T00:00:00+00:00'
                );
                """
            )

        ensure_ingest_candidate_schema(self.connect)

        with self.connect() as con:
            columns = {
                row["name"]
                for row in con.execute(
                    "PRAGMA table_info(ingest_artifact_candidates)"
                ).fetchall()
            }
            row = con.execute(
                "SELECT * FROM ingest_artifact_candidates WHERE artifact_id='artifact-old'"
            ).fetchone()

        self.assertIn("source_state", columns)
        self.assertIn("source_state_note", columns)
        self.assertIn("source_state_updated_at", columns)
        self.assertEqual(row["source_state"], "active")
        self.assertEqual(row["status"], "approved")
        self.assertEqual(row["reviewed_by"], "owner-admin")

    def test_reroute_preserves_owner_review_and_reactivation_does_not_reopen_it(self):
        ensure_ingest_candidate_schema(self.connect)
        created = self.register("artifact-reviewed", {"revision": 1})
        reviewed = review_ingest_candidate(
            self.connect,
            created["candidate_id"],
            "approved",
            reviewer="owner-admin",
            note="verified",
        )
        self.assertEqual(reviewed["status"], "approved")

        retired = retire_ingest_candidate(
            self.connect,
            "artifact-reviewed",
            "rerouted",
            note="routed elsewhere",
        )
        self.assertEqual(retired["status"], "approved")
        self.assertEqual(retired["reviewed_by"], "owner-admin")
        self.assertEqual(retired["review_note"], "verified")
        self.assertEqual(retired["source_state"], "rerouted")

        reactivated = self.register("artifact-reviewed", {"revision": 2})
        self.assertEqual(reactivated["source_state"], "active")
        self.assertEqual(reactivated["status"], "approved")
        self.assertEqual(reactivated["reviewed_by"], "owner-admin")
        self.assertEqual(reactivated["review_note"], "verified")
        self.assertEqual(reactivated["payload"], {"revision": 1})

    def test_pending_reroute_is_hidden_then_reactivated_and_refreshed(self):
        ensure_ingest_candidate_schema(self.connect)
        self.register("artifact-pending", {"revision": 1})

        retired = retire_ingest_candidate(
            self.connect,
            "artifact-pending",
            "rerouted",
            note="routed elsewhere",
        )
        self.assertEqual(retired["status"], "pending")
        self.assertEqual(retired["source_state"], "rerouted")
        self.assertEqual(
            list_ingest_candidates(self.connect, status="pending"),
            [],
        )
        with self.assertRaisesRegex(ValueError, "source is not active"):
            review_ingest_candidate(
                self.connect,
                retired["candidate_id"],
                "approved",
                reviewer="owner-admin",
            )

        reactivated = self.register("artifact-pending", {"revision": 2})
        self.assertEqual(reactivated["source_state"], "active")
        self.assertEqual(reactivated["status"], "pending")
        self.assertEqual(reactivated["payload"], {"revision": 2})
        pending = list_ingest_candidates(self.connect, status="pending")
        self.assertEqual([item["artifact_id"] for item in pending], ["artifact-pending"])


if __name__ == "__main__":
    unittest.main()
