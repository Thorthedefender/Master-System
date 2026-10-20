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
            "lt-timeline-historian",
            "lt-interaction-action-sensor",
            "lt-raw-evidence-bridge",
            "lt-wall-recalculation",
            "lt-project-state",
            "lt-boot-manifest",
            "lt-current-heads",
            "lt-runtime-writeback-state",
            "lt-eod-close",
            "lt-measurement-cutover",
            "lt-calibration-state",
            "lt-boundary-consent-authority",
            "lt-sirius-behavioral-envelope",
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

    def test_raw_screenshot_matches_evidence_bridge_and_action_sensor(self):
        artifact, analysis = self.artifact("RAW_SCREENSHOT")
        artifact["relative_path"] = (
            "Source Screenshots/2026-09-15 Live/15621.jpg"
        )
        artifact["metadata"]["package"].update({
            "raw_source": True,
            "source_tier": "TIER1_RAW_SCREENSHOT",
            "canonical_interaction_decode_available": True,
        })
        matched = matching_artifact_adapters(
            {"source_project": "Learning Thor"},
            artifact,
            analysis,
        )
        self.assertIn("lt-relational-replay", matched)
        self.assertIn("lt-raw-evidence-bridge", matched)
        self.assertIn("lt-interaction-action-sensor", matched)
        self.assertNotIn("lt-system-definition", matched)

    def test_exact_wall_candidate_matches_wall_adapter(self):
        artifact, analysis = self.artifact(
            "CURRENT_WALL_OR_RECALCULATION"
        )
        artifact["relative_path"] = (
            "Master Wall Current Live Head 2026-09-20.md"
        )
        analysis["learning_thor_wall_candidate"] = {
            "schema": "MSC-LT-WALL-SNAPSHOT-CANDIDATE-1.0",
            "status": "candidate_ready",
            "coordinate_count": 49,
            "state_role": "current_authoritative_seed",
        }
        matched = matching_artifact_adapters(
            {"source_project": "Learning Thor"},
            artifact,
            analysis,
        )
        self.assertIn("lt-wall-recalculation", matched)
        self.assertIn("lt-relational-replay", matched)
        self.assertNotIn("lt-system-definition", matched)

    def test_incomplete_wall_stays_generic_review_only(self):
        artifact, analysis = self.artifact(
            "CURRENT_WALL_OR_RECALCULATION"
        )
        analysis["learning_thor_wall_candidate"] = {
            "schema": "MSC-LT-WALL-SNAPSHOT-CANDIDATE-1.0",
            "status": "candidate_incomplete",
            "coordinate_count": 12,
            "missing_required": ["measurement_architecture"],
        }
        matched = matching_artifact_adapters(
            {"source_project": "Learning Thor"},
            artifact,
            analysis,
        )
        self.assertNotIn("lt-wall-recalculation", matched)
        self.assertIn("lt-relational-replay", matched)

    def test_timeline_matches_replay_and_historian_adapters(self):
        artifact, analysis = self.artifact("CURRENT_TIMELINE")
        analysis["learning_thor_timeline_candidate"] = {
            "schema": "MSC-LT-TIMELINE-CANDIDATE-1.0",
            "status": "candidate_ready",
            "source_kind": "timeline_document",
            "event_count": 3,
        }
        matched = matching_artifact_adapters(
            {"source_project": "Learning Thor"},
            artifact,
            analysis,
        )
        self.assertIn("lt-relational-replay", matched)
        self.assertIn("lt-timeline-historian", matched)

    def test_growth_event_ledger_matches_historian_not_relational_live_source(self):
        artifact, analysis = self.artifact(
            "GROWTH_ENGINE_RUNTIME_OR_CONFIG"
        )
        artifact["relative_path"] = (
            "Growth Engine Runtime/Timeline/GE_Event_Ledger.jsonl"
        )
        analysis["learning_thor_timeline_candidate"] = {
            "schema": "MSC-LT-TIMELINE-CANDIDATE-1.0",
            "status": "candidate_ready",
            "source_kind": "event_ledger",
            "event_count": 8,
        }
        matched = matching_artifact_adapters(
            {"source_project": "Learning Thor"},
            artifact,
            analysis,
        )
        self.assertIn("lt-timeline-historian", matched)
        self.assertIn("lt-growth-telemetry", matched)
        self.assertNotIn("lt-relational-replay", matched)
        self.assertNotIn("lt-system-definition", matched)

    def test_boot_manifest_matches_native_boot_adapter(self):
        artifact, analysis = self.artifact(
            "GROWTH_ENGINE_RUNTIME_OR_CONFIG",
            "LT-GE-BOOT-MANIFEST-1.4",
        )
        artifact["relative_path"] = (
            "Growth Engine Runtime/Config/GE_Boot_Manifest.json"
        )
        matched = matching_artifact_adapters(
            {"source_project": "Learning Thor"},
            artifact,
            analysis,
        )
        self.assertIn("lt-boot-manifest", matched)
        self.assertIn("lt-project-state", matched)
        self.assertIn("lt-system-definition", matched)

    def test_current_heads_matches_project_state_and_cutover(self):
        artifact, analysis = self.artifact(
            "GROWTH_ENGINE_RUNTIME_OR_CONFIG",
            "LT-GE-CURRENT-HEADS-1.1",
        )
        artifact["relative_path"] = (
            "Growth Engine Runtime/State/GE_Current_Heads.json"
        )
        matched = matching_artifact_adapters(
            {"source_project": "Learning Thor"},
            artifact,
            analysis,
        )
        self.assertNotIn("lt-system-definition", matched)
        self.assertIn("lt-project-state", matched)
        self.assertIn("lt-current-heads", matched)
        self.assertIn("lt-measurement-cutover", matched)
        self.assertIn("lt-calibration-state", matched)

    def test_calibration_state_matches_bounded_native_adapter(self):
        artifact, analysis = self.artifact("CALIBRATION")
        artifact["relative_path"] = (
            "Growth Engine Runtime/Calibration/GE_Calibration_State.json"
        )
        analysis["learning_thor_calibration_state_candidate"] = {
            "schema": "LT-GE-CALIBRATION-STATE-1.0",
            "status": "candidate_ready",
        }
        matched = matching_artifact_adapters(
            {"source_project": "Learning Thor"},
            artifact,
            analysis,
        )
        self.assertIn("lt-calibration-state", matched)
        self.assertIn("lt-project-state", matched)
        self.assertIn("lt-system-definition", matched)

    def test_rc7_handoff_matches_boundary_authority_adapter(self):
        artifact, analysis = self.artifact("PERSONAL_GROWTH_RUNTIME")
        artifact["relative_path"] = (
            "Learning_Thor_Growth_Engine_V2_RC7_Handoff.md"
        )
        analysis["learning_thor_boundary_gate_candidate"] = {
            "schema": "MSC-LT-BOUNDARY-GATE-CANDIDATE-1.0",
            "status": "candidate_ready",
            "gate_count": 7,
        }
        matched = matching_artifact_adapters(
            {"source_project": "Learning Thor"},
            artifact,
            analysis,
        )
        self.assertIn("lt-boundary-consent-authority", matched)
        self.assertIn("lt-growth-telemetry", matched)

    def test_boundary_list_matches_boundary_registry_adapter(self):
        artifact, analysis = self.artifact("MANUAL_PROTOCOL_ARCHITECTURE")
        artifact["relative_path"] = "Boundary List.md"
        analysis["learning_thor_boundary_registry_candidate"] = {
            "schema": "MSC-LT-BOUNDARY-REGISTRY-CANDIDATE-1.0",
            "status": "candidate_ready",
            "definition_count": 19,
            "preference_count": 62,
        }
        matched = matching_artifact_adapters(
            {"source_project": "Learning Thor"},
            artifact,
            analysis,
        )
        self.assertIn("lt-boundary-consent-authority", matched)

    def test_rc7_envelope_policy_matches_sirius_adapter(self):
        artifact, analysis = self.artifact("PERSONAL_GROWTH_RUNTIME")
        artifact["relative_path"] = (
            "Learning_Thor_Growth_Engine_V2_RC7_Handoff.md"
        )
        analysis["learning_thor_sirius_behavioral_envelope_candidate"] = {
            "schema": (
                "MSC-LT-SIRIUS-BEHAVIORAL-ENVELOPE-CANDIDATE-1.0"
            ),
            "status": "candidate_ready",
            "candidate_kind": "envelope_policy",
            "envelope_count": 6,
        }
        matched = matching_artifact_adapters(
            {"source_project": "Learning Thor"},
            artifact,
            analysis,
        )
        self.assertIn("lt-sirius-behavioral-envelope", matched)

    def test_regression_competition_matches_sirius_adapter(self):
        artifact, analysis = self.artifact(
            "GROWTH_ENGINE_RUNTIME_OR_CONFIG"
        )
        artifact["relative_path"] = (
            "Growth Engine Runtime/Logs/"
            "GE_Cold_Start_Regression_Run_02_2026-09-13.md"
        )
        analysis["learning_thor_sirius_behavioral_envelope_candidate"] = {
            "schema": (
                "MSC-LT-SIRIUS-BEHAVIORAL-ENVELOPE-CANDIDATE-1.0"
            ),
            "status": "candidate_ready",
            "candidate_kind": "historical_competition",
            "candidate_count": 3,
        }
        matched = matching_artifact_adapters(
            {"source_project": "Learning Thor"},
            artifact,
            analysis,
        )
        self.assertIn("lt-sirius-behavioral-envelope", matched)
        self.assertIn("lt-growth-telemetry", matched)

    def test_runtime_and_writeback_states_match_native_checkpoint_adapter(self):
        for schema, filename in (
            ("LT-GE-RUNTIME-STATE-1.4", "GE_Runtime_State.json"),
            ("LT-GE-WRITEBACK-STATE-1.4", "GE_Writeback_State.json"),
        ):
            artifact, analysis = self.artifact(
                "GROWTH_ENGINE_RUNTIME_OR_CONFIG",
                schema,
            )
            artifact["relative_path"] = (
                "Growth Engine Runtime/State/" + filename
            )
            matched = matching_artifact_adapters(
                {"source_project": "Learning Thor"},
                artifact,
                analysis,
            )
            self.assertIn("lt-runtime-writeback-state", matched)
            self.assertIn("lt-project-state", matched)
            self.assertNotIn("lt-measurement-cutover", matched)

    def test_eod_close_matches_historical_eod_adapter(self):
        artifact, analysis = self.artifact(
            "GROWTH_ENGINE_RUNTIME_OR_CONFIG",
            "LT-GE-EOD-CLOSE-1.2",
        )
        artifact["relative_path"] = (
            "Growth Engine Runtime/EOD/GE_EOD_Close_2026-09-20.json"
        )
        matched = matching_artifact_adapters(
            {"source_project": "Learning Thor"},
            artifact,
            analysis,
        )
        self.assertIn("lt-eod-close", matched)
        self.assertIn("lt-project-state", matched)
        self.assertNotIn("lt-current-heads", matched)
        self.assertNotIn("lt-measurement-cutover", matched)

    def test_growth_daily_register_is_telemetry_not_system_definition(self):
        artifact, analysis = self.artifact(
            "GROWTH_ENGINE_RUNTIME_OR_CONFIG"
        )
        artifact["relative_path"] = (
            "Growth Engine Runtime/Daily/"
            "GE_Current_Day_Event_Register_2026-09-14.jsonl"
        )
        analysis[
            "learning_thor_current_day_action_register_candidate"
        ] = {
            "source_schema": "LT-GE-CURRENT-DAY-EVENT-REGISTER-1.1",
            "status": "candidate_ready",
        }
        analysis["learning_thor_interaction_candidate"] = {
            "schema": "MSC-LT-INTERACTION-CANDIDATE-1.0",
            "status": "candidate_ready",
            "observation_count": 3,
        }
        matched = matching_artifact_adapters(
            {"source_project": "Learning Thor"},
            artifact,
            analysis,
        )
        self.assertIn("lt-project-artifact-index", matched)
        self.assertIn("lt-growth-telemetry", matched)
        self.assertIn("lt-current-day-action-register", matched)
        self.assertIn("lt-interaction-action-sensor", matched)
        self.assertNotIn("lt-system-definition", matched)

    def test_growth_config_is_telemetry_and_system_definition(self):
        artifact, analysis = self.artifact(
            "GROWTH_ENGINE_RUNTIME_OR_CONFIG"
        )
        artifact["relative_path"] = (
            "Growth Engine Runtime/Config/GE_Subengine_Config.json"
        )
        matched = matching_artifact_adapters(
            {"source_project": "Learning Thor"},
            artifact,
            analysis,
        )
        self.assertIn("lt-growth-telemetry", matched)
        self.assertIn("lt-system-definition", matched)

    def test_simulation_is_model_artifact_not_relational_replay(self):
        artifact, analysis = self.artifact("SIMULATION_OR_SANDBOX")
        artifact["relative_path"] = "Learning_Thor_Simulator.json"
        matched = matching_artifact_adapters(
            {"source_project": "Learning Thor"},
            artifact,
            analysis,
        )
        self.assertIn("lt-model-artifact", matched)
        self.assertIn("lt-system-definition", matched)
        self.assertNotIn("lt-relational-replay", matched)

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


    def test_explicit_longitudinal_report_matches_manual_context_adapter(self):
        artifact, analysis = self.artifact("PERSONAL_GROWTH_RUNTIME")
        artifact["relative_path"] = "Daily Growth Tracker 2026-09-13.md"
        analysis["learning_thor_longitudinal_report_candidate"] = {
            "schema": "MSC-LT-LONGITUDINAL-REPORT-CANDIDATE-1.0",
            "status": "candidate_ready",
            "source_tier": "tier2",
            "report_text": "User-reported longitudinal context.",
        }
        matched = matching_artifact_adapters(
            {"source_project": "Learning Thor"},
            artifact,
            analysis,
        )
        self.assertIn("lt-longitudinal-manual-report", matched)


if __name__ == "__main__":
    unittest.main()
