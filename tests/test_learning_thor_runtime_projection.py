import tempfile
import unittest
from pathlib import Path

import server_runtime
from services.ingest.msc_ingest_projection_store import IngestProjectionStore
from services.relational.msc_relational_calibration_store import RelationalCalibrationStore


class LearningThorReplayProjectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.original_relational = server_runtime.RELATIONAL_STORE
        self.original_projection = server_runtime.INGEST_PROJECTION_STORE
        server_runtime.RELATIONAL_STORE = RelationalCalibrationStore(
            root / "relational.sqlite3"
        )
        server_runtime.INGEST_PROJECTION_STORE = IngestProjectionStore(
            root / "projection.sqlite3"
        )

    def tearDown(self):
        server_runtime.RELATIONAL_STORE = self.original_relational
        server_runtime.INGEST_PROJECTION_STORE = self.original_projection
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
