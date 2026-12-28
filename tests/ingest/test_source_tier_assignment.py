import unittest

from services.ingest.msc_source_tier import (
    CONTEXTUAL_TELEMETRY_SCHEMA,
    SCHEMA,
    assign_source_tier,
    authoritative_source_tier,
    govern_contextual_telemetry,
)
from services.migrations.msc_learning_thor_interaction import (
    interaction_candidate_from_raw_screenshot,
)


class SourceTierAssignmentTests(unittest.TestCase):
    def test_canonical_source_hierarchy(self):
        direct = assign_source_tier(
            declared_source_tier="RAW_SOURCE",
            artifact_class="RAW_SCREENSHOT",
            raw_source=True,
            trusted_manifest=True,
        )
        self.assertEqual(direct["schema"], SCHEMA)
        self.assertEqual(direct["authority"], "evidence_engine")
        self.assertEqual(direct["normalized_tier"], "tier1")
        self.assertEqual(
            direct["assignment_basis"],
            "direct_observable_source",
        )
        self.assertFalse(direct["lower_tier_may_self_promote"])
        self.assertFalse(direct["derived_engines_may_override"])
        self.assertFalse(direct["presentation_may_redefine"])

        report = assign_source_tier(
            declared_source_tier="DIRECT_REPORT",
            artifact_class="USER_REPORT",
            raw_source=False,
            trusted_manifest=True,
        )
        self.assertEqual(report["normalized_tier"], "tier2")
        self.assertEqual(
            report["assignment_basis"],
            "direct_report_or_context",
        )

        longitudinal = assign_source_tier(
            declared_source_tier="LONGITUDINAL_PRIOR",
            artifact_class="USER_REPORT",
            raw_source=False,
            trusted_manifest=True,
        )
        self.assertEqual(longitudinal["normalized_tier"], "tier2")

        derived = assign_source_tier(
            declared_source_tier="DERIVED_TIMELINE",
            artifact_class="CURRENT_TIMELINE",
            raw_source=False,
            trusted_manifest=True,
        )
        self.assertEqual(derived["normalized_tier"], "tier3")
        self.assertEqual(
            derived["assignment_basis"],
            "derived_or_model_source",
        )

        simulator = assign_source_tier(
            declared_source_tier="MODEL_OUTPUT",
            artifact_class="FORECAST_OR_PREDICTION",
            raw_source=False,
            trusted_manifest=True,
        )
        self.assertEqual(simulator["normalized_tier"], "tier3")

        growth_runtime = assign_source_tier(
            declared_source_tier="GROWTH_RUNTIME",
            artifact_class="GROWTH_ENGINE_RUNTIME_OR_CONFIG",
            raw_source=False,
            trusted_manifest=True,
        )
        self.assertEqual(growth_runtime["normalized_tier"], "tier3")

    def test_tier1_claim_requires_direct_source_provenance(self):
        unsupported = assign_source_tier(
            declared_source_tier="tier1",
            artifact_class="CURRENT_TIMELINE",
            raw_source=False,
            trusted_manifest=False,
        )
        self.assertEqual(unsupported["status"], "unresolved")
        self.assertIsNone(unsupported["normalized_tier"])
        self.assertEqual(
            unsupported["assignment_basis"],
            "tier1_claim_lacks_direct_source_provenance",
        )
        self.assertIsNone(authoritative_source_tier(unsupported))

        unknown = assign_source_tier(
            declared_source_tier="MYSTERY_SOURCE",
            artifact_class="UNKNOWN",
            raw_source=False,
        )
        self.assertEqual(unknown["status"], "unresolved")
        self.assertIsNone(unknown["normalized_tier"])

    def test_pat_003_report_stays_below_direct_screenshot(self):
        screenshot = assign_source_tier(
            declared_source_tier="RAW_SOURCE",
            artifact_class="RAW_SCREENSHOT",
            raw_source=True,
            trusted_manifest=True,
        )
        report = assign_source_tier(
            declared_source_tier="LONGITUDINAL_REPORT",
            artifact_class="USER_REPORT",
            raw_source=False,
            trusted_manifest=True,
        )

        self.assertEqual(
            authoritative_source_tier(screenshot),
            "tier1",
        )
        self.assertEqual(
            authoritative_source_tier(report),
            "tier2",
        )
        self.assertNotEqual(
            authoritative_source_tier(report),
            authoritative_source_tier(screenshot),
        )

    def test_sweep02_recovery_cannot_self_promote_with_raw_claims(self):
        for provenance in (
            {"artifact_class": "CONVERSATION_DERIVED_SUPPLEMENT"},
            {"artifact_class": "RAW_SCREENSHOT", "source_kind": "conversation_recovery_supplement"},
            {"artifact_class": "DIRECT_LOG", "content_origin": "conversation_derived_recovery"},
        ):
            with self.subTest(provenance=provenance):
                decision = assign_source_tier(
                    declared_source_tier="tier1", raw_source=True,
                    trusted_manifest=True, **provenance,
                )
                self.assertEqual(decision["status"], "capped")
                self.assertEqual(authoritative_source_tier(decision), "tier3")
                self.assertEqual(decision["strongest_supported_tier"], "tier3")

    def test_conversation_derived_supplement_is_tier3_not_original_source(self):
        decision = assign_source_tier(
            declared_source_tier="CONVERSATION_DERIVED_SUPPLEMENT",
            artifact_class="CONVERSATION_DERIVED_SUPPLEMENT",
            raw_source=False,
            trusted_manifest=True,
            source_kind="conversation_recovery_supplement",
            content_origin="conversation_derived_recovery",
        )
        self.assertEqual(decision["status"], "assigned")
        self.assertEqual(decision["normalized_tier"], "tier3")
        self.assertEqual(decision["strongest_supported_tier"], "tier3")
        self.assertEqual(decision["basis"], "derived_or_model_source")
        self.assertEqual(authoritative_source_tier(decision), "tier3")

    def test_contextual_telemetry_stays_low_weight_even_when_tier1(self):
        direct = assign_source_tier(
            declared_source_tier="UI_TELEMETRY",
            artifact_class="UI_TELEMETRY",
            raw_source=True,
            trusted_manifest=True,
            source_kind="profile_status",
        )
        self.assertEqual(authoritative_source_tier(direct), "tier1")

        presence = govern_contextual_telemetry(
            telemetry_kind="presence",
            source_tier_assignment=direct,
        )
        self.assertEqual(
            presence["schema"],
            CONTEXTUAL_TELEMETRY_SCHEMA,
        )
        self.assertEqual(presence["status"], "governed")
        self.assertEqual(presence["telemetry_kind"], "presence")
        self.assertEqual(presence["lane"], "low_weight_contextual")
        self.assertEqual(presence["weight_class"], "low")
        self.assertEqual(presence["source_tier"], "tier1")
        self.assertTrue(
            presence["source_tier_is_separate_from_semantic_weight"]
        )
        self.assertIsNone(presence["numeric_weight"])
        self.assertFalse(presence["numeric_weight_invented"])
        self.assertFalse(
            presence["may_independently_establish_behavioral_claim"]
        )
        self.assertFalse(presence["proves_specific_message_seen"])
        self.assertFalse(presence["proves_reply"])
        self.assertFalse(presence["proves_intent"])
        self.assertFalse(presence["proves_consent"])
        self.assertFalse(presence["moves_relational_state"])

        music = govern_contextual_telemetry(
            telemetry_kind="spotify",
            source_tier="tier1",
        )
        self.assertEqual(music["telemetry_kind"], "music")
        self.assertEqual(music["lane"], "low_weight_contextual")

        social = govern_contextual_telemetry(
            telemetry_kind="social_activity",
            source_tier="tier1",
        )
        self.assertEqual(social["telemetry_kind"], "social_hint")
        self.assertEqual(social["lane"], "low_weight_contextual")

        ordinary = govern_contextual_telemetry(
            telemetry_kind="message",
            modality="text",
            source_tier="tier1",
        )
        self.assertEqual(ordinary["status"], "not_applicable")
        self.assertIsNone(ordinary["lane"])
        self.assertIsNone(ordinary["weight_class"])

    def test_interaction_consumer_obeys_authoritative_decision(self):
        tier3 = assign_source_tier(
            declared_source_tier="DERIVED_INFERENCE",
            artifact_class="CURRENT_TIMELINE",
            raw_source=False,
            trusted_manifest=True,
        )
        package = {
            "artifact_class": "RAW_SCREENSHOT",
            "raw_source": True,
            "source_tier": "RAW_SOURCE",
            "source_tier_assignment": tier3,
            "evidence_credit": "eligible_once",
            "canonical_interaction_decode": [
                {
                    "group_id": "group-one",
                    "section_sha256": "a" * 64,
                    "reference_path": "timeline.md",
                    "channel": "direct_dm",
                    "linked_screenshot_names": ["1.jpg"],
                    "messages": [
                        {
                            "message_key": "group-one-message-1",
                            "message_index": 1,
                            "event_time": "2026-09-28T20:01:00",
                            "source_time_precision": "minute_local",
                            "source_timezone": "America/Chicago",
                            "speaker_label": "Thor",
                            "target_label": "Els",
                            "reply_descriptor": "formal reply to Els",
                            "formal_reply": True,
                            "modality": "text",
                            "text": "hello",
                        }
                    ],
                }
            ],
        }
        candidate = interaction_candidate_from_raw_screenshot(package)
        self.assertIsNotNone(candidate)
        policy = candidate["source_policy"]
        self.assertEqual(policy["source_tier"], "tier3")
        self.assertFalse(policy["runtime_eligible"])
        self.assertEqual(
            policy["source_tier_assignment"]["normalized_tier"],
            "tier3",
        )


if __name__ == "__main__":
    unittest.main()
