import unittest

from services.relational.msc_interaction_decoder import (
    classify_spike,
    decode_ambiguous_adjacency,
    decode_channel_classification,
    decode_exposure_context,
    decode_availability_willingness,
    decode_delivery_state,
    decode_domain_response,
    decode_interaction_observation,
    decode_packet,
    decode_presence,
    decode_reply_target,
    decode_response_timing,
    decode_seen_receipts,
    decode_text_correction_sequence,
    merge_channel_events,
)


class InteractionDecoderTests(unittest.TestCase):
    def test_delivery_keeps_sent_seen_and_reply_semantics_separate(self):
        unseen = decode_delivery_state(checkmarks=1)
        self.assertEqual(unseen["state"], "sent_unseen")
        self.assertEqual(
            unseen["capture_state"],
            "sent_unseen_at_capture",
        )
        self.assertEqual(unseen["ui_signal"], "✓")
        self.assertFalse(unseen["seen"])
        self.assertFalse(unseen["seen_at_capture"])
        self.assertFalse(unseen["no_response_inference_allowed"])
        self.assertFalse(
            unseen["no_response_inference_allowed_at_capture"]
        )
        self.assertFalse(unseen["sent_or_delivered_proves_seen"])

        seen = decode_delivery_state(checkmarks=2)
        self.assertEqual(seen["state"], "seen")
        self.assertEqual(
            seen["capture_state"],
            "seen_at_or_before_capture",
        )
        self.assertEqual(seen["ui_signal"], "✓✓")
        self.assertTrue(seen["seen"])
        self.assertTrue(seen["seen_at_capture"])
        self.assertEqual(
            seen["seen_precision"],
            "at_or_before_capture",
        )
        self.assertEqual(
            seen["eventual_seen_basis"],
            "two_checkmarks_at_capture",
        )

        reply_bounded = decode_delivery_state(
            checkmarks=1,
            reply_at="2026-09-12T16:03:00+00:00",
        )
        self.assertTrue(reply_bounded["seen"])
        self.assertEqual(
            reply_bounded["capture_state"],
            "sent_unseen_at_capture",
        )
        self.assertFalse(reply_bounded["seen_at_capture"])
        self.assertEqual(
            reply_bounded["eventual_seen_basis"],
            "reply_proves_prior_exposure",
        )
        self.assertEqual(
            reply_bounded["seen_precision"],
            "bounded_by_reply",
        )
        self.assertFalse(
            reply_bounded["no_response_inference_allowed_at_capture"]
        )
        self.assertFalse(
            reply_bounded["no_response_inference_allowed"]
        )

        with self.assertRaisesRegex(
            ValueError,
            "checkmarks must be 1, 2, or null",
        ):
            decode_delivery_state(checkmarks=3)

        unknown = decode_delivery_state()
        self.assertEqual(
            unknown["capture_state"],
            "unresolved_at_capture",
        )
        self.assertFalse(unknown["capture_read_state_known"])
        self.assertFalse(
            unknown["no_response_inference_allowed_at_capture"]
        )

        signal_only = decode_delivery_state(ui_signal="✓")
        self.assertEqual(signal_only["checkmark_count"], 1)
        self.assertEqual(
            signal_only["capture_state"],
            "sent_unseen_at_capture",
        )

        with self.assertRaisesRegex(
            ValueError,
            "conflicts with delivery_ui_signal",
        ):
            decode_delivery_state(
                checkmarks=1,
                ui_signal="✓✓",
            )

    def test_exact_seen_at_is_message_specific_and_separate(self):
        decoded = decode_seen_receipts(
            seen_at="2026-09-13T11:35:00-05:00",
            seen_by="Els",
            seen_timezone="America/Chicago",
            raw_seen_label="read at 11:35",
            source_confidence="tier1_message_details",
        )
        self.assertEqual(decoded["schema"], "MSC-TELEGRAM-SEEN-1.0")
        self.assertTrue(decoded["exact_message_seen"])
        self.assertEqual(decoded["receipt_count"], 1)
        self.assertEqual(
            decoded["earliest_seen_at"],
            "2026-09-13T11:35:00-05:00",
        )
        receipt = decoded["receipts"][0]
        self.assertEqual(receipt["seen_by"], "Els")
        self.assertEqual(receipt["seen_precision"], "exact")
        self.assertEqual(receipt["raw_seen_label"], "read at 11:35")
        self.assertFalse(receipt["presence_derived"])
        self.assertFalse(receipt["checkmark_derived"])
        self.assertFalse(decoded["seen_implies_reply"])
        self.assertFalse(decoded["read_receipt_moves_relational_state"])

    def test_group_seen_by_preserves_independent_viewer_times(self):
        decoded = decode_seen_receipts(
            seen_receipts=[
                {
                    "seen_by": "Els",
                    "seen_at": "2026-09-13T11:35:00-05:00",
                    "source_confidence": "tier1_message_details",
                },
                {
                    "seen_by": "Friend",
                    "seen_at": "2026-09-13T11:36:00-05:00",
                    "source_confidence": "tier1_message_details",
                },
            ]
        )
        self.assertTrue(decoded["multi_viewer"])
        self.assertEqual(decoded["receipt_count"], 2)
        self.assertEqual(decoded["seen_by"], ["Els", "Friend"])
        self.assertEqual(
            [item["seen_at"] for item in decoded["receipts"]],
            [
                "2026-09-13T11:35:00-05:00",
                "2026-09-13T11:36:00-05:00",
            ],
        )

    def test_seen_at_rejects_unparseable_timestamp(self):
        with self.assertRaisesRegex(
            ValueError,
            "SeenAt requires an ISO timestamp",
        ):
            decode_seen_receipts(
                seen_at="yesterday sometime",
                seen_by="Els",
            )

    def test_seen_at_rejects_impossible_message_chronology(self):
        with self.assertRaisesRegex(
            ValueError,
            "SeenAt cannot precede SentAt",
        ):
            decode_seen_receipts(
                sent_at="2026-09-13T10:47:00-05:00",
                seen_at="2026-09-13T10:46:00-05:00",
                seen_by="Els",
            )
        with self.assertRaisesRegex(
            ValueError,
            "SeenAt cannot follow ReplyAt",
        ):
            decode_seen_receipts(
                sent_at="2026-09-13T10:47:00-05:00",
                reply_at="2026-09-13T11:34:00-05:00",
                seen_at="2026-09-13T11:35:00-05:00",
                seen_by="Els",
            )

    def test_mixed_timezone_group_receipts_do_not_fake_earliest_view(self):
        decoded = decode_seen_receipts(
            seen_receipts=[
                {
                    "seen_by": "Els",
                    "seen_at": "2026-09-13T11:35:00-05:00",
                },
                {
                    "seen_by": "Friend",
                    "seen_at": "2026-09-13T11:36:00",
                },
            ]
        )
        self.assertIsNone(decoded["earliest_seen_at"])
        self.assertEqual(
            decoded["earliest_seen_precision"],
            "mixed_timezone_unresolved",
        )

        packet = decode_packet(
            {
                "seen_receipts": decoded["receipts"],
                "channel": "telegram_group",
            }
        )
        self.assertTrue(packet["delivery"]["seen"])
        self.assertEqual(
            packet["delivery"]["eventual_seen_basis"],
            "message_read_receipt",
        )
        self.assertIsNone(packet["delivery"]["seen_at"])

    def test_explicit_reply_metadata_establishes_target_without_adjacency(self):
        decoded = decode_reply_target(
            formal_reply=True,
            target_descriptor="Thor 07:04",
            target_label="Thor",
            raw_reply_descriptor="formal reply to Thor 07:04",
            source_confidence="tier1_reply_metadata",
            explicit_reply_metadata=True,
        )
        self.assertEqual(
            decoded["schema"],
            "MSC-TELEGRAM-REPLY-TARGET-1.0",
        )
        self.assertTrue(decoded["established"])
        self.assertEqual(decoded["target_label"], "Thor")
        self.assertEqual(decoded["target_descriptor"], "Thor 07:04")
        self.assertEqual(
            decoded["target_resolution"],
            "target_label_or_descriptor",
        )
        self.assertFalse(decoded["target_message_resolved"])
        self.assertTrue(decoded["formal_reply_is_direct_evidence"])
        self.assertTrue(decoded["response_linkage_established"])
        self.assertTrue(decoded["directed_target_established"])
        self.assertFalse(decoded["adjacency_inferred"])
        self.assertFalse(decoded["adjacency_can_establish_reply_target"])
        self.assertFalse(decoded["reply_target_proves_semantic_intent"])
        self.assertFalse(decoded["reply_target_proves_consent"])
        self.assertFalse(decoded["reply_target_moves_relational_state"])

    def test_target_label_without_reply_metadata_is_not_formal_reply(self):
        decoded = decode_reply_target(
            formal_reply=False,
            target_label="Thor",
            explicit_reply_metadata=False,
        )
        self.assertFalse(decoded["established"])
        self.assertFalse(decoded["formal_reply_is_direct_evidence"])
        self.assertEqual(decoded["target_resolution"], "unresolved")

        with self.assertRaisesRegex(
            ValueError,
            "requires formal_reply=true",
        ):
            decode_reply_target(
                formal_reply=False,
                target_label="Thor",
                explicit_reply_metadata=True,
            )


    def test_channel_classification_preserves_topology_without_exposure_inference(self):
        direct = decode_channel_classification(
            "direct_dm",
            source_confidence="canonical_reference_heading",
        )
        self.assertEqual(direct["schema"], "MSC-CHANNEL-CLASSIFICATION-1.0")
        self.assertEqual(direct["classification"], "direct_dm")
        self.assertTrue(direct["topology_known"])
        self.assertTrue(direct["is_direct_dm"])
        self.assertFalse(
            direct["channel_classification_proves_specific_exposure"]
        )
        self.assertFalse(direct["channel_classification_proves_seen"])
        self.assertFalse(direct["channel_classification_proves_reply"])
        self.assertFalse(
            direct["channel_classification_moves_relational_state"]
        )

        private_group = decode_channel_classification(
            "Telegram group",
            channel_type="private group",
            participant_count=4,
        )
        self.assertEqual(
            private_group["classification"],
            "private_group",
        )
        self.assertTrue(private_group["is_group"])
        self.assertTrue(private_group["is_private_group"])
        self.assertFalse(
            private_group["group_size_inferred_from_participant_count"]
        )

        big_group = decode_channel_classification(
            "Telegram group",
            channel_type="large-group",
            participant_count=80,
        )
        self.assertEqual(big_group["classification"], "big_group")
        self.assertTrue(big_group["is_big_group"])
        self.assertFalse(
            big_group["channel_classification_proves_specific_exposure"]
        )

        presence = decode_channel_classification(
            "online status",
            presence_only=True,
        )
        self.assertEqual(presence["classification"], "presence")
        self.assertTrue(presence["is_presence_only"])
        self.assertFalse(presence["channel_classification_proves_seen"])

        unresolved = decode_channel_classification("group")
        self.assertEqual(
            unresolved["classification"],
            "group_unspecified",
        )
        self.assertFalse(unresolved["topology_known"])

        unknown = decode_channel_classification("The Squad")
        self.assertEqual(unknown["classification"], "unknown")
        self.assertFalse(unknown["topology_known"])

        with self.assertRaisesRegex(
            ValueError,
            "both private_group and big_group",
        ):
            decode_channel_classification(
                "group",
                private_group=True,
                big_group=True,
            )


    def test_direct_dm_is_recipient_specific_without_seen_credit(self):
        channel = decode_channel_classification(
            "direct_dm",
            source_confidence="canonical_reference_heading",
        )
        exposure = decode_exposure_context(
            channel,
            target_label="Els",
            seen_by=[],
            source_confidence="canonical_reference_heading",
        )
        self.assertEqual(
            exposure["state"],
            "direct_channel_exposure_unresolved",
        )
        self.assertEqual(exposure["recipient_scope"], "single_counterpart")
        self.assertTrue(
            exposure["specific_recipient_channel_established"]
        )
        self.assertFalse(
            exposure["target_specific_exposure_established"]
        )
        self.assertFalse(exposure["direct_dm_specificity_proves_seen"])
        self.assertFalse(exposure["direct_dm_specificity_proves_reply"])
        self.assertFalse(exposure["exposure_moves_relational_state"])

    def test_big_group_activity_does_not_prove_specific_viewer_exposure(self):
        channel = decode_channel_classification(
            "Telegram group",
            channel_type="big_group",
            participant_count=80,
        )
        unresolved = decode_exposure_context(
            channel,
            target_label="Els",
            seen_by=[],
            group_activity_observed=True,
            source_confidence="tier1_group_screenshot",
        )
        self.assertEqual(
            unresolved["schema"],
            "MSC-TELEGRAM-EXPOSURE-1.0",
        )
        self.assertEqual(
            unresolved["state"],
            "big_group_specific_exposure_unresolved",
        )
        self.assertTrue(unresolved["group_activity_observed"])
        self.assertFalse(
            unresolved["target_specific_exposure_established"]
        )
        self.assertFalse(
            unresolved["big_group_presence_proves_specific_exposure"]
        )
        self.assertFalse(
            unresolved["group_activity_proves_specific_exposure"]
        )
        self.assertTrue(
            unresolved["specific_exposure_requires_viewer_evidence"]
        )
        self.assertFalse(unresolved["exposure_moves_relational_state"])

        established = decode_exposure_context(
            channel,
            target_label="Els",
            seen_by=["Els"],
            group_activity_observed=True,
            source_confidence="tier1_message_details",
        )
        self.assertEqual(
            established["state"],
            "target_specific_exposure_established",
        )
        self.assertTrue(
            established["target_specific_exposure_established"]
        )
        self.assertEqual(
            established["viewer_specific_exposure_labels"],
            ["Els"],
        )
        self.assertEqual(
            established["basis"],
            "viewer_specific_read_evidence",
        )
        self.assertFalse(established["exposure_proves_reply"])
        self.assertFalse(established["exposure_proves_intent"])

    def test_presence_does_not_prove_message_view(self):
        presence = decode_presence(
            online=True,
            raw_status_text="online",
            observed_at="2026-09-12T16:01:00+00:00",
            source_confidence="tier1_profile_status",
        )
        self.assertEqual(
            presence["schema"],
            "MSC-TELEGRAM-PRESENCE-1.0",
        )
        self.assertEqual(presence["state"], "online_now")
        self.assertTrue(presence["presence_context_only"])
        self.assertFalse(presence["message_specific"])
        self.assertFalse(presence["proves_specific_message_seen"])
        self.assertFalse(presence["creates_message_seen_at"])
        self.assertFalse(presence["proves_reply"])
        self.assertFalse(presence["presence_moves_relational_state"])

        exact = decode_presence(
            exact_last_seen_at="2026-09-12T16:02:00+00:00",
            source_confidence="tier1_profile_status",
        )
        self.assertEqual(exact["precision"], "exact")
        self.assertFalse(exact["proves_specific_message_seen"])
        self.assertFalse(exact["creates_message_seen_at"])

        with self.assertRaisesRegex(
            ValueError,
            "exact last-seen time",
        ):
            decode_presence(exact_last_seen_at="yesterday afternoon")

    def test_post_view_latency_is_preferred_over_send_to_reply(self):
        timing = decode_response_timing(
            sent_at="2026-09-12T16:00:00+00:00",
            seen_at="2026-09-12T16:10:00+00:00",
            reply_at="2026-09-12T16:10:20+00:00",
        )
        self.assertEqual(timing["send_to_reply_seconds"], 620.0)
        self.assertEqual(timing["post_view_latency_seconds"], 20.0)
        self.assertEqual(timing["classification"], "immediate_post_view")
        self.assertEqual(timing["preferred_latency"], "post_view")
        self.assertFalse(timing["intent_inferred"])

    def test_availability_and_willingness_are_not_collapsed(self):
        blocked_yes = decode_availability_willingness(
            accepted_now=False,
            deferred_language=True,
            external_constraint_disclosed=True,
            later_reinitiated=True,
        )
        self.assertEqual(
            blocked_yes["classification"],
            "deferred_yes_temporarily_blocked",
        )
        self.assertEqual(blocked_yes["availability"], "closed")
        self.assertEqual(blocked_yes["willingness"], "open")
        self.assertFalse(blocked_yes["relational_contraction_inferred"])

        unresolved = decode_availability_willingness(
            accepted_now=False,
            deferred_language=True,
        )
        self.assertEqual(unresolved["willingness"], "unknown")

    def test_content_intensity_is_independent_from_dyadic_intensity(self):
        result = decode_domain_response(
            response_occurred=True,
            semantic_valence=0.1,
            content_intensity=0.95,
            dyadic_intensity=0.05,
            directedness=0.1,
            reciprocity_level=2,
            target_class="third_party",
            gate_effect=None,
        )
        self.assertEqual(result["content_intensity"], 0.95)
        self.assertEqual(result["dyadic_intensity"], 0.05)
        self.assertFalse(result["content_equals_dyadic"])
        self.assertFalse(result["consent_inferred"])
        self.assertFalse(result["partner_selection_inferred"])

    def test_structured_interaction_observation_preserves_action_fields(self):
        decoded = decode_interaction_observation(
            {
                "event_time": "2026-09-14T07:39:00-05:00",
                "channel": "The Squad",
                "reply_to": "Thor 07:04",
                "response_occurred": True,
                "response_mode": "formal_reply",
                "directedness": 1.0,
                "reciprocity_level": 1,
                "initiator": False,
                "sustain": True,
                "escalation": None,
                "target_class": "bound_counterpart",
                "directedness_basis": "explicit_target_or_reply",
                "reciprocity_basis": "formal_reply_minimum_observed",
                "sustain_basis": "continued_multi_speaker_packet",
                "source_tier": "tier2",
            }
        )
        self.assertTrue(decoded["response"]["response_occurred"])
        self.assertEqual(decoded["response"]["directedness"], 1.0)
        self.assertEqual(decoded["response"]["reciprocity_level"], 1)
        self.assertTrue(decoded["sustain"])
        self.assertIsNone(decoded["escalation"])
        self.assertTrue(decoded["reply_target"]["established"])
        self.assertEqual(
            decoded["reply_target"]["target_descriptor"],
            "Thor 07:04",
        )
        self.assertEqual(decoded["reply_target"]["target_label"], None)
        self.assertTrue(
            decoded["reply_target"]["formal_reply_is_direct_evidence"]
        )
        self.assertFalse(decoded["reply_target"]["adjacency_inferred"])
        self.assertFalse(decoded["semantic_text_interpretation_performed"])
        self.assertFalse(decoded["consent_inferred"])
        self.assertFalse(decoded["partner_selection_inferred"])
        self.assertFalse(decoded["enactment_inferred"])
        self.assertFalse(decoded["wall_state_mutated"])

    def test_multiple_adjacent_messages_preserve_ambiguous_target(self):
        decoded = decode_ambiguous_adjacency(
            current_message_key="els-reply",
            adjacent_prior_message_keys=[
                "thor-message-1",
                "thor-message-2",
            ],
            source_confidence="tier1_sequence_order",
        )
        self.assertEqual(
            decoded["schema"],
            "MSC-TELEGRAM-AMBIGUOUS-ADJACENCY-1.0",
        )
        self.assertTrue(decoded["ambiguous"])
        self.assertEqual(decoded["candidate_count"], 2)
        self.assertEqual(
            decoded["state"],
            "ambiguous_multiple_adjacent_candidates",
        )
        self.assertEqual(
            decoded["adjacent_prior_message_keys"],
            ["thor-message-1", "thor-message-2"],
        )
        self.assertIsNone(decoded["selected_target_message_key"])
        self.assertFalse(decoded["target_message_resolved"])
        self.assertFalse(decoded["response_linkage_established"])
        self.assertFalse(decoded["adjacency_inferred_as_reply"])
        self.assertFalse(
            decoded["adjacency_can_establish_reply_target"]
        )
        self.assertTrue(decoded["requires_explicit_reply_metadata"])

    def test_single_adjacent_message_still_does_not_establish_reply(self):
        decoded = decode_ambiguous_adjacency(
            current_message_key="els-reply",
            adjacent_prior_message_keys=["thor-message-1"],
        )
        self.assertFalse(decoded["ambiguous"])
        self.assertEqual(
            decoded["state"],
            "single_adjacent_candidate_unresolved",
        )
        self.assertFalse(decoded["target_message_resolved"])
        self.assertFalse(decoded["formal_reply_is_direct_evidence"])

    def test_adjacent_typo_correction_is_separate_from_raw_text(self):
        decoded = decode_text_correction_sequence(
            {
                "observation_key": "els-0813-a",
                "event_time": "2026-09-22T08:13:00-05:00",
                "channel": "direct_dm",
                "speaker_label": "Els",
                "text": "A but",
            },
            {
                "observation_key": "els-0813-b",
                "event_time": "2026-09-22T08:13:00-05:00",
                "channel": "direct_dm",
                "speaker_label": "Els",
                "text": "Bit",
            },
        )
        self.assertTrue(decoded["established"])
        self.assertEqual(decoded["classification"], "likely_token_correction")
        self.assertEqual(decoded["interpretation_status"], "likely_unconfirmed")
        self.assertEqual(decoded["normalized_interpretation"], "A bit")
        self.assertEqual(decoded["target_span"]["original"], "but")
        self.assertEqual(decoded["target_span"]["replacement"], "Bit")
        self.assertFalse(
            decoded["authority"]["independent_relational_evidence"]
        )
        self.assertTrue(decoded["authority"]["raw_messages_preserved"])
        self.assertFalse(decoded["authority"]["raw_message_superseded"])

    def test_ordinary_adjacent_messages_are_not_typo_corrections(self):
        decoded = decode_text_correction_sequence(
            {
                "observation_key": "els-0834-a",
                "event_time": "2026-09-22T08:34:00-05:00",
                "channel": "direct_dm",
                "speaker_label": "Els",
                "text": "Probably yes",
            },
            {
                "observation_key": "els-0834-b",
                "event_time": "2026-09-22T08:34:00-05:00",
                "channel": "direct_dm",
                "speaker_label": "Els",
                "text": "I need to finish my car",
            },
        )
        self.assertFalse(decoded["established"])
        self.assertEqual(decoded["classification"], "not_established")
        self.assertTrue(
            decoded["authority"]["independent_relational_evidence"]
        )

    def test_trigger_fed_spike_does_not_become_structural_state(self):
        spike = classify_spike(
            pre_baseline=10,
            peak=35,
            post_baseline=11,
            trigger_count=4,
            trigger_dependency=0.9,
            reinitiated_without_original_trigger=False,
        )
        self.assertEqual(spike["classification"], "context_fed_spike_train")
        self.assertFalse(spike["peak_equals_structural_state"])
        self.assertAlmostEqual(spike["effective_sustain_factor"], 0.1)

        ratchet = classify_spike(
            pre_baseline=10,
            peak=20,
            post_baseline=16,
            trigger_count=2,
            trigger_dependency=0.3,
            reinitiated_without_original_trigger=True,
        )
        self.assertEqual(ratchet["classification"], "structural_ratchet_candidate")

    def test_cross_channel_merge_preserves_formal_reply_evidence(self):
        merged = merge_channel_events(
            [
                {
                    "event_id": "b",
                    "channel": "chat-b",
                    "event_time": "2026-09-12T16:01:00+00:00",
                    "formal_reply_target": None,
                },
                {
                    "event_id": "a",
                    "channel": "chat-a",
                    "event_time": "2026-09-12T16:00:00+00:00",
                    "formal_reply_target": "message-123",
                },
            ]
        )
        self.assertEqual([item["event_id"] for item in merged], ["a", "b"])
        self.assertTrue(merged[0]["formal_reply_is_direct_evidence"])
        self.assertFalse(merged[0]["cross_chat_inference_is_formal_reply"])
        self.assertFalse(merged[1]["formal_reply_is_direct_evidence"])

    def test_packet_decoder_cannot_turn_ui_metadata_into_relational_state(self):
        decoded = decode_packet(
            {
                "checkmarks": 2,
                "sent_at": "2026-09-12T16:00:00+00:00",
                "seen_at": "2026-09-12T16:10:00+00:00",
                "reply_at": "2026-09-12T16:10:20+00:00",
                "online": True,
                "channel": "telegram",
                "source_tier": "tier1",
            }
        )
        self.assertEqual(decoded["schema"], "MSC-INTERACTION-DECODER-1.0")
        self.assertTrue(decoded["delivery"]["seen"])
        self.assertEqual(
            decoded["timing"]["classification"],
            "immediate_post_view",
        )
        self.assertFalse(decoded["ui_metadata_moves_relational_state"])
        self.assertFalse(decoded["presence_proves_view"])
        self.assertFalse(decoded["missing_response_proves_disengagement"])


if __name__ == "__main__":
    unittest.main()
