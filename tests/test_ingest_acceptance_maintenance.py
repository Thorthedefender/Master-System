import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from ops.maintenance.msc_ingest_acceptance import inspect_latest_project


class IngestAcceptanceMaintenanceTests(unittest.TestCase):
    def _seed(
        self,
        root: Path,
        *,
        project: str = "Generic Import",
        auto_stage: bool = False,
        workflow_state: str = "completed",
        workflow_stage: str = "verified",
        artifact_count: int = 2,
        learning_sources: int = 2,
        memory_sources: int = 2,
        content_artifacts: int = 0,
        memory_content_sources: int | None = None,
        person_candidate_artifacts: int = 0,
        identity_mention_artifacts: int | None = None,
        world_sources: int | None = None,
        core_complete: int = 2,
        external_delivered: int = 0,
        receipts: int = 0,
    ) -> None:
        ingest = root / "ingest" / "data"
        ingest.mkdir(parents=True)
        ingest_db = ingest / "ingest.sqlite3"

        job_status = "STAGED" if auto_stage else "APPROVED"
        job_disposition = (
            "AUTO_STAGE"
            if auto_stage
            else "APPROVED_FOR_DOWNSTREAM_IMPORT"
        )
        artifact_status = "STAGED" if auto_stage else "APPROVED"
        artifact_disposition = job_disposition
        memory_content_sources = (
            content_artifacts
            if memory_content_sources is None
            else memory_content_sources
        )
        identity_mention_artifacts = (
            person_candidate_artifacts
            if identity_mention_artifacts is None
            else identity_mention_artifacts
        )
        world_sources = artifact_count if world_sources is None else world_sources
        summary = {
            "artifact_count": artifact_count,
            "approved_count": 0 if auto_stage else artifact_count,
            "auto_stage_count": artifact_count if auto_stage else 0,
            "review_required_count": 0,
            "quarantine_count": 0,
        }

        with sqlite3.connect(ingest_db) as con:
            con.executescript(
                """
                CREATE TABLE jobs(
                    id TEXT PRIMARY KEY,
                    source_name TEXT,
                    source_project TEXT,
                    status TEXT,
                    disposition TEXT,
                    summary_json TEXT,
                    created_at TEXT
                );
                CREATE TABLE artifacts(
                    id TEXT PRIMARY KEY,
                    job_id TEXT,
                    status TEXT,
                    disposition TEXT,
                    metadata_json TEXT
                );
                CREATE TABLE artifact_workflow(
                    artifact_id TEXT PRIMARY KEY,
                    job_id TEXT,
                    stage TEXT,
                    work_state TEXT,
                    pass_no INTEGER,
                    recycle_count INTEGER,
                    max_recycles INTEGER
                );
                CREATE TABLE delivery_attempts(
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT,
                    artifact_id TEXT,
                    status TEXT,
                    receipt_id TEXT
                );
                """
            )
            con.execute(
                "INSERT INTO jobs VALUES(?,?,?,?,?,?,?)",
                (
                    "ing-acceptance",
                    "generic-import.zip",
                    project,
                    job_status,
                    job_disposition,
                    json.dumps(summary),
                    "2026-09-27T00:00:00Z",
                ),
            )
            con.executemany(
                "INSERT INTO artifacts VALUES(?,?,?,?,?)",
                [
                    (
                        f"art-{idx + 1}",
                        "ing-acceptance",
                        artifact_status,
                        artifact_disposition,
                        json.dumps({
                            "content_analysis": {
                                **({
                                    "document_candidate": {
                                        "text": f"Extracted content {idx + 1}",
                                        "authoritative": False,
                                    }
                                } if idx < content_artifacts else {}),
                                **({
                                    "person_candidates": [{
                                        "raw_text": f"Person {idx + 1}",
                                        "relationship_role": "author",
                                        "confidence": 0.86,
                                    }]
                                } if idx < person_candidate_artifacts else {}),
                            }
                        }),
                    )
                    for idx in range(artifact_count)
                ],
            )
            con.executemany(
                "INSERT INTO artifact_workflow VALUES(?,?,?,?,?,?,?)",
                [
                    (
                        f"art-{idx + 1}",
                        "ing-acceptance",
                        workflow_stage,
                        workflow_state,
                        1,
                        0,
                        3,
                    )
                    for idx in range(artifact_count)
                ],
            )
            for idx in range(external_delivered):
                con.execute(
                    """
                    INSERT INTO delivery_attempts(
                        job_id,artifact_id,status,receipt_id
                    ) VALUES(?,?,?,?)
                    """,
                    (
                        "ing-acceptance",
                        f"art-{idx + 1}",
                        "DELIVERED",
                        f"receipt-{idx + 1}",
                    ),
                )

        learning_db = root / "master" / "learning-fabric.sqlite3"
        learning_db.parent.mkdir(parents=True)
        with sqlite3.connect(learning_db) as con:
            con.execute(
                """
                CREATE TABLE sources(
                    source_id TEXT,
                    source_kind TEXT,
                    source_ref TEXT,
                    status TEXT,
                    metadata_json TEXT
                )
                """
            )
            for idx in range(learning_sources):
                con.execute(
                    "INSERT INTO sources VALUES(?,?,?,?,?)",
                    (
                        f"src-{idx + 1}",
                        "ingest_artifact",
                        f"art-{idx + 1}",
                        "registered",
                        json.dumps({"job_id": "ing-acceptance"}),
                    ),
                )

        memory_db = root / "master" / "memory-fabric.sqlite3"
        with sqlite3.connect(memory_db) as con:
            con.execute(
                """
                CREATE TABLE memories(
                    memory_id TEXT,
                    source_kind TEXT,
                    source_ref TEXT,
                    kind TEXT,
                    status TEXT
                )
                """
            )
            for idx in range(memory_sources):
                con.execute(
                    "INSERT INTO memories VALUES(?,?,?,?,?)",
                    (
                        f"memory-{idx + 1}",
                        "ingest_artifact",
                        f"art-{idx + 1}",
                        "provenance",
                        "active",
                    ),
                )
            for idx in range(memory_content_sources):
                con.execute(
                    "INSERT INTO memories VALUES(?,?,?,?,?)",
                    (
                        f"memory-content-{idx + 1}",
                        "ingest_artifact_content",
                        f"art-{idx + 1}",
                        "semantic",
                        "active",
                    ),
                )

        world_db = root / "master" / "world-model.sqlite3"
        with sqlite3.connect(world_db) as con:
            con.execute(
                """
                CREATE TABLE world_entities(
                    entity_id TEXT,
                    kind TEXT,
                    name TEXT,
                    state_json TEXT,
                    confidence REAL,
                    salience REAL,
                    source_kind TEXT,
                    source_ref TEXT,
                    created_at TEXT,
                    updated_at TEXT
                )
                """
            )
            for idx in range(world_sources):
                con.execute(
                    "INSERT INTO world_entities VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (
                        f"ingest-artifact:art-{idx + 1}",
                        "source_artifact",
                        f"artifact-{idx + 1}",
                        "{}",
                        1.0,
                        0.62,
                        "ingest_artifact",
                        f"art-{idx + 1}",
                        "2026-09-27T00:00:00Z",
                        "2026-09-27T00:00:00Z",
                    ),
                )

        if person_candidate_artifacts or identity_mention_artifacts:
            identity_db = root / "master" / "human-identity.sqlite3"
            with sqlite3.connect(identity_db) as con:
                con.execute(
                    """
                    CREATE TABLE person_mentions(
                        mention_id TEXT,
                        source_kind TEXT,
                        source_ref TEXT
                    )
                    """
                )
                for idx in range(identity_mention_artifacts):
                    con.execute(
                        "INSERT INTO person_mentions VALUES(?,?,?)",
                        (
                            f"mention-{idx + 1}",
                            "ingest_artifact",
                            f"art-{idx + 1}",
                        ),
                    )

        projection_db = root / "master" / "ingest-projections.sqlite3"
        with sqlite3.connect(projection_db) as con:
            con.execute(
                "CREATE TABLE ingest_evidence(artifact_id TEXT)"
            )
            con.execute(
                """
                CREATE TABLE ingest_projections(
                    artifact_id TEXT,
                    destination TEXT,
                    status TEXT
                )
                """
            )
            for idx in range(core_complete):
                artifact_id = f"art-{idx + 1}"
                con.execute(
                    "INSERT INTO ingest_evidence VALUES(?)",
                    (artifact_id,),
                )
                con.executemany(
                    "INSERT INTO ingest_projections VALUES(?,?,?)",
                    [
                        (artifact_id, "evidence", "stored"),
                        (
                            artifact_id,
                            "learning",
                            "source_registered",
                        ),
                        (
                            artifact_id,
                            "memory_provenance",
                            "stored",
                        ),
                    ],
                )

        if receipts:
            sandbox_db = root / "receipt-sandbox" / "receipts.sqlite3"
            sandbox_db.parent.mkdir(parents=True)
            with sqlite3.connect(sandbox_db) as con:
                con.execute(
                    """
                    CREATE TABLE receipts(
                        seq INTEGER PRIMARY KEY,
                        job_id TEXT,
                        artifact_id TEXT,
                        receipt_id TEXT
                    )
                    """
                )
                for idx in range(receipts):
                    con.execute(
                        "INSERT INTO receipts VALUES(?,?,?,?)",
                        (
                            idx + 1,
                            "ing-acceptance",
                            f"art-{idx + 1}",
                            f"receipt-{idx + 1}",
                        ),
                    )

    def _strict_fixture(self, root):
        self._seed(root, project="Learning Thor")
        db = root / "ingest" / "data" / "ingest.sqlite3"
        with sqlite3.connect(db) as con:
            con.execute("ALTER TABLE jobs ADD COLUMN source_sha256 TEXT")
            con.execute("ALTER TABLE artifacts ADD COLUMN sha256 TEXT")
            con.execute("ALTER TABLE artifacts ADD COLUMN size_bytes INTEGER")
            con.execute("UPDATE jobs SET source_sha256=?", ("a" * 64,))
            for i, digest in ((1, "b" * 64), (2, "c" * 64)):
                con.execute("UPDATE artifacts SET sha256=?,size_bytes=?,metadata_json=? WHERE id=?",
                            (digest, i, json.dumps({"package": {"trusted_package_manifest": True,
                                "project_relative_path": f"source-{i}.txt", "artifact_class": "SOURCE"}}), f"art-{i}"))
        return db, {"project": "Learning Thor", "job_id": "ing-acceptance",
                    "expected_package_sha256": "a" * 64,
                    "corpus_inventory": {"records": [
                        {"path": f"/Learning Thor/source-{i}.txt", "size_bytes": i} for i in (1, 2)]},
                    "independent_hashes": {"source-1.txt": "b" * 64, "source-2.txt": "c" * 64}}

    def test_strict_corpus_exact_job_and_identity(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db, options = self._strict_fixture(root)
            with sqlite3.connect(db) as con:
                con.execute("INSERT INTO jobs(id,source_project,created_at) VALUES(?,?,?)",
                            ("newer", "Learning Thor", "2026-12-15"))
            result = inspect_latest_project(root, **options)
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["job"]["id"], "ing-acceptance")
            self.assertTrue(result["corpus_identity"]["ok"])
            self.assertFalse(result["full_migration_acceptance_certified"])

    def test_strict_corpus_mismatched_artifact_bytes(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db, options = self._strict_fixture(root)
            with sqlite3.connect(db) as con:
                con.execute("UPDATE artifacts SET sha256=? WHERE id='art-2'", ("d" * 64,))
            result = inspect_latest_project(root, **options)
            self.assertFalse(result["ok"])
            self.assertEqual(result["corpus_identity"]["mismatched_source_identities"], 1)

    def test_strict_corpus_duplicate_and_missing_path(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db, options = self._strict_fixture(root)
            with sqlite3.connect(db) as con:
                con.execute("UPDATE artifacts SET metadata_json=? WHERE id='art-2'",
                            (json.dumps({"package": {"trusted_package_manifest": True,
                            "project_relative_path": "source-1.txt"}}),))
            result = inspect_latest_project(root, **options)
            self.assertFalse(result["ok"])
            self.assertEqual(result["corpus_identity"]["duplicate_source_paths"], 1)
            self.assertEqual(result["corpus_identity"]["missing_source_paths"], 1)

    def test_strict_corpus_package_mismatch_and_no_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _, options = self._strict_fixture(root)
            options["expected_package_sha256"] = "f" * 64
            self.assertFalse(inspect_latest_project(root, **options)["ok"])
            options["job_id"] = "absent"
            self.assertFalse(inspect_latest_project(root, **options)["ok"])

    def test_strict_corpus_rejects_incomplete_hash_manifest(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _, options = self._strict_fixture(root)
            options["independent_hashes"].pop("source-2.txt")
            with self.assertRaises(ValueError):
                inspect_latest_project(root, **options)

    def test_strict_corpus_requires_trusted_package_artifacts(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db, options = self._strict_fixture(root)
            with sqlite3.connect(db) as con:
                con.execute("UPDATE artifacts SET metadata_json='{}' WHERE id='art-2'")
            result = inspect_latest_project(root, **options)
            self.assertFalse(result["ok"])
            self.assertEqual(result["corpus_identity"]["untrusted_artifacts"], 1)

    def test_strict_clean_run_requires_completed_workflow_and_native_state(self):
        with tempfile.TemporaryDirectory(
            prefix="msc-ingest-acceptance-"
        ) as td:
            root = Path(td)
            self._seed(root)
            result = inspect_latest_project(
                root,
                project="Generic Import",
            )
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["status"], "COMPLETE")
            self.assertEqual(result["counts"]["artifacts"], 2)
            self.assertEqual(result["counts"]["approved"], 2)
            self.assertEqual(result["counts"]["workflow_completed"], 2)
            self.assertEqual(result["counts"]["workflow_dead_letter"], 0)
            self.assertEqual(result["counts"]["native_core_complete"], 2)
            self.assertEqual(result["counts"]["learning_active_sources"], 2)
            self.assertEqual(result["counts"]["memory_active_provenance"], 2)
            self.assertEqual(result["counts"]["world_source_artifacts"], 2)
            self.assertEqual(result["failures"], [])

    def test_actual_extracted_memory_world_and_people_are_required_when_expected(self):
        with tempfile.TemporaryDirectory(
            prefix="msc-ingest-acceptance-data-"
        ) as td:
            root = Path(td)
            self._seed(
                root,
                content_artifacts=2,
                memory_content_sources=1,
                person_candidate_artifacts=2,
                identity_mention_artifacts=1,
                world_sources=1,
            )
            result = inspect_latest_project(
                root,
                project="Generic Import",
            )
            self.assertFalse(result["ok"])
            self.assertEqual(result["counts"]["artifacts_with_extracted_text"], 2)
            self.assertEqual(result["counts"]["memory_active_extracted_content"], 1)
            self.assertEqual(result["counts"]["world_source_artifacts"], 1)
            self.assertEqual(result["counts"]["artifacts_with_person_candidates"], 2)
            self.assertEqual(result["counts"]["identity_artifacts_with_mentions"], 1)
            self.assertTrue(any(
                "no active extracted-content Memory" in item
                for item in result["failures"]
            ), result)
            self.assertTrue(any(
                "missing World source observations" in item
                for item in result["failures"]
            ), result)
            self.assertTrue(any(
                "no Human Identity mention evidence" in item
                for item in result["failures"]
            ), result)

    def test_auto_stage_operational_mode_accepts_only_verified_completed_work(self):
        with tempfile.TemporaryDirectory(
            prefix="msc-ingest-acceptance-"
        ) as td:
            root = Path(td)
            self._seed(root, auto_stage=True)

            strict = inspect_latest_project(
                root,
                project="Generic Import",
            )
            self.assertFalse(strict["ok"])

            operational = inspect_latest_project(
                root,
                project="Generic Import",
                allow_auto_stage=True,
            )
            self.assertTrue(operational["ok"], operational)
            self.assertEqual(operational["counts"]["approved"], 0)
            self.assertEqual(operational["counts"]["auto_stage"], 2)
            self.assertEqual(
                operational["counts"]["workflow_completed"],
                2,
            )
            self.assertTrue(
                operational["workflow_policy"]["allow_auto_stage"]
            )

    def test_unfinished_workflow_blocks_acceptance_even_when_native_projection_exists(self):
        with tempfile.TemporaryDirectory(
            prefix="msc-ingest-acceptance-"
        ) as td:
            root = Path(td)
            self._seed(
                root,
                workflow_state="active",
                workflow_stage="native_projection",
            )
            result = inspect_latest_project(
                root,
                project="Generic Import",
            )
            self.assertFalse(result["ok"])
            self.assertTrue(
                any(
                    "remain in the active ingest workflow" in item
                    for item in result["failures"]
                ),
                result,
            )

    def test_dead_letter_workflow_blocks_acceptance(self):
        with tempfile.TemporaryDirectory(
            prefix="msc-ingest-acceptance-"
        ) as td:
            root = Path(td)
            self._seed(
                root,
                workflow_state="dead_letter",
                workflow_stage="recycle_limit_reached",
            )
            result = inspect_latest_project(
                root,
                project="Generic Import",
            )
            self.assertFalse(result["ok"])
            self.assertEqual(
                result["counts"]["workflow_dead_letter"],
                2,
            )
            self.assertTrue(
                any(
                    "dead-lettered" in item
                    for item in result["failures"]
                ),
                result,
            )

    def test_missing_learning_or_native_projection_fails_acceptance(self):
        with tempfile.TemporaryDirectory(
            prefix="msc-ingest-acceptance-"
        ) as td:
            root = Path(td)
            self._seed(
                root,
                learning_sources=1,
                core_complete=1,
            )
            result = inspect_latest_project(
                root,
                project="Generic Import",
            )
            self.assertFalse(result["ok"])
            self.assertTrue(
                any(
                    "missing active Learning provenance" in item
                    for item in result["failures"]
                ),
                result,
            )
            self.assertTrue(
                any(
                    "missing required native Evidence/Learning/Memory projection"
                    in item
                    for item in result["failures"]
                ),
                result,
            )

    def test_large_job_acceptance_chunks_exact_artifact_queries(self):
        with tempfile.TemporaryDirectory(
            prefix="msc-ingest-acceptance-large-"
        ) as td:
            root = Path(td)
            artifact_count = 1105
            self._seed(
                root,
                artifact_count=artifact_count,
                learning_sources=artifact_count,
                memory_sources=artifact_count,
                core_complete=artifact_count,
            )
            result = inspect_latest_project(
                root,
                project="Generic Import",
            )
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["status"], "COMPLETE")
            self.assertEqual(
                result["counts"]["artifacts"],
                artifact_count,
            )
            self.assertEqual(
                result["counts"]["workflow_completed"],
                artifact_count,
            )
            self.assertEqual(
                result["counts"]["native_core_complete"],
                artifact_count,
            )

    def test_native_domain_review_is_scoped_to_current_job_artifacts(self):
        with tempfile.TemporaryDirectory(
            prefix="msc-ingest-acceptance-native-review-"
        ) as td:
            root = Path(td)
            self._seed(root)
            financial_db = root / "master" / "financial-node.sqlite3"
            with sqlite3.connect(financial_db) as con:
                con.execute(
                    """
                    CREATE TABLE ingest_artifact_candidates(
                        candidate_id TEXT PRIMARY KEY,
                        artifact_id TEXT NOT NULL,
                        status TEXT NOT NULL,
                        source_state TEXT NOT NULL
                    )
                    """
                )
                con.executemany(
                    "INSERT INTO ingest_artifact_candidates VALUES(?,?,?,?)",
                    [
                        (
                            "candidate-current",
                            "art-1",
                            "pending",
                            "active",
                        ),
                        (
                            "candidate-historical",
                            "art-historical",
                            "pending",
                            "active",
                        ),
                    ],
                )

            review = inspect_latest_project(
                root,
                project="Generic Import",
            )
            self.assertTrue(review["ok"], review)
            self.assertEqual(
                review["status"],
                "COMPLETE_WITH_ATTENTION",
            )
            self.assertEqual(
                review["counts"]["native_domain_candidates_pending"],
                1,
            )
            self.assertEqual(
                review["counts"][
                    "native_domain_candidates_pending_by_domain"
                ]["financial"],
                1,
            )
            self.assertTrue(
                any(
                    "native domain candidate" in item
                    for item in review["attention"]
                ),
                review,
            )

            with sqlite3.connect(financial_db) as con:
                con.execute(
                    """
                    UPDATE ingest_artifact_candidates
                    SET status='approved'
                    WHERE artifact_id='art-1'
                    """
                )

            historical_only = inspect_latest_project(
                root,
                project="Generic Import",
            )
            self.assertTrue(historical_only["ok"], historical_only)
            self.assertEqual(historical_only["status"], "COMPLETE")
            self.assertEqual(
                historical_only["counts"][
                    "native_domain_candidates_pending"
                ],
                0,
            )

    def test_optional_external_delivery_and_receipts_can_be_required(self):
        with tempfile.TemporaryDirectory(
            prefix="msc-ingest-acceptance-"
        ) as td:
            root = Path(td)
            self._seed(
                root,
                external_delivered=2,
                receipts=2,
            )
            result = inspect_latest_project(
                root,
                project="Generic Import",
                require_external=True,
                require_receipts=True,
            )
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["counts"]["external_delivered"], 2)
            self.assertEqual(result["counts"]["receipt_sandbox"], 2)

    def test_receipt_count_match_does_not_prove_artifact_identity(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._seed(root, external_delivered=2, receipts=2)
            with sqlite3.connect(root / "receipt-sandbox" / "receipts.sqlite3") as con:
                con.execute("UPDATE receipts SET artifact_id='unrelated' WHERE artifact_id='art-2'")
            result = inspect_latest_project(root, project="Generic Import", require_receipts=True)
            self.assertFalse(result["ok"], result)
            self.assertEqual(result["counts"]["receipt_sandbox"], 2)
            self.assertIn("receipt artifact identities do not match delivered external artifacts", result["failures"])

    def test_receipt_id_mismatch_blocks_even_matching_artifact_ids(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._seed(root, external_delivered=2, receipts=2)
            with sqlite3.connect(root / "receipt-sandbox" / "receipts.sqlite3") as con:
                con.execute("UPDATE receipts SET receipt_id='unrelated' WHERE artifact_id='art-2'")
            result = inspect_latest_project(root, project="Generic Import", require_receipts=True)
            self.assertFalse(result["ok"], result)
            self.assertIn("receipt IDs do not match recorded delivered artifact receipt IDs", result["failures"])

    def test_duplicate_sandbox_receipt_identity_blocks_exact_acceptance(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._seed(root, external_delivered=2, receipts=2)
            sandbox_db = root / "receipt-sandbox" / "receipts.sqlite3"
            with sqlite3.connect(sandbox_db) as con:
                con.execute("""
                    INSERT INTO receipts(job_id, artifact_id, receipt_id)
                    SELECT job_id, artifact_id, receipt_id
                    FROM receipts WHERE artifact_id='art-2'
                """)
            result = inspect_latest_project(
                root, project="Generic Import", require_receipts=True
            )
            self.assertFalse(result["ok"], result)
            self.assertEqual(result["counts"]["receipt_sandbox"], 2)
            self.assertEqual(result["counts"]["receipt_sandbox_identity_pairs"], 2)
            self.assertEqual(result["counts"]["receipt_sandbox_duplicate_identity_rows"], 1)
            self.assertIn(
                "receipt sandbox has duplicate artifact/receipt identity rows",
                result["failures"],
            )

    def test_legacy_delivery_table_without_receipt_identity_is_explicitly_blocked(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._seed(root, external_delivered=2, receipts=2)
            ingest_db = root / "ingest" / "data" / "ingest.sqlite3"
            with sqlite3.connect(ingest_db) as con:
                con.execute("ALTER TABLE delivery_attempts DROP COLUMN receipt_id")
            optional = inspect_latest_project(root, project="Generic Import")
            self.assertFalse(optional["ok"], optional)
            self.assertIn(
                "2 delivered external handoff(s) have no receipt id",
                optional["failures"],
            )
            self.assertFalse(
                optional["counts"]["external_receipt_identity_columns_available"]
            )
            required = inspect_latest_project(
                root, project="Generic Import", require_receipts=True
            )
            self.assertFalse(required["ok"], required)
            self.assertIn(
                "external delivery receipt identity column is unavailable",
                required["failures"],
            )

    def test_missing_receipt_identity_column_blocks_required_receipts(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._seed(root, external_delivered=2, receipts=2)
            with sqlite3.connect(root / "receipt-sandbox" / "receipts.sqlite3") as con:
                con.execute("ALTER TABLE receipts DROP COLUMN receipt_id")
            result = inspect_latest_project(root, project="Generic Import", require_receipts=True)
            self.assertFalse(result["ok"], result)
            self.assertIn("receipt identity columns or values are unavailable", result["failures"])


if __name__ == "__main__":
    unittest.main()
