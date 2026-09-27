import tempfile
import unittest
from pathlib import Path

from services.system.msc_system_registry import SystemRegistry


class SystemRegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = SystemRegistry(Path(self.temp.name) / "systems.sqlite3")

    def tearDown(self):
        self.temp.cleanup()

    def analysis(self):
        return {
            "schema": "MSC-INGEST-CONTENT-ANALYSIS-1.0",
            "status": "parsed",
            "format": "json",
            "parser": "json",
            "system_signals": ["engine", "runtime", "model"],
            "structure": {
                "top_level_keys": ["engine", "runtime"],
                "key_paths": [
                    "engine",
                    "engine.name",
                    "engine.version",
                    "runtime",
                    "runtime.model",
                ],
                "safe_scalar_values": {
                    "engine.name": "Thor Conversation Decoder",
                    "engine.version": "2.1",
                    "runtime.model": "local-model",
                    "api_token": "[REDACTED_SECRET_LIKE_KEY]",
                },
            },
            "symbols": {
                "imports": ["json", "pathlib"],
                "classes": [],
                "functions": [],
            },
        }

    def test_candidate_requires_learning_review_before_confirmation(self):
        candidate = self.store.register_candidate(
            source_project="Learning Thor",
            source_artifact_id="art-system",
            source_sha256="a" * 64,
            relative_path="engines/conversation-decoder/engine-config.json",
            learning_observation_id="learn-obs-system",
            content_analysis=self.analysis(),
        )
        self.assertEqual(candidate["status"], "pending_owner_review")
        self.assertEqual(candidate["system_kind"], "engine")
        self.assertEqual(candidate["title"], "Thor Conversation Decoder")
        self.assertEqual(candidate["definition"]["dependencies"], ["json", "pathlib"])
        self.assertFalse(candidate["definition"]["raw_source_embedded"])
        self.assertFalse(candidate["definition"]["secrets_embedded"])
        self.assertEqual(
            candidate["definition"]["safe_scalar_values"]["api_token"],
            "[REDACTED_SECRET_LIKE_KEY]",
        )

        confirmed = self.store.apply_learning_review(
            "learn-obs-system",
            "approved",
            actor="owner-admin",
            note="definition verified",
        )
        self.assertIsNotNone(confirmed)
        self.assertEqual(confirmed["status"], "confirmed")

        detail = self.store.get(candidate["system_id"])
        self.assertEqual(detail["provenance"]["source_artifact_id"], "art-system")
        self.assertEqual(detail["provenance"]["source_project"], "Learning Thor")
        self.assertEqual(detail["events"][0]["event_type"], "LEARNING_REVIEW_APPLIED")

    def test_confirmed_system_can_be_activated_for_msc_targets(self):
        candidate = self.store.register_candidate(
            source_project="Learning Thor",
            source_artifact_id="art-active-system",
            source_sha256="e" * 64,
            relative_path="engines/decoder/runtime.json",
            learning_observation_id="learn-obs-active-system",
            content_analysis=self.analysis(),
        )
        with self.assertRaisesRegex(ValueError, "confirmed"):
            self.store.set_activation(
                candidate["system_id"],
                active=True,
                targets=["ingest"],
                actor="owner-admin",
            )

        self.store.apply_learning_review(
            "learn-obs-active-system",
            "approved",
            actor="owner-admin",
        )
        active = self.store.set_activation(
            candidate["system_id"],
            active=True,
            targets=["ingest", "cognitive_fabrics"],
            actor="owner-admin",
            note="activate reviewed decoder",
        )
        self.assertEqual(active["activation_status"], "active")
        self.assertEqual(
            active["activation_targets"],
            ["cognitive_fabrics", "ingest"],
        )
        self.assertEqual(self.store.state()["summary"]["active"], 1)

    def test_registration_is_idempotent_for_same_artifact_revision(self):
        first = self.store.register_candidate(
            source_project="Learning Thor",
            source_artifact_id="art-system",
            source_sha256="b" * 64,
            relative_path="engines/decoder/config.json",
            learning_observation_id="learn-obs-system",
            content_analysis=self.analysis(),
        )
        second = self.store.register_candidate(
            source_project="Learning Thor",
            source_artifact_id="art-system",
            source_sha256="b" * 64,
            relative_path="engines/decoder/config.json",
            learning_observation_id="learn-obs-system",
            content_analysis=self.analysis(),
        )
        self.assertEqual(first["system_id"], second["system_id"])
        self.assertEqual(self.store.state()["summary"]["systems"], 1)

    def test_reregistration_refreshes_project_without_resetting_activation(self):
        candidate = self.store.register_candidate(
            source_project=None,
            source_artifact_id="art-refresh",
            source_sha256="f" * 64,
            relative_path="engines/decoder/config.json",
            learning_observation_id="learn-refresh",
            content_analysis=self.analysis(),
        )
        self.store.apply_learning_review(
            "learn-refresh",
            "approved",
            actor="owner-admin",
        )
        self.store.set_activation(
            candidate["system_id"],
            active=True,
            targets=["cognitive_fabrics"],
            actor="owner-admin",
        )

        refreshed = self.store.register_candidate(
            source_project="Learning Thor",
            source_artifact_id="art-refresh",
            source_sha256="f" * 64,
            relative_path="engines/decoder/config.json",
            learning_observation_id="learn-refresh-new",
            content_analysis=self.analysis(),
        )
        self.assertEqual(refreshed["system_id"], candidate["system_id"])
        self.assertEqual(refreshed["source_project"], "Learning Thor")
        self.assertEqual(refreshed["status"], "confirmed")
        self.assertEqual(refreshed["activation_status"], "active")
        self.assertEqual(
            refreshed["learning_observation_id"],
            "learn-refresh",
        )

    def test_rejected_or_outdated_learning_does_not_confirm_system(self):
        rejected = self.store.register_candidate(
            source_project="Learning Thor",
            source_artifact_id="art-reject",
            source_sha256="c" * 64,
            relative_path="engines/reject/config.json",
            learning_observation_id="learn-obs-reject",
            content_analysis=self.analysis(),
        )
        self.store.apply_learning_review(
            "learn-obs-reject",
            "rejected",
            actor="owner-admin",
        )
        self.assertEqual(
            self.store.get(rejected["system_id"])["status"],
            "rejected",
        )

        outdated = self.store.register_candidate(
            source_project="Learning Thor",
            source_artifact_id="art-outdated",
            source_sha256="d" * 64,
            relative_path="engines/outdated/config.json",
            learning_observation_id="learn-obs-outdated",
            content_analysis=self.analysis(),
        )
        self.store.apply_learning_review(
            "learn-obs-outdated",
            "outdated",
            actor="owner-admin",
        )
        self.assertEqual(
            self.store.get(outdated["system_id"])["status"],
            "outdated",
        )


if __name__ == "__main__":
    unittest.main()
