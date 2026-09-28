import unittest

from services.migrations.msc_learning_thor_adapters import (
    adapter_state,
    learning_thor_system_profile,
    matching_artifact_adapters,
    project_level_adapters,
)


class LearningThorNativeAdapterTests(unittest.TestCase):
    def artifact(self, artifact_class, control=None):
        content_analysis = {}
        if control is not None:
            content_analysis["learning_thor_control_state_candidate"] = {
                "schema": control,
                "status": "candidate_ready",
            }
        return (
            {
                "id": "artifact-test",
                "metadata": {
                    "package": {
                        "trusted_package_manifest": True,
                        "artifact_class": artifact_class,
                    },
                    "content_analysis": content_analysis,
                },
            },
            content_analysis,
        )

    def test_registry_exposes_real_native_adapters(self):
        state = adapter_state()
        ids = {item["adapter_id"] for item in state["adapters"]}
        self.assertEqual(state["schema"], "MSC-LEARNING-THOR-NATIVE-ADAPTERS-1.0")
        self.assertTrue({
            "lt-system-definition",
            "lt-relational-replay",
            "lt-project-state",
            "lt-measurement-cutover",
            "lt-project-identity",
            "lt-project-runtime",
        }.issubset(ids))
        self.assertEqual(
            set(project_level_adapters()),
            {"lt-project-identity", "lt-project-runtime"},
        )

    def test_decoder_matches_system_definition_adapter(self):
        artifact, analysis = self.artifact("DECODER")
        matched = matching_artifact_adapters(
            {"source_project": "Learning Thor"},
            artifact,
            analysis,
        )
        self.assertIn("lt-system-definition", matched)
        self.assertNotIn("lt-project-state", matched)
        profile = learning_thor_system_profile("DECODER")
        self.assertIn("decoder", profile["signals"])
        self.assertIn("ingest", profile["suggested_activation_targets"])
        self.assertTrue(profile["activation_requires_owner_confirmation"])

    def test_timeline_matches_relational_replay_adapter(self):
        artifact, analysis = self.artifact("CURRENT_TIMELINE")
        matched = matching_artifact_adapters(
            {"source_project": "Learning Thor"},
            artifact,
            analysis,
        )
        self.assertEqual(matched, ["lt-relational-replay"])

    def test_current_heads_matches_project_state_and_cutover(self):
        artifact, analysis = self.artifact(
            "GROWTH_ENGINE_RUNTIME_OR_CONFIG",
            "LT-GE-CURRENT-HEADS-1.1",
        )
        matched = matching_artifact_adapters(
            {"source_project": "Learning Thor"},
            artifact,
            analysis,
        )
        self.assertIn("lt-system-definition", matched)
        self.assertIn("lt-project-state", matched)
        self.assertIn("lt-measurement-cutover", matched)

    def test_untrusted_or_other_project_never_matches(self):
        artifact, analysis = self.artifact("DECODER")
        artifact["metadata"]["package"]["trusted_package_manifest"] = False
        self.assertEqual(
            matching_artifact_adapters(
                {"source_project": "Learning Thor"},
                artifact,
                analysis,
            ),
            [],
        )
        artifact["metadata"]["package"]["trusted_package_manifest"] = True
        self.assertEqual(
            matching_artifact_adapters(
                {"source_project": "Other"},
                artifact,
                analysis,
            ),
            [],
        )


if __name__ == "__main__":
    unittest.main()
