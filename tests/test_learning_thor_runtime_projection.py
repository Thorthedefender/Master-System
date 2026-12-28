import tempfile
import unittest
from pathlib import Path

import server_runtime
from services.ingest.msc_ingest_projection_store import IngestProjectionStore
from services.relational.msc_relational_calibration_store import RelationalCalibrationStore
from services.relational.msc_relational_runtime import RelationalRuntimeController
from services.migrations.msc_migration_store import MigrationStore
from services.projects.msc_project_registry import ProjectRegistry
from services.migrations.msc_learning_thor_replay import (
    materialize_learning_thor_replay_candidate,
)


class LearningThorReplayProjectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.original_relational = server_runtime.RELATIONAL_STORE
        self.original_projection = server_runtime.INGEST_PROJECTION_STORE
        self.original_migration = server_runtime.MIGRATION_STORE
        self.original_runtime = server_runtime.RELATIONAL_RUNTIME
        self.original_projects = server_runtime.PROJECT_REGISTRY
        server_runtime.RELATIONAL_STORE = RelationalCalibrationStore(
            root / "relational.sqlite3"
        )
        server_runtime.INGEST_PROJECTION_STORE = IngestProjectionStore(
            root / "projection.sqlite3"
        )
        server_runtime.MIGRATION_STORE = MigrationStore(
            root / "migration.sqlite3"
        )
        server_runtime.RELATIONAL_RUNTIME = RelationalRuntimeController(
            server_runtime.RELATIONAL_STORE
        )
        server_runtime.PROJECT_REGISTRY = ProjectRegistry(
            root / "projects.sqlite3"
        )

    def tearDown(self):
        server_runtime.RELATIONAL_STORE = self.original_relational
        server_runtime.INGEST_PROJECTION_STORE = self.original_projection
        server_runtime.MIGRATION_STORE = self.original_migration
        server_runtime.RELATIONAL_RUNTIME = self.original_runtime
        server_runtime.PROJECT_REGISTRY = self.original_projects
        self.temp.cleanup()

    @staticmethod
    def artifact(artifact_class: str) -> dict:
        return {
            "id": "art-learning-thor-replay",
            "job_id": "job-learning-thor-replay",
            "relative_path": "Thor-Ellie Timeline 2026-09-15.md",
            "sha256": "a" * 64,
            "confidence": 0.99,
            "status": "STAGED",
            "disposition": "AUTO_STAGE",
            "domain": "timeline",
            "artifact_type": "timeline_or_event_data",
            "metadata": {
                "package": {
                    "trusted_package_manifest": True,
                    "artifact_class": artifact_class,
                    "source_tier": "TIMELINE_DERIVED_FROM_TIER1",
                    "era": "CURRENT_HOUSE_C_POST_BREAKUP",
                    "raw_source": False,
                    "related_person_refs": ["Thor", "Els"],
                    "canonical_reference_paths": [],
                    "evidence_credit": "eligible_once",
                }
            },
        }

    def test_learning_thor_timeline_cross_projects_without_rerouting(self):
        artifact = self.artifact("CURRENT_TIMELINE")
        candidate = (
            server_runtime._project_learning_thor_relational_replay_candidate(
                {
                    "id": artifact["job_id"],
                    "source_name": "Learning Thor.zip",
                    "source_project": "Learning Thor",
                },
                artifact,
                canonical_primary_person_id=None,
                canonical_person_ids=["person-thor", "person-counterpart"],
                identity_mentions=[],
                content_analysis={
                    "status": "parsed",
                    "format": "markdown",
                    "parser": "text",
                },
                projection_fingerprint="fingerprint-1",
            )
        )
        self.assertIsNotNone(candidate)
        self.assertEqual(candidate["status"], "pending")
        payload = candidate["payload"]
        self.assertEqual(
            payload["schema"],
            "MSC-LEARNING-THOR-RELATIONAL-REPLAY-CANDIDATE-1.0",
        )
        self.assertEqual(payload["replay_role"], "timeline_replay")
        self.assertFalse(
            payload["migration_semantics"]["primary_ingest_route_changed"]
        )
        self.assertFalse(
            payload["migration_semantics"]["historical_state_auto_applied"]
        )
        self.assertFalse(
            payload["migration_semantics"]["wall_values_auto_applied"]
        )
        self.assertFalse(
            payload["migration_semantics"]["calibration_auto_applied"]
        )

        state = server_runtime.INGEST_PROJECTION_STORE.artifact_state(
            artifact["id"]
        )
        projections = {
            item["destination"]: item
            for item in state["projections"]
        }
        self.assertEqual(
            projections["learning_thor_relational_replay"]["status"],
            "candidate_ready_for_owner_review",
        )
        self.assertEqual(
            projections["relational_candidate"]["status"],
            "candidate_ready_for_owner_review",
        )

    def test_calibration_is_review_candidate_not_numeric_state_write(self):
        artifact = self.artifact("CALIBRATION")
        artifact["relative_path"] = "Calibration/LT-MUAC-0.3_R6.json"
        candidate = (
            server_runtime._project_learning_thor_relational_replay_candidate(
                {
                    "id": artifact["job_id"],
                    "source_name": "Learning Thor.zip",
                    "source_project": "Learning Thor",
                },
                artifact,
                canonical_primary_person_id=None,
                canonical_person_ids=[],
                identity_mentions=[],
                content_analysis={"status": "parsed", "format": "json"},
                projection_fingerprint="fingerprint-2",
            )
        )
        self.assertEqual(candidate["payload"]["replay_role"], "calibration_review")
        self.assertFalse(
            candidate["payload"]["migration_semantics"][
                "calibration_auto_applied"
            ]
        )
        relational = server_runtime.RELATIONAL_STORE.state(limit=20)
        self.assertEqual(relational["summary"]["relations"], 0)
        self.assertEqual(relational["summary"]["events"], 0)
        self.assertEqual(relational["summary"]["snapshots"], 0)

    def test_approved_replay_materializes_evidence_only(self):
        relation = server_runtime.RELATIONAL_STORE.create_relation(
            person_a_id="person-thor",
            person_b_id="person-ellie",
            label="Learning Thor",
            actor="owner-admin",
        )
        candidate = {
            "candidate_id": "rel-ingest-materialize",
            "artifact_id": "art-materialize",
            "job_id": "job-materialize",
            "source_name": "Learning Thor.zip",
            "source_project": "Learning Thor",
            "relative_path": "Thor-Ellie Timeline 2026-09-15.md",
            "artifact_sha256": "d" * 64,
            "confidence": 0.99,
            "status": "approved",
            "updated_at": "2026-09-28T12:00:00+00:00",
            "payload": {
                "schema": "MSC-LEARNING-THOR-RELATIONAL-REPLAY-CANDIDATE-1.0",
                "artifact_class": "CURRENT_TIMELINE",
                "replay_role": "timeline_replay",
                "source_tier": "TIMELINE_DERIVED_FROM_TIER1",
                "event_date_from_path": "2026-09-15",
                "era": "CURRENT_HOUSE_C_POST_BREAKUP",
                "raw_source": False,
                "evidence_credit": "eligible_once",
                "canonical_reference_paths": [],
                "source_person_labels": ["Thor", "Els"],
            },
        }

        class MigrationBinding:
            @staticmethod
            def learning_thor_project_binding_for_job(job_id):
                self.assertEqual(job_id, "job-materialize")
                return {
                    "plan_id": "migration-test",
                    "relation_id": relation["relation_id"],
                    "actor_person_id": "person-thor",
                    "counterpart_person_id": "person-ellie",
                    "bound": True,
                }

        materialized = materialize_learning_thor_replay_candidate(
            candidate,
            migration_store=MigrationBinding(),
            relational_store=server_runtime.RELATIONAL_STORE,
            actor="owner-admin",
        )
        self.assertEqual(materialized["status"], "materialized_evidence")
        self.assertTrue(materialized["writes"]["evidence_event"])
        self.assertFalse(materialized["writes"]["wall_state"])
        self.assertFalse(materialized["writes"]["calibration_state"])
        self.assertFalse(materialized["writes"]["forecast"])

        state = server_runtime.RELATIONAL_STORE.state(
            relation["relation_id"],
            limit=20,
        )
        self.assertEqual(state["summary"]["events"], 1)
        self.assertEqual(state["summary"]["snapshots"], 0)
        event = state["events"][0]
        self.assertEqual(event["event_origin"], "migrated_legacy_source")
        self.assertEqual(event["source_tier"], "tier3")
        self.assertEqual(
            event["event_time"],
            "2026-09-15T00:00:00-05:00",
        )
        self.assertEqual(event["actor_person_id"], "person-thor")
        self.assertEqual(event["target_person_id"], "person-ellie")

        again = materialize_learning_thor_replay_candidate(
            candidate,
            migration_store=MigrationBinding(),
            relational_store=server_runtime.RELATIONAL_STORE,
            actor="owner-admin",
        )
        self.assertTrue(again["deduplicated"])
        state = server_runtime.RELATIONAL_STORE.state(
            relation["relation_id"],
            limit=20,
        )
        self.assertEqual(state["summary"]["events"], 1)

    def test_approved_replay_without_source_time_waits_instead_of_guessing(self):
        relation = server_runtime.RELATIONAL_STORE.create_relation(
            person_a_id="person-thor",
            person_b_id="person-ellie",
            label="Learning Thor",
            actor="owner-admin",
        )
        candidate = {
            "candidate_id": "rel-ingest-no-time",
            "artifact_id": "art-no-time",
            "job_id": "job-no-time",
            "source_name": "Learning Thor.zip",
            "source_project": "Learning Thor",
            "relative_path": "Calibration/LT-MUAC-0.3_R6.json",
            "artifact_sha256": "e" * 64,
            "confidence": 0.99,
            "status": "approved",
            "updated_at": "2026-09-28T12:00:00+00:00",
            "payload": {
                "schema": "MSC-LEARNING-THOR-RELATIONAL-REPLAY-CANDIDATE-1.0",
                "artifact_class": "CALIBRATION",
                "replay_role": "calibration_review",
                "source_tier": "TIER2_DERIVED",
                "event_date_from_path": None,
            },
        }

        class MigrationBinding:
            @staticmethod
            def learning_thor_project_binding_for_job(job_id):
                return {
                    "plan_id": "migration-test",
                    "relation_id": relation["relation_id"],
                    "actor_person_id": "person-thor",
                    "counterpart_person_id": "person-ellie",
                    "bound": True,
                }

        result = materialize_learning_thor_replay_candidate(
            candidate,
            migration_store=MigrationBinding(),
            relational_store=server_runtime.RELATIONAL_STORE,
            actor="owner-admin",
        )
        self.assertEqual(result["status"], "waiting_source_time")
        self.assertFalse(result["materialized"])
        state = server_runtime.RELATIONAL_STORE.state(
            relation["relation_id"],
            limit=20,
        )
        self.assertEqual(state["summary"]["events"], 0)
        self.assertEqual(state["summary"]["snapshots"], 0)

    def test_learning_thor_runtime_bootstrap_is_gated_and_deduplicated(self):
        relation = server_runtime.RELATIONAL_STORE.create_relation(
            person_a_id="person-thor",
            person_b_id="person-ellie",
            label="Learning Thor",
            actor="owner-admin",
        )
        server_runtime.RELATIONAL_STORE.record_event(
            relation_id=relation["relation_id"],
            source_kind="learning_thor_ingest_artifact",
            source_ref="art-runtime-bootstrap",
            source_revision_id="f" * 64,
            evidence_unit_id="art-runtime-bootstrap",
            event_time="2026-09-15",
            available_to_engine_at="2026-09-28T12:00:00+00:00",
            event_timezone="America/Chicago",
            source_tier="tier1",
            modality="document",
            summary="Approved Learning Thor source evidence",
            event_origin="migrated_legacy_source",
            actor_person_id="person-thor",
            target_person_id="person-ellie",
            actor="owner-admin",
        )

        plan = {
            "plan_id": "migration-runtime-test",
            "migration_type": "learning_thor",
            "status": "running",
            "bundle": {
                "project": {
                    "schema": "MSC-LEARNING-THOR-PROJECT-BLUEPRINT-1.0",
                    "project_id": "learning-thor",
                    "gaps": [],
                }
            },
            "targets": [
                {
                    "target_kind": "ingest_job",
                    "target_ref": "job-runtime-test",
                    "metadata": {},
                },
                {
                    "target_kind": "relational_project",
                    "target_ref": relation["relation_id"],
                    "metadata": {
                        "actor_person_id": "person-thor",
                        "counterpart_person_id": "person-ellie",
                    },
                },
            ],
        }

        class StubMigrationStore:
            def get_plan(self, plan_id):
                self.assert_plan(plan_id)
                return plan

            @staticmethod
            def assert_plan(plan_id):
                if plan_id != "migration-runtime-test":
                    raise KeyError(plan_id)

            def learning_thor_project_binding_for_job(self, job_id):
                if job_id != "job-runtime-test":
                    return None
                return {
                    "plan_id": plan["plan_id"],
                    "relation_id": relation["relation_id"],
                    "actor_person_id": "person-thor",
                    "counterpart_person_id": "person-ellie",
                    "bound": True,
                }

            def record_learning_thor_runtime_bootstrap(
                self,
                plan_id,
                actor,
                runtime,
            ):
                self.assert_plan(plan_id)
                run = runtime["run"]
                plan["targets"].append(
                    {
                        "target_kind": "relational_runtime_run",
                        "target_ref": run["run_id"],
                        "metadata": {
                            "relation_id": run["relation_id"],
                            "status": run["status"],
                            "local_date": run["local_date"],
                            "mode": run["mode"],
                        },
                    }
                )
                return plan

        server_runtime.PROJECT_REGISTRY.register_project(
            project_id="learning-thor",
            title="Learning Thor",
            project_kind="chatgpt_project_migration",
            source_migration_plan_id=plan["plan_id"],
            primary_relation_id=relation["relation_id"],
            actor="owner-admin",
        )
        for state_kind, schema, artifact_id in (
            (
                "legacy_current_heads",
                "LT-GE-CURRENT-HEADS-1.1",
                "art-current-heads",
            ),
            (
                "legacy_eod_close",
                "LT-GE-EOD-CLOSE-1.2",
                "art-eod-close",
            ),
        ):
            server_runtime.PROJECT_REGISTRY.materialize_historical_state(
                "learning-thor",
                state_kind=state_kind,
                source_artifact_id=artifact_id,
                source_sha256=("a" if state_kind == "legacy_current_heads" else "b") * 64,
                source_schema=schema,
                effective_date="2026-09-24",
                payload={
                    "schema": schema,
                    "date": "2026-09-24",
                },
                metadata={
                    "promoted_to_live_runtime": False,
                },
                actor="owner-admin",
            )

        previous = server_runtime.MIGRATION_STORE
        previous_verify = server_runtime.RELATIONAL_RUNTIME.verify_consistency
        server_runtime.MIGRATION_STORE = StubMigrationStore()
        try:
            server_runtime.RELATIONAL_RUNTIME.verify_consistency = (
                lambda relation_id, run_id=None: {
                    "ok": False,
                    "relation_id": relation_id,
                    "run_id": run_id,
                    "errors": ["forced_runtime_failure"],
                }
            )
            failed = server_runtime.start_learning_thor_project_runtime(
                plan["plan_id"],
                actor="owner-admin",
                local_date="2026-09-28",
            )
            self.assertFalse(failed["ok"])
            self.assertFalse(failed["deduplicated"])
            self.assertTrue(failed["retryable"])
            self.assertEqual(failed["status"], "FAIL")
            self.assertIn("forced_runtime_failure", failed["error"])
            self.assertEqual(
                plan["targets"][-1]["metadata"]["status"],
                "FAIL",
            )

            server_runtime.RELATIONAL_RUNTIME.verify_consistency = previous_verify
            first = server_runtime.start_learning_thor_project_runtime(
                plan["plan_id"],
                actor="owner-admin",
                local_date="2026-09-28",
            )
            self.assertTrue(first["ok"])
            self.assertFalse(first["deduplicated"])
            self.assertFalse(first["retryable"])
            self.assertEqual(first["status"], "PASS")
            self.assertNotEqual(first["run_id"], failed["run_id"])
            self.assertTrue(first["run_id"].startswith("rel-run-"))
            runtime_state = server_runtime.RELATIONAL_RUNTIME.run_state(
                first["run_id"]
            )
            self.assertTrue(runtime_state["ok"])
            self.assertEqual(
                runtime_state["run"]["mode"],
                "learning_thor_migration_bootstrap",
            )
            self.assertEqual(len(runtime_state["receipts"]), 2)

            second = server_runtime.start_learning_thor_project_runtime(
                plan["plan_id"],
                actor="owner-admin",
                local_date="2026-09-28",
            )
            self.assertTrue(second["deduplicated"])
            self.assertEqual(second["run_id"], first["run_id"])
        finally:
            server_runtime.RELATIONAL_RUNTIME.verify_consistency = previous_verify
            server_runtime.MIGRATION_STORE = previous

    def test_learning_thor_runtime_completion_states_are_explicit(self):
        self.assertEqual(
            server_runtime._learning_thor_runtime_completion([])["state"],
            "PENDING",
        )
        self.assertEqual(
            server_runtime._learning_thor_runtime_completion(
                [{"metadata": {"status": "RUNNING"}}]
            )["state"],
            "PENDING",
        )
        self.assertEqual(
            server_runtime._learning_thor_runtime_completion(
                [{"metadata": {"status": "FAIL"}}]
            )["state"],
            "FAILED",
        )
        self.assertEqual(
            server_runtime._learning_thor_runtime_completion(
                [
                    {"metadata": {"status": "FAIL"}},
                    {"metadata": {"status": "PASS"}},
                ]
            )["state"],
            "UNVERIFIED",
        )

    def test_non_learning_thor_job_does_not_cross_project(self):
        artifact = self.artifact("CURRENT_TIMELINE")
        candidate = (
            server_runtime._project_learning_thor_relational_replay_candidate(
                {
                    "id": artifact["job_id"],
                    "source_name": "other.zip",
                    "source_project": "Other Project",
                },
                artifact,
                canonical_primary_person_id=None,
                canonical_person_ids=[],
                identity_mentions=[],
                content_analysis={},
                projection_fingerprint="fingerprint-3",
            )
        )
        self.assertIsNone(candidate)
        counts = server_runtime.RELATIONAL_STORE.state(limit=20)["summary"]
        self.assertEqual(counts["pending_ingest_candidates"], 0)


if __name__ == "__main__":
    unittest.main()
