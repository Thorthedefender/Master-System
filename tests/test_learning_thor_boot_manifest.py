import tempfile
import unittest
from pathlib import Path

from services.migrations.msc_learning_thor_boot_manifest import (
    SOURCE_SCHEMA,
    decode_learning_thor_boot_manifest,
    materialize_learning_thor_boot_manifest,
)
from services.projects.msc_project_registry import ProjectRegistry


class LearningThorBootManifestTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.registry = ProjectRegistry(
            Path(self.temp.name) / "projects.sqlite3"
        )
        self.registry.register_project(
            project_id="learning-thor",
            title="Learning Thor",
            project_kind="chatgpt_project_migration",
            source_migration_plan_id="migration-test",
            actor="owner-admin",
        )

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def manifest(required_roles=None):
        roles = required_roles or [
            "DayRolloverManager",
            "CurrentHeadResolver",
            "FeatureRuntimeManager",
            "RuntimePersistenceManager",
        ]
        return {
            "schema": SOURCE_SCHEMA,
            "runtime": "Growth Engine V2.2",
            "cold_start": {
                "required_services": [
                    {"service": role, "required": True}
                    for role in roles
                ],
                "analytics_before_boot_receipt": "forbidden",
                "post_commit_readback": "required",
            },
        }

    @classmethod
    def candidate(cls, required_roles=None, status="approved"):
        return {
            "candidate_id": "project-candidate-boot",
            "artifact_id": "art-boot-manifest",
            "job_id": "job-learning-thor",
            "source_name": "Learning Thor.zip",
            "source_project": "Learning Thor",
            "relative_path": (
                "Growth Engine Runtime/Config/GE_Boot_Manifest.json"
            ),
            "artifact_sha256": "b" * 64,
            "confidence": 0.99,
            "status": status,
            "payload": {
                "schema": (
                    "MSC-LEARNING-THOR-PROJECT-STATE-CANDIDATE-1.0"
                ),
                "project_id": "learning-thor",
                "source_schema": SOURCE_SCHEMA,
                "state_kind": "legacy_boot_manifest",
                "data": cls.manifest(required_roles),
            },
        }

    def test_exact_manifest_decodes_to_native_control_plane_readiness(self):
        decoded = decode_learning_thor_boot_manifest(self.manifest())
        self.assertTrue(decoded["ready"])
        self.assertTrue(decoded["ok"])
        self.assertEqual(decoded["missing_legacy_roles"], [])
        self.assertEqual(len(decoded["component_readiness"]), 4)
        self.assertTrue(
            all(item["ready"] for item in decoded["component_readiness"])
        )
        self.assertEqual(
            decoded["runtime_inputs"]["runtime_kind"],
            "relational_v2_2",
        )
        self.assertFalse(
            decoded["runtime_inputs"]["legacy_runtime_clone_required"]
        )

    def test_approved_manifest_persists_native_boot_profile_with_provenance(self):
        result = materialize_learning_thor_boot_manifest(
            self.candidate(),
            project_registry=self.registry,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])
        self.assertTrue(result["ready"])
        self.assertEqual(result["status"], "materialized_boot_profile_ready")

        project = self.registry.get_project("learning-thor")
        self.assertEqual(project["summary"]["boot_profiles"], 1)
        self.assertEqual(project["summary"]["ready_boot_profiles"], 1)
        profile = project["boot_profiles"][0]
        self.assertEqual(profile["source_schema"], SOURCE_SCHEMA)
        self.assertEqual(profile["source_artifact_id"], "art-boot-manifest")
        self.assertEqual(profile["status"], "ready")
        self.assertEqual(
            profile["metadata"]["relative_path"],
            "Growth Engine Runtime/Config/GE_Boot_Manifest.json",
        )
        self.assertTrue(
            profile["runtime_inputs"]["strict_requirements_satisfied"]
        )

        again = materialize_learning_thor_boot_manifest(
            self.candidate(),
            project_registry=self.registry,
            actor="owner-admin",
        )
        self.assertTrue(again["deduplicated"])
        self.assertEqual(
            self.registry.get_project("learning-thor")["summary"][
                "boot_profiles"
            ],
            1,
        )

    def test_missing_legacy_role_is_persisted_as_incomplete_not_guessed(self):
        result = materialize_learning_thor_boot_manifest(
            self.candidate(
                [
                    "DayRolloverManager",
                    "CurrentHeadResolver",
                    "FeatureRuntimeManager",
                ]
            ),
            project_registry=self.registry,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])
        self.assertFalse(result["ready"])
        self.assertFalse(result["ok"])
        self.assertEqual(
            result["status"],
            "materialized_boot_profile_incomplete",
        )
        self.assertEqual(
            result["missing_legacy_roles"],
            ["RuntimePersistenceManager"],
        )
        project = self.registry.get_project("learning-thor")
        self.assertEqual(project["boot_profiles"][0]["status"], "incomplete")

    def test_unapproved_manifest_remains_review_gated(self):
        result = materialize_learning_thor_boot_manifest(
            self.candidate(status="pending"),
            project_registry=self.registry,
            actor="owner-admin",
        )
        self.assertFalse(result["materialized"])
        self.assertEqual(result["status"], "waiting_owner_approval")
        self.assertEqual(
            self.registry.get_project("learning-thor")["summary"][
                "boot_profiles"
            ],
            0,
        )


if __name__ == "__main__":
    unittest.main()
