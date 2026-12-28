import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from services.migrations.msc_learning_thor_interaction import (
    interaction_candidate_from_raw_screenshot,
    materialize_learning_thor_interaction_candidate,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class LearningThorInteractionAdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        self.relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-ellie",
            label="Learning Thor",
            actor="owner-admin",
        )

    def tearDown(self):
        self.temp.cleanup()

    def binding(self):
        relation_id = self.relation["relation_id"]

        class Binding:
            @staticmethod
            def learning_thor_project_binding_for_job(job_id):
                if job_id != "job-learning-thor":
                    return None
                return {
                    "plan_id": "migration-test",
                    "relation_id": relation_id,
                    "actor_person_id": "person-thor",
                    "counterpart_person_id": "person-ellie",
                    "source_label_bindings": {
                        "Thor": "person-thor",
                        "Els": "person-ellie",
                        "Ellie": "person-ellie",
                        "Elli": "person-ellie",
                    },
                    "bound": True,
                    "source_aliases_mutated": False,
                }

        return Binding()

    @staticmethod
    def candidate():
        return {
            "candidate_id": "candidate-interaction",
            "artifact_id": "artifact-action-register",
            "job_id": "job-learning-thor",
            "source_name": "Learning Thor.zip",
            "source_project": "Learning Thor",
            "relative_path": (
                "Growth Engine Runtime/Timeline/"
                "GE_Current_Day_Event_Register_2026-09-14.jsonl"
            ),
            "artifact_sha256": "a" * 64,
            "confidence": 0.99,
            "status": "approved",
            "updated_at": "2026-09-28T18:00:00-05:00",
            "payload": {
                "schema": (
                    "MSC-LEARNING-THOR-RELATIONAL-REPLAY-CANDIDATE-1.0"
                ),
                "source_project": "Learning Thor",
                "artifact_class": "GROWTH_ENGINE_RUNTIME_OR_CONFIG",
                "replay_role": "interaction_action_sensor",
                "interaction_candidate": {
                    "schema": "MSC-LT-INTERACTION-CANDIDATE-1.0",
                    "status": "candidate_ready",
                    "source_kind": "current_day_growth_register",
                    "observation_count": 3,
                    "source_policy": {
                        "raw_source": False,
                        "derived_runtime_copy": True,
                        "runtime_eligible": False,
                        "event_origin": "migrated_legacy_derivation",
                        "source_tier": "tier2",
                    },
                    "observations": [
                        {
                            "observation_key": "packet-1-message-1",
                            "packet_index": 1,
                            "event_sequence": 1,
                            "message_index": 1,
                            "event_time": "2026-09-14T07:04:00-05:00",
                            "channel": "The Squad",
                            "speaker_label": "Thor",
                            "target_label": None,
                            "reply_to": None,
                            "modality": "text",
                            "text": "First day of training",
                            "response_occurred": None,
                            "directedness": None,
                            "reciprocity_level": None,
                            "initiator": True,
                            "initiator_basis": (
                                "first_reviewed_message_in_packet"
                            ),
                            "sustain": None,
                            "escalation": None,
                        },
                        {
                            "observation_key": "packet-1-message-2",
                            "packet_index": 1,
                            "event_sequence": 1,
                            "message_index": 2,
                            "event_time": "2026-09-14T07:39:00-05:00",
                            "channel": "The Squad",
                            "speaker_label": "Els",
                            "target_label": "Thor",
                            "reply_to": "Thor 07:04",
                            "modality": "text",
                            "text": "Best of luck",
                            "response_occurred": True,
                            "response_mode": "formal_reply",
                            "directedness": 1.0,
                            "directedness_basis": (
                                "explicit_target_or_reply"
                            ),
                            "reciprocity_level": 1,
                            "reciprocity_basis": (
                                "formal_reply_minimum_observed"
                            ),
                            "initiator": None,
                            "sustain": None,
                            "escalation": None,
                        },
                        {
                            "observation_key": "packet-1-message-3",
                            "packet_index": 1,
                            "event_sequence": 1,
                            "message_index": 3,
                            "event_time": "2026-09-14T08:13:00-05:00",
                            "channel": "The Squad",
                            "speaker_label": "Thor",
                            "target_label": "Els",
                            "reply_to": "Els 07:39",
                            "modality": "text",
                            "text": "Got here with seconds to spare",
                            "response_occurred": True,
                            "response_mode": "formal_reply",
                            "directedness": 1.0,
                            "directedness_basis": (
                                "explicit_target_or_reply"
                            ),
                            "reciprocity_level": 1,
                            "reciprocity_basis": (
                                "formal_reply_minimum_observed"
                            ),
                            "initiator": None,
                            "sustain": True,
                            "sustain_basis": (
                                "continued_multi_speaker_packet"
                            ),
                            "escalation": None,
                        },
                    ],
                },
            },
        }


    def test_organizational_metadata_not_relational_corroboration(self):
        from services.ingest.msc_source_tier import govern_contextual_telemetry
        for kind in ("chat_folder_membership", "pinned_chat", "unread_counter"):
            for tier in ("tier1", "tier2", "tier3"):
                with self.subTest(kind=kind, tier=tier):
                    result = govern_contextual_telemetry(telemetry_kind=kind, source_tier=tier)
                    self.assertEqual(result["source_tier"], tier)
                    self.assertTrue(result["organizational_or_account_ui_only"])
                    for key in ("eligible_for_contextual_corroboration",
                                "eligible_for_relational_evidence",
                                "eligible_for_action_or_episode_credit",
                                "eligible_for_relational_corroboration",
                                "proves_other_person_attention", "live_runtime_eligible",
                                "moves_relational_state"):
                        self.assertFalse(result[key])

    def test_organizational_source_rows_fail_before_writes(self):
        for kind in ("chat_folder_membership", "pinned_chat", "unread_counter"):
            candidate = self.candidate()
            interaction = candidate["payload"]["interaction_candidate"]
            interaction["observations"].append({"observation_key": "ui-1",
                "event_time": "2026-09-14T07:04:00-05:00", "metadata": {kind: {}},
                "text": "not message evidence"})
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, "OFFLINE-26"):
                materialize_learning_thor_interaction_candidate(
                    candidate, migration_store=self.binding(), relational_store=self.store,
                    actor="owner-admin")
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM evidence_events").fetchone()[0], 0)

    def test_organizational_candidate_source_policy_fails_before_writes(self):
        candidate = self.candidate()
        candidate["payload"]["interaction_candidate"]["source_policy"]["content_origin"] = "telegram_pinned_chat"
        with self.assertRaisesRegex(ValueError, "NONRELATIONAL-270"):
            materialize_learning_thor_interaction_candidate(candidate, migration_store=self.binding(),
                relational_store=self.store, actor="owner-admin")
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM evidence_events").fetchone()[0], 0)

    def test_organizational_context_and_actor_telemetry_blocked(self):
        common = {"relation_id": self.relation["relation_id"], "source_tier": "tier1",
                  "confidence": 1.0, "source_ref": "fixture-source", "source_kind": "raw_screenshot"}
        for kind in ("chat_folder_membership", "pinned_chat", "unread_counter"):
            with self.subTest(kind=kind):
                with self.assertRaisesRegex(ValueError, "NONRELATIONAL-270"):
                    self.store.add_context(**common, context_key=kind, value=1)
                with self.assertRaisesRegex(ValueError, "NONRELATIONAL-270"):
                    self.store.record_actor_telemetry(**common, person_id="person-thor",
                        metric_key=kind, value=1, observed_at="2026-09-14T07:04:00-05:00")
                with self.assertRaisesRegex(ValueError, "NONRELATIONAL-270"):
                    self.store.add_context(**common, context_key="generic", value={"metadata": {kind: {}}})
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM context_records").fetchone()[0], 0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM actor_telemetry").fetchone()[0], 0)

    def test_organizational_text_origin_and_legacy_event_blocked(self):
        relation_id = self.relation["relation_id"]
        for kind in ("chat_folder_membership", "pinned_chat", "unread_counter"):
            row = self.store.record_event(relation_id=relation_id, source_kind="raw_screenshot",
                source_ref="fixture-source", source_revision_id="v1", evidence_unit_id=kind,
                event_time="2026-09-14T07:04:00-05:00",
                available_to_engine_at="2026-09-14T07:04:00-05:00",
                source_tier="tier1", modality="text", summary="fixture", runtime_eligible=False)
            with self.assertRaisesRegex(ValueError, "NONRELATIONAL-270"):
                self.store.record_text_evidence(relation_id=relation_id, event_id=row["event_id"],
                    raw_text="fixture", content_origin=kind)
            # Synthetic pre-guard legacy row, not a production rewrite.
            with self.store.connect() as c:
                c.execute("UPDATE evidence_events SET coverage_json=? WHERE event_id=?",
                    (json.dumps({kind: {}}), row["event_id"]))
            with self.assertRaisesRegex(ValueError, "NONRELATIONAL-270"):
                self.store.record_text_evidence(relation_id=relation_id, event_id=row["event_id"],
                    raw_text="fixture", content_origin="raw_message")
            with self.assertRaisesRegex(ValueError, "OFFLINE-26"):
                self.store.record_action_observation(relation_id=relation_id, event_id=row["event_id"],
                    domain="interaction", observed_or_received="observed", confidence=1.0)
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM evidence_text_payloads").fetchone()[0], 0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM action_observations").fetchone()[0], 0)

    def test_organizational_guard_does_not_scan_message_text(self):
        from services.ingest.msc_source_tier import require_nonrelational_chat_ui
        require_nonrelational_chat_ui(provenance={"text": "pinned chat and unread counter"})
        require_nonrelational_chat_ui(provenance={"schema": "ordinary_message", "raw_text": "chat_folder_membership"})

    def test_story_availability_context_is_not_action_or_view(self):
        candidate = self.candidate()
        interaction = candidate["payload"]["interaction_candidate"]
        interaction["source_policy"].update({"runtime_eligible": True})
        interaction["observations"] = [{
            "observation_key": "availability-1",
            "event_time": "2026-09-14T07:04:00-05:00",
            "story_availability": {"ui_signal": "green_avatar_ring",
                "account_ref": "account-a", "observer_account_ref": "account-b",
                "source_ref": "artifact-action-register", "era": "current"},
        }]
        result = materialize_learning_thor_interaction_candidate(
            candidate, migration_store=self.binding(), relational_store=self.store, actor="owner-admin")
        self.assertTrue(result["materialized"])
        self.assertEqual(result["story_availability_context_count"], 1)
        self.assertEqual(result["action_observation_count"], 0)
        self.assertEqual(result["episode_count"], 0)
        self.assertEqual(result["text_payload_count"], 0)
        self.assertEqual(result["runtime_eligible_events"], 0)
        self.assertFalse(result["writes"]["live_runtime_evidence"])
        with self.store.connect() as c:
            row = c.execute("SELECT * FROM evidence_events WHERE relation_id=?",
                            (self.relation["relation_id"],)).fetchone()
        self.assertFalse(row["runtime_eligible"])
        self.assertIsNone(row["episode_id"])
        coverage = json.loads(row["coverage_json"])
        self.assertIsNone(coverage["telegram_story_availability"]["story_viewed"])
        self.assertFalse(coverage["contextual_telemetry_governance"]["proves_story_viewed"])
        with self.assertRaisesRegex(ValueError, "availability cannot create action evidence"):
            self.store.record_action_observation(
                relation_id=self.relation["relation_id"], event_id=row["event_id"],
                domain="interaction", observed_or_received="received", confidence=1.0)

    def test_mixed_availability_message_claim_rejected_before_writes(self):
        candidate = self.candidate()
        interaction = candidate["payload"]["interaction_candidate"]
        interaction["observations"].append({
            "event_time": "2026-09-14T07:04:00-05:00",
            "telemetry_kind": "telegram_story_availability",
            "seen_at": "2026-09-14T07:04:00-05:00",
        })
        with self.assertRaisesRegex(ValueError, "separate availability"):
            materialize_learning_thor_interaction_candidate(
                candidate, migration_store=self.binding(), relational_store=self.store, actor="owner-admin")
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM evidence_events").fetchone()[0], 0)

    def test_native_availability_label_cannot_request_live_event(self):
        row = self.store.record_event(
            relation_id=self.relation["relation_id"], source_kind="telegram_story_availability",
            source_ref="synthetic-source", source_revision_id="v1", evidence_unit_id="ui-1",
            event_time="2026-09-14T07:04:00-05:00",
            available_to_engine_at="2026-09-14T07:04:00-05:00",
            source_tier="tier1", modality="text", summary="availability",
            runtime_eligible=True)
        self.assertFalse(row["runtime_eligible"])
        with self.assertRaisesRegex(ValueError, "availability cannot create action evidence"):
            self.store.record_action_observation(
                relation_id=self.relation["relation_id"], event_id=row["event_id"],
                domain="interaction", observed_or_received="observed", confidence=1.0)

    def test_native_availability_cannot_embed_view_receipt(self):
        with self.assertRaisesRegex(ValueError, "separate availability"):
            self.store.record_event(
                relation_id=self.relation["relation_id"], source_kind="telegram_story_availability",
                source_ref="synthetic-source", source_revision_id="v1", evidence_unit_id="ui-2",
                event_time="2026-09-14T07:04:00-05:00",
                available_to_engine_at="2026-09-14T07:04:00-05:00",
                source_tier="tier1", modality="story_availability", summary="availability",
                coverage={"telegram_seen_at": "2026-09-14T07:04:00-05:00"})

    def test_derived_register_materializes_non_live_events_and_actions(self):
        result = materialize_learning_thor_interaction_candidate(
            self.candidate(),
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])
        self.assertEqual(result["event_count"], 3)
        self.assertEqual(result["action_observation_count"], 3)
        self.assertEqual(result["text_payload_count"], 3)
        self.assertEqual(result["runtime_eligible_events"], 0)
        self.assertFalse(result["writes"]["live_runtime_evidence"])

        with self.store.connect() as c:
            events = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=? ORDER BY event_time
                """,
                (self.relation["relation_id"],),
            ).fetchall()
            actions = c.execute(
                """
                SELECT * FROM action_observations
                WHERE relation_id=? ORDER BY created_at
                """,
                (self.relation["relation_id"],),
            ).fetchall()
        self.assertEqual(len(events), 3)
        self.assertTrue(
            all(
                row["event_origin"] == "migrated_legacy_derivation"
                for row in events
            )
        )
        self.assertTrue(
            all(not bool(row["runtime_eligible"]) for row in events)
        )
        self.assertEqual(events[1]["actor_person_id"], "person-ellie")
        self.assertEqual(events[1]["target_person_id"], "person-thor")
        self.assertTrue(bool(actions[0]["initiator"]))
        self.assertTrue(bool(actions[1]["response_occurred"]))
        self.assertEqual(actions[1]["directedness"], 1.0)
        self.assertEqual(actions[1]["reciprocity_level"], 1)
        self.assertTrue(bool(actions[2]["sustain"]))
        self.assertIsNone(actions[2]["escalation"])

        reply_event = self.store._event(events[1])
        reply_target = reply_event["coverage"]["telegram_reply_target"]
        self.assertEqual(
            reply_target["schema"],
            "MSC-TELEGRAM-REPLY-TARGET-1.0",
        )
        self.assertTrue(reply_target["established"])
        self.assertEqual(reply_target["target_label"], "Thor")
        self.assertEqual(
            reply_target["target_descriptor"],
            "Thor 07:04",
        )
        self.assertFalse(reply_target["target_message_resolved"])
        self.assertFalse(reply_target["adjacency_inferred"])
        self.assertFalse(reply_target["reply_target_moves_relational_state"])

        action_metadata = json.loads(actions[1]["metadata_json"])
        self.assertTrue(
            action_metadata["telegram_reply_target"]["established"]
        )
        self.assertEqual(
            action_metadata["telegram_reply_target"]["target_label"],
            "Thor",
        )

    def test_materialization_is_idempotent_for_events_and_actions(self):
        first = materialize_learning_thor_interaction_candidate(
            self.candidate(),
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        second = materialize_learning_thor_interaction_candidate(
            self.candidate(),
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertEqual(first["deduplicated_events"], 0)
        self.assertEqual(first["deduplicated_actions"], 0)
        self.assertEqual(second["deduplicated_events"], 3)
        self.assertEqual(second["deduplicated_actions"], 3)
        self.assertEqual(second["deduplicated_text_payloads"], 3)
        with self.store.connect() as c:
            event_count = c.execute(
                "SELECT COUNT(*) FROM evidence_events WHERE relation_id=?",
                (self.relation["relation_id"],),
            ).fetchone()[0]
            action_count = c.execute(
                "SELECT COUNT(*) FROM action_observations WHERE relation_id=?",
                (self.relation["relation_id"],),
            ).fetchone()[0]
        self.assertEqual(event_count, 3)
        self.assertEqual(action_count, 3)

    def test_raw_source_policy_is_live_eligible_without_changing_decoder(self):
        candidate = copy.deepcopy(self.candidate())
        candidate["artifact_id"] = "artifact-raw-source"
        candidate["artifact_sha256"] = "b" * 64
        candidate["relative_path"] = "Source Screenshots/2026-09-14/15633.jpg"
        policy = candidate["payload"]["interaction_candidate"][
            "source_policy"
        ]
        policy.update({
            "raw_source": True,
            "derived_runtime_copy": False,
            "runtime_eligible": True,
            "event_origin": "migrated_legacy_source",
            "source_tier": "tier1",
        })
        result = materialize_learning_thor_interaction_candidate(
            candidate,
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertEqual(result["runtime_eligible_events"], 3)
        self.assertTrue(result["writes"]["live_runtime_evidence"])
        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT event_origin,runtime_eligible
                FROM evidence_events
                WHERE source_ref=?
                """,
                ("artifact-raw-source",),
            ).fetchall()
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(bool(row["runtime_eligible"]) for row in rows))
        self.assertTrue(
            all(row["event_origin"] == "migrated_legacy_source" for row in rows)
        )

    def test_screenshot_canonical_decode_materializes_timezone_aware_clock(self):
        candidate = self.candidate()
        candidate["artifact_id"] = "artifact-clock-source"
        candidate["artifact_sha256"] = "9" * 64
        interaction = candidate["payload"]["interaction_candidate"]
        interaction["source_policy"].update({
            "raw_source": True,
            "raw_asset_anchor": True,
            "derived_runtime_copy": False,
            "runtime_eligible": True,
            "event_origin": "migrated_legacy_source",
            "source_tier": "tier1",
        })
        interaction["observations"] = [
            {
                "observation_key": "clock-message-1",
                "event_time": "2026-09-15T07:40:00",
                "source_time_precision": "minute_local",
                "source_timezone": "America/Chicago (CDT)",
                "channel": "direct_dm",
                "speaker_label": "Els",
                "target_label": "Thor",
                "reply_to": "formal reply to Thor",
                "linked_screenshot_names": ["15621.jpg"],
                "linked_screenshot_archive_refs": [
                    {
                        "schema": "MSC-SCREENSHOT-ARCHIVE-LINK-1.0",
                        "status": "linked",
                        "requested_filename": "15621.jpg",
                        "artifact_id": "artifact-screenshot-15621",
                        "relative_path": (
                            "Source Screenshots/2026-09-15 Live/15621.jpg"
                        ),
                        "source_identity": {
                            "schema": "MSC-SOURCE-IDENTITY-1.0",
                            "content_identity": "sha256:" + ("8" * 64),
                            "occurrence_identity": "source-occurrence:test",
                        },
                        "immutable_archive": {
                            "schema": "MSC-IMMUTABLE-SOURCE-ARCHIVE-1.0",
                            "archive_path": "/data/source-archive/8/15621.jpg",
                            "sha256": "8" * 64,
                            "immutable": True,
                            "write_once": True,
                            "derived_engines_may_rewrite": False,
                        },
                        "filename_only_link_is_authoritative": False,
                        "derived_engines_may_rewrite": False,
                    }
                ],
                "modality": "text",
                "text": "Timezone-aware source message",
                "response_occurred": True,
                "directedness": 1.0,
                "directedness_basis": "canonical_formal_reply_target",
                "reciprocity_level": 1,
                "reciprocity_basis": "canonical_formal_reply_minimum_observed",
            }
        ]
        result = materialize_learning_thor_interaction_candidate(
            candidate,
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertTrue(result["ok"])
        with self.store.connect() as c:
            row = c.execute(
                "SELECT * FROM evidence_events WHERE evidence_unit_id=?",
                ("clock-message-1",),
            ).fetchone()
            action_row = c.execute(
                """
                SELECT * FROM action_observations
                WHERE source_action_key=?
                """,
                ("clock-message-1",),
            ).fetchone()
        event = self.store._event(row)
        action_metadata = json.loads(action_row["metadata_json"])
        archive_links = event["coverage"]["screenshot_archive_links"]
        self.assertEqual(len(archive_links), 1)
        self.assertEqual(
            archive_links[0]["artifact_id"],
            "artifact-screenshot-15621",
        )
        self.assertEqual(
            archive_links[0]["source_identity"]["content_identity"],
            "sha256:" + ("8" * 64),
        )
        self.assertEqual(
            action_metadata["linked_screenshot_archive_refs"][0][
                "artifact_id"
            ],
            "artifact-screenshot-15621",
        )
        self.assertFalse(
            action_metadata["linked_screenshot_archive_refs"][0][
                "filename_only_link_is_authoritative"
            ]
        )
        self.assertEqual(event["event_time"], "2026-09-15T07:40:00-05:00")
        self.assertEqual(
            event["bitemporal_clock"]["event_timezone"],
            "America/Chicago",
        )
        self.assertEqual(
            event["bitemporal_clock"]["chronology_authority"],
            "event_time",
        )

    def test_exact_raw_text_preserves_typo_whitespace_newlines_and_unicode(self):
        exact = "  I siad yes??\nDont fix teh typo 😅  "
        candidate = self.candidate()
        source = candidate["payload"]["interaction_candidate"][
            "observations"
        ][0]
        source["text"] = exact
        result = materialize_learning_thor_interaction_candidate(
            candidate,
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])
        with self.store.connect() as c:
            event_row = c.execute(
                """
                SELECT event_id FROM evidence_events
                WHERE relation_id=? AND evidence_unit_id=?
                """,
                (
                    self.relation["relation_id"],
                    source["observation_key"],
                ),
            ).fetchone()
        self.assertIsNotNone(event_row)
        payload = self.store.text_evidence_for_event(
            event_row["event_id"]
        )
        self.assertEqual(payload["raw_text"], exact)
        self.assertEqual(
            payload["raw_text_sha256"],
            hashlib.sha256(exact.encode("utf-8")).hexdigest(),
        )
        self.assertEqual(
            payload["utf8_byte_length"],
            len(exact.encode("utf-8")),
        )
        self.assertEqual(payload["character_length"], len(exact))
        self.assertFalse(payload["normalization_performed"])
        self.assertIsNone(payload["normalized_text"])
        self.assertTrue(payload["raw_text_hash_verified"])
        with self.store.connect() as c:
            stored_event = c.execute(
                "SELECT metadata_json FROM evidence_events WHERE event_id=?",
                (event_row["event_id"],),
            ).fetchone()
        metadata = json.loads(stored_event["metadata_json"])
        self.assertEqual(metadata["message_text"], exact)
        self.assertEqual(
            metadata["raw_text_payload_authority"],
            "evidence_text_payloads",
        )
        self.assertEqual(
            metadata["raw_text_sha256"],
            hashlib.sha256(exact.encode("utf-8")).hexdigest(),
        )
        with self.assertRaisesRegex(
            ValueError,
            "raw text payload is immutable",
        ):
            self.store.record_text_evidence(
                relation_id=self.relation["relation_id"],
                event_id=event_row["event_id"],
                raw_text=exact.strip(),
                content_origin="learning_thor_message_source",
            )

    def test_learning_thor_typo_correction_sequence_preserves_both_turns(self):
        candidate = self.candidate()
        interaction = candidate["payload"]["interaction_candidate"]
        interaction["observations"] = [
            {
                "observation_key": "els-0813-status",
                "message_index": 1,
                "event_time": "2026-09-22T08:13:00-05:00",
                "channel": "direct_dm",
                "speaker_label": "Els",
                "target_label": "Thor",
                "modality": "text",
                "text": "Morning not really",
            },
            {
                "observation_key": "els-0813-typo",
                "message_index": 2,
                "event_time": "2026-09-22T08:13:00-05:00",
                "channel": "direct_dm",
                "speaker_label": "Els",
                "target_label": "Thor",
                "modality": "text",
                "text": "A but",
            },
            {
                "observation_key": "els-0813-correction",
                "message_index": 3,
                "event_time": "2026-09-22T08:13:00-05:00",
                "channel": "direct_dm",
                "speaker_label": "Els",
                "target_label": "Thor",
                "modality": "text",
                "text": "Bit",
            },
        ]
        result = materialize_learning_thor_interaction_candidate(
            candidate,
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])
        self.assertEqual(result["event_count"], 3)
        self.assertEqual(result["text_payload_count"], 3)
        self.assertEqual(result["text_correction_sequence_count"], 1)

        with self.store.connect() as c:
            events = {
                row["evidence_unit_id"]: row
                for row in c.execute(
                    """
                    SELECT *
                    FROM evidence_events
                    WHERE relation_id=?
                    """,
                    (self.relation["relation_id"],),
                ).fetchall()
            }
        typo = self.store.text_evidence_for_event(
            events["els-0813-typo"]["event_id"]
        )
        correction = self.store.text_evidence_for_event(
            events["els-0813-correction"]["event_id"]
        )
        self.assertEqual(typo["raw_text"], "A but")
        self.assertEqual(correction["raw_text"], "Bit")
        self.assertIsNone(typo["normalized_text"])
        self.assertIsNone(correction["normalized_text"])
        typo_event = self.store._event(events["els-0813-typo"])
        correction_event = self.store._event(
            events["els-0813-correction"]
        )
        self.assertFalse(
            typo_event["coverage"][
                "text_correction_independent_relational_evidence"
            ]
        )
        self.assertFalse(
            correction_event["coverage"][
                "text_correction_independent_relational_evidence"
            ]
        )
        with self.store.connect() as c:
            action_rows = c.execute(
                """
                SELECT event_id,metadata_json
                FROM action_observations
                WHERE event_id IN (?,?)
                """,
                (
                    events["els-0813-typo"]["event_id"],
                    events["els-0813-correction"]["event_id"],
                ),
            ).fetchall()
        self.assertEqual(len(action_rows), 2)
        self.assertTrue(
            all(
                not json.loads(row["metadata_json"])[
                    "independent_relational_evidence"
                ]
                for row in action_rows
            )
        )
        self.assertIsNone(events["els-0813-typo"]["supersedes_event_id"])
        self.assertIsNone(
            events["els-0813-correction"]["supersedes_event_id"]
        )

        sequences = self.store.text_correction_sequences(
            self.relation["relation_id"]
        )
        self.assertEqual(len(sequences), 1)
        sequence = sequences[0]
        self.assertEqual(
            sequence["classification"],
            "likely_token_correction",
        )
        self.assertEqual(
            sequence["interpretation_status"],
            "likely_unconfirmed",
        )
        self.assertEqual(
            sequence["normalized_interpretation"],
            "A bit",
        )
        self.assertEqual(
            sequence["original_event_id"],
            events["els-0813-typo"]["event_id"],
        )
        self.assertEqual(
            sequence["correction_event_id"],
            events["els-0813-correction"]["event_id"],
        )
        self.assertTrue(
            sequence["authority"]["raw_messages_preserved"]
        )
        self.assertFalse(
            sequence["authority"]["raw_messages_superseded"]
        )

        second = materialize_learning_thor_interaction_candidate(
            candidate,
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertEqual(
            second["deduplicated_text_correction_sequences"],
            1,
        )

    def test_raw_text_hash_mismatch_rejects_before_event_write(self):
        candidate = self.candidate()
        source = candidate["payload"]["interaction_candidate"][
            "observations"
        ][0]
        source["raw_text"] = source["text"]
        source["raw_text_sha256"] = "0" * 64
        with self.assertRaisesRegex(
            ValueError,
            "raw_text SHA-256",
        ):
            materialize_learning_thor_interaction_candidate(
                candidate,
                migration_store=self.binding(),
                relational_store=self.store,
                actor="owner-admin",
            )
        with self.store.connect() as c:
            event_count = c.execute(
                """
                SELECT COUNT(*) FROM evidence_events
                WHERE relation_id=?
                """,
                (self.relation["relation_id"],),
            ).fetchone()[0]
            text_count = c.execute(
                """
                SELECT COUNT(*) FROM evidence_text_payloads
                WHERE relation_id=?
                """,
                (self.relation["relation_id"],),
            ).fetchone()[0]
        self.assertEqual(event_count, 0)
        self.assertEqual(text_count, 0)

    def test_screenshot_canonical_decode_builds_raw_tier_candidate(self):
        section = {
            "group_id": "group-raw-1",
            "section_sha256": "c" * 64,
            "reference_path": "Thor-Ellie Timeline 2026-09-15.md",
            "channel": "direct_dm",
            "channel_type": "direct_dm",
            "channel_source_confidence": (
                "canonical_reference_heading"
            ),
            "linked_screenshot_names": ["15621.jpg", "15623.jpg"],
            "linked_screenshot_archive_refs": [
                {
                    "schema": "MSC-SCREENSHOT-ARCHIVE-LINK-1.0",
                    "status": "linked",
                    "requested_filename": "15621.jpg",
                    "artifact_id": "artifact-screenshot-15621",
                    "source_identity": {
                        "schema": "MSC-SOURCE-IDENTITY-1.0",
                        "content_identity": "sha256:" + ("7" * 64),
                    },
                    "filename_only_link_is_authoritative": False,
                    "derived_engines_may_rewrite": False,
                },
                {
                    "schema": "MSC-SCREENSHOT-ARCHIVE-LINK-1.0",
                    "status": "unresolved_missing_filename",
                    "requested_filename": "15623.jpg",
                    "source_identity_established": False,
                    "filename_only_link_is_authoritative": False,
                    "derived_engines_may_rewrite": False,
                },
            ],
            "messages": [
                {
                    "message_key": "group-raw-1-message-1",
                    "event_time": "2026-09-15T07:40:00",
                    "source_time_precision": "minute_local",
                    "source_timezone": "America/Chicago (CDT)",
                    "speaker_label": "Els",
                    "target_label": "Thor",
                    "reply_descriptor": "formal reply to Thor 07:04",
                    "reply_target_metadata": {
                        "schema": "MSC-LT-TELEGRAM-REPLY-METADATA-1.0",
                        "explicit_reply_metadata": True,
                        "formal_reply": True,
                        "target_label": "Thor",
                        "target_time_label": "07:04",
                        "target_message_key": None,
                        "raw_reply_descriptor": "formal reply to Thor 07:04",
                        "source_confidence": (
                            "canonical_reference_explicit_reply_metadata"
                        ),
                        "adjacency_inferred": False,
                    },
                    "formal_reply": True,
                    "modality": "text",
                    "text": "Meeting with friends and family",
                },
                {
                    "message_key": "group-raw-1-message-2",
                    "event_time": "2026-09-15T07:41:00",
                    "source_time_precision": "minute_local",
                    "source_timezone": "America/Chicago (CDT)",
                    "speaker_label": "Thor",
                    "target_label": "Els",
                    "formal_reply": False,
                    "modality": "text",
                    "delivery_ui_signal": "✓",
                    "source_confidence": "tier1_screenshot_visible",
                    "text": "Hows your day today?",
                }
            ],
        }
        current = interaction_candidate_from_raw_screenshot({
            "artifact_class": "RAW_SCREENSHOT",
            "source_tier": "TIER1_RAW_SCREENSHOT",
            "raw_source": True,
            "evidence_credit": "eligible_once",
            "canonical_interaction_decode": [section],
        })
        self.assertIsNotNone(current)
        self.assertTrue(current["source_policy"]["runtime_eligible"])
        self.assertEqual(current["source_policy"]["source_tier"], "tier1")
        self.assertFalse(current["source_policy"]["ocr_performed"])
        obs = current["observations"][0]
        self.assertEqual(obs["directedness"], 1.0)
        self.assertEqual(obs["reciprocity_level"], 1)
        self.assertEqual(
            obs["source_ref"],
            "lt-raw-screenshot-group:group-raw-1",
        )
        self.assertEqual(obs["source_revision_id"], "c" * 64)
        self.assertEqual(obs["source_timezone"], "America/Chicago (CDT)")
        self.assertEqual(obs["channel"], "direct_dm")
        self.assertEqual(obs["channel_type"], "direct_dm")
        self.assertEqual(
            obs["channel_source_confidence"],
            "canonical_reference_heading",
        )
        self.assertEqual(obs["raw_text"], "Meeting with friends and family")
        self.assertEqual(
            obs["linked_screenshot_archive_refs"][0]["artifact_id"],
            "artifact-screenshot-15621",
        )
        self.assertEqual(
            obs["linked_screenshot_archive_refs"][1]["status"],
            "unresolved_missing_filename",
        )
        self.assertEqual(
            obs["raw_text_sha256"],
            hashlib.sha256(
                b"Meeting with friends and family"
            ).hexdigest(),
        )
        self.assertFalse(obs["normalization_performed"])
        self.assertTrue(obs["explicit_reply_metadata"])
        self.assertEqual(obs["reply_target_time_label"], "07:04")
        self.assertIsNone(obs["reply_target_message_key"])
        self.assertEqual(
            obs["reply_to"],
            "formal reply to Thor 07:04",
        )
        self.assertEqual(
            obs["reply_target_source_confidence"],
            "canonical_reference_explicit_reply_metadata",
        )

        delivery_obs = current["observations"][1]
        self.assertEqual(delivery_obs["speaker_label"], "Thor")
        self.assertIsNone(delivery_obs["checkmarks"])
        self.assertEqual(delivery_obs["delivery_ui_signal"], "✓")
        self.assertEqual(
            delivery_obs["delivery_source_confidence"],
            "tier1_screenshot_visible",
        )

        recovered = interaction_candidate_from_raw_screenshot({
            "artifact_class": "RAW_SCREENSHOT_CURRENT_RECOVERED",
            "source_tier": "TIER1_RAW_SCREENSHOT_RECOVERED",
            "raw_source": True,
            "evidence_credit": "eligible_once",
            "canonical_interaction_decode": [section],
        })
        self.assertFalse(recovered["source_policy"]["runtime_eligible"])

    def test_telegram_one_check_persists_capture_state_separately_from_later_reply(self):
        candidate = self.candidate()
        observations = candidate["payload"]["interaction_candidate"][
            "observations"
        ]
        source = observations[0]
        source["channel"] = "direct_dm"
        source["channel_type"] = "direct_dm"
        source["channel_source_confidence"] = (
            "canonical_reference_heading"
        )
        source["checkmarks"] = 1
        source["delivery_source_confidence"] = (
            "tier1_screenshot_visible"
        )
        source["reply_at"] = "2026-09-14T07:10:00-05:00"

        result = materialize_learning_thor_interaction_candidate(
            candidate,
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])
        with self.store.connect() as c:
            event_row = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=? AND evidence_unit_id=?
                """,
                (
                    self.relation["relation_id"],
                    source["observation_key"],
                ),
            ).fetchone()
            action_row = c.execute(
                """
                SELECT metadata_json
                FROM action_observations
                WHERE event_id=?
                """,
                (event_row["event_id"],),
            ).fetchone()

        event = self.store._event(event_row)
        delivery = event["coverage"]["telegram_delivery"]
        self.assertEqual(delivery["checkmark_count"], 1)
        self.assertEqual(delivery["ui_signal"], "✓")
        self.assertEqual(
            delivery["capture_state"],
            "sent_unseen_at_capture",
        )
        self.assertFalse(delivery["seen_at_capture"])
        self.assertTrue(delivery["eventual_seen_established"])
        self.assertEqual(
            delivery["eventual_seen_basis"],
            "reply_proves_prior_exposure",
        )
        # Delivery state alone establishes neither nonresponse nor response latency.
        self.assertFalse(
            delivery["no_response_inference_allowed_at_capture"]
        )
        self.assertTrue(delivery["unseen_at_capture"])
        self.assertFalse(delivery["unseen_elapsed_is_response_latency"])
        self.assertFalse(
            delivery["no_response_inference_allowed"]
        )
        self.assertFalse(delivery["delivery_ui_moves_relational_state"])
        channel = event["coverage"]["channel_classification"]
        self.assertEqual(
            channel["schema"],
            "MSC-CHANNEL-CLASSIFICATION-1.0",
        )
        self.assertEqual(channel["classification"], "direct_dm")
        self.assertEqual(
            channel["source_confidence"],
            "canonical_reference_heading",
        )
        self.assertFalse(
            channel["channel_classification_proves_specific_exposure"]
        )
        self.assertFalse(
            channel["channel_classification_moves_relational_state"]
        )
        self.assertEqual(
            event["coverage"][
                "telegram_delivery_source_confidence"
            ],
            "tier1_screenshot_visible",
        )

        action_metadata = json.loads(action_row["metadata_json"])
        self.assertEqual(
            action_metadata["channel_classification"][
                "classification"
            ],
            "direct_dm",
        )
        self.assertFalse(
            action_metadata["channel_classification"][
                "channel_classification_proves_seen"
            ]
        )
        self.assertEqual(
            action_metadata["telegram_delivery"]["capture_state"],
            "sent_unseen_at_capture",
        )
        self.assertTrue(
            action_metadata["telegram_delivery"][
                "eventual_seen_established"
            ]
        )
        self.assertEqual(
            action_metadata[
                "telegram_delivery_source_confidence"
            ],
            "tier1_screenshot_visible",
        )

    def test_presence_telemetry_persists_without_message_seen_state(self):
        candidate = self.candidate()
        candidate["payload"]["interaction_candidate"]["observations"] = [
            {
                "observation_key": "presence-els-1",
                "event_time": "2026-09-23T17:58:00-05:00",
                "channel": "presence",
                "channel_type": "presence",
                "channel_source_confidence": "tier1_profile_status",
                "speaker_label": "Els",
                "target_label": None,
                "modality": "presence",
                "online": True,
                "raw_status_text": "online",
                "presence_observed_at": "2026-09-23T17:58:00-05:00",
                "presence_source_confidence": "tier1_profile_status",
            }
        ]

        result = materialize_learning_thor_interaction_candidate(
            candidate,
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])

        with self.store.connect() as c:
            event_row = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=? AND evidence_unit_id=?
                """,
                (
                    self.relation["relation_id"],
                    "presence-els-1",
                ),
            ).fetchone()
            action_row = c.execute(
                """
                SELECT metadata_json
                FROM action_observations
                WHERE event_id=?
                """,
                (event_row["event_id"],),
            ).fetchone()

        event = self.store._event(event_row)
        presence = event["coverage"]["telegram_presence"]
        self.assertEqual(
            presence["schema"],
            "MSC-TELEGRAM-PRESENCE-1.0",
        )
        self.assertEqual(presence["state"], "online_now")
        self.assertTrue(presence["presence_context_only"])
        self.assertFalse(presence["proves_specific_message_seen"])
        self.assertFalse(presence["creates_message_seen_at"])
        self.assertFalse(presence["presence_moves_relational_state"])
        self.assertEqual(
            event["coverage"]["telegram_read_receipts"][
                "receipt_count"
            ],
            0,
        )
        self.assertIsNone(
            event["coverage"]["telegram_seen_at"]
        )
        self.assertEqual(
            event["coverage"]["telegram_exposure"]["state"],
            "presence_context_only",
        )
        contextual = event["coverage"][
            "contextual_telemetry_governance"
        ]
        self.assertEqual(
            contextual["schema"],
            "MSC-EVIDENCE-CONTEXTUAL-TELEMETRY-1.0",
        )
        self.assertEqual(contextual["status"], "governed")
        self.assertEqual(contextual["telemetry_kind"], "presence")
        self.assertEqual(
            contextual["lane"],
            "low_weight_contextual",
        )
        self.assertEqual(contextual["weight_class"], "low")
        self.assertIsNone(contextual["numeric_weight"])
        self.assertFalse(contextual["numeric_weight_invented"])
        self.assertFalse(
            contextual["may_independently_establish_behavioral_claim"]
        )
        self.assertFalse(contextual["proves_specific_message_seen"])
        self.assertFalse(contextual["proves_reply"])
        self.assertFalse(contextual["moves_relational_state"])

        action_metadata = json.loads(action_row["metadata_json"])
        self.assertEqual(
            action_metadata["telegram_presence"]["state"],
            "online_now",
        )
        self.assertFalse(
            action_metadata["telegram_presence"][
                "proves_specific_message_seen"
            ]
        )
        action_contextual = action_metadata[
            "contextual_telemetry_governance"
        ]
        self.assertEqual(
            action_contextual["lane"],
            "low_weight_contextual",
        )
        self.assertEqual(
            action_contextual["telemetry_kind"],
            "presence",
        )
        self.assertFalse(
            action_contextual["derived_engines_may_promote_lane"]
        )

    def test_direct_dm_binds_project_counterpart_without_seen_credit(self):
        candidate = self.candidate()
        candidate["payload"]["interaction_candidate"]["observations"] = [
            {
                "observation_key": "direct-dm-message-1",
                "event_time": "2026-09-23T18:10:00-05:00",
                "channel": "direct_dm",
                "channel_type": "direct_dm",
                "channel_source_confidence": "canonical_reference_heading",
                "speaker_label": "Thor",
                "target_label": None,
                "modality": "text",
                "text": "Direct message visible in source",
            }
        ]

        result = materialize_learning_thor_interaction_candidate(
            candidate,
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])

        with self.store.connect() as c:
            event_row = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=? AND evidence_unit_id=?
                """,
                (
                    self.relation["relation_id"],
                    "direct-dm-message-1",
                ),
            ).fetchone()
            action_row = c.execute(
                """
                SELECT metadata_json
                FROM action_observations
                WHERE event_id=?
                """,
                (event_row["event_id"],),
            ).fetchone()

        event = self.store._event(event_row)
        self.assertEqual(event["target_person_id"], "person-ellie")
        exposure = event["coverage"]["telegram_exposure"]
        self.assertEqual(
            exposure["state"],
            "direct_channel_exposure_unresolved",
        )
        self.assertEqual(exposure["recipient_scope"], "single_counterpart")
        self.assertTrue(
            exposure["specific_recipient_channel_established"]
        )
        self.assertEqual(
            exposure["recipient_person_id"],
            "person-ellie",
        )
        self.assertEqual(
            exposure["recipient_binding_basis"],
            "project_scoped_direct_dm_counterpart",
        )
        self.assertEqual(
            exposure["recipient_identity_scope"],
            "project_relation_only",
        )
        self.assertFalse(exposure["global_identity_alias_created"])
        self.assertFalse(
            exposure["target_specific_exposure_established"]
        )
        self.assertFalse(exposure["direct_dm_specificity_proves_seen"])

        action_metadata = json.loads(action_row["metadata_json"])
        self.assertEqual(
            action_metadata["telegram_exposure"]["recipient_person_id"],
            "person-ellie",
        )
        self.assertFalse(
            action_metadata["telegram_exposure"][
                "target_specific_exposure_established"
            ]
        )

    def test_big_group_activity_persists_without_specific_exposure_credit(self):
        candidate = self.candidate()
        candidate["payload"]["interaction_candidate"]["observations"] = [
            {
                "observation_key": "big-group-message-1",
                "event_time": "2026-09-23T18:42:00-05:00",
                "channel": "The Squad",
                "channel_type": "big_group",
                "channel_source_confidence": "canonical_reference_heading",
                "group_activity_observed": True,
                "speaker_label": "Thor",
                "target_label": "Els",
                "modality": "text",
                "text": "Group message visible in source",
            }
        ]

        result = materialize_learning_thor_interaction_candidate(
            candidate,
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])

        with self.store.connect() as c:
            event_row = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=? AND evidence_unit_id=?
                """,
                (
                    self.relation["relation_id"],
                    "big-group-message-1",
                ),
            ).fetchone()
            action_row = c.execute(
                """
                SELECT metadata_json
                FROM action_observations
                WHERE event_id=?
                """,
                (event_row["event_id"],),
            ).fetchone()

        event = self.store._event(event_row)
        exposure = event["coverage"]["telegram_exposure"]
        self.assertEqual(
            exposure["state"],
            "big_group_specific_exposure_unresolved",
        )
        self.assertTrue(exposure["group_activity_observed"])
        self.assertFalse(
            exposure["target_specific_exposure_established"]
        )
        self.assertFalse(
            exposure["big_group_presence_proves_specific_exposure"]
        )
        self.assertFalse(
            exposure["group_activity_proves_specific_exposure"]
        )
        self.assertFalse(exposure["exposure_moves_relational_state"])

        action_metadata = json.loads(action_row["metadata_json"])
        self.assertEqual(
            action_metadata["telegram_exposure"]["state"],
            "big_group_specific_exposure_unresolved",
        )
        self.assertFalse(
            action_metadata["telegram_exposure"][
                "target_specific_exposure_established"
            ]
        )

    def test_telegram_exact_seen_at_persists_separately_from_send_and_reply(self):
        candidate = self.candidate()
        observations = candidate["payload"]["interaction_candidate"][
            "observations"
        ]
        source = observations[0]
        source["channel"] = "direct_dm"
        source["event_time"] = "2026-09-13T10:47:00-05:00"
        source["checkmarks"] = 2
        source["seen_at"] = "2026-09-13T11:35:00-05:00"
        source["seen_by"] = "Els"
        source["seen_timezone"] = "America/Chicago"
        source["raw_seen_label"] = "read at 11:35"
        source["seen_source_confidence"] = (
            "tier1_message_details"
        )
        source["reply_at"] = None

        result = materialize_learning_thor_interaction_candidate(
            candidate,
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])
        with self.store.connect() as c:
            event_row = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=? AND evidence_unit_id=?
                """,
                (
                    self.relation["relation_id"],
                    source["observation_key"],
                ),
            ).fetchone()
            action_row = c.execute(
                """
                SELECT metadata_json
                FROM action_observations
                WHERE event_id=?
                """,
                (event_row["event_id"],),
            ).fetchone()

        event = self.store._event(event_row)
        receipts = event["coverage"]["telegram_read_receipts"]
        self.assertEqual(receipts["receipt_count"], 1)
        self.assertEqual(
            receipts["earliest_seen_at"],
            "2026-09-13T11:35:00-05:00",
        )
        receipt = receipts["receipts"][0]
        self.assertEqual(receipt["seen_by"], "Els")
        self.assertEqual(receipt["seen_precision"], "exact")
        self.assertEqual(
            receipt["source_confidence"],
            "tier1_message_details",
        )
        self.assertEqual(
            receipt["raw_seen_label"],
            "read at 11:35",
        )
        self.assertFalse(receipt["presence_derived"])
        self.assertFalse(receipt["checkmark_derived"])
        self.assertEqual(
            event["event_time"],
            "2026-09-13T10:47:00-05:00",
        )
        self.assertIsNone(
            event["metadata"]["decoder"]["timing"]["reply_at"]
        )
        self.assertEqual(
            event["metadata"]["decoder"]["timing"]["seen_at"],
            "2026-09-13T11:35:00-05:00",
        )
        self.assertFalse(
            receipts["read_receipt_moves_relational_state"]
        )

        action_metadata = json.loads(action_row["metadata_json"])
        self.assertEqual(
            action_metadata["telegram_read_receipts"][
                "earliest_seen_at"
            ],
            "2026-09-13T11:35:00-05:00",
        )

    def test_multiple_adjacent_turns_preserve_unresolved_reply_target(self):
        candidate = self.candidate()
        candidate["payload"]["interaction_candidate"]["observations"] = [
            {
                "observation_key": "thor-1105-a",
                "event_time": "2026-09-12T11:05:00-05:00",
                "channel": "direct_dm",
                "speaker_label": "Thor",
                "target_label": "Els",
                "modality": "text",
                "text": "You're going back home to Latvia today...",
            },
            {
                "observation_key": "thor-1105-b",
                "event_time": "2026-09-12T11:05:20-05:00",
                "channel": "direct_dm",
                "speaker_label": "Thor",
                "target_label": "Els",
                "modality": "text",
                "text": "I'm sure you're excited to get home hehe",
            },
            {
                "observation_key": "els-1119-y",
                "event_time": "2026-09-12T11:19:00-05:00",
                "channel": "direct_dm",
                "speaker_label": "Els",
                "target_label": "Thor",
                "modality": "text",
                "text": "Yea",
                "formal_reply": False,
                "explicit_reply_metadata": False,
            },
        ]
        result = materialize_learning_thor_interaction_candidate(
            candidate,
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])
        with self.store.connect() as c:
            event_row = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=? AND evidence_unit_id=?
                """,
                (
                    self.relation["relation_id"],
                    "els-1119-y",
                ),
            ).fetchone()
            action_row = c.execute(
                """
                SELECT metadata_json
                FROM action_observations
                WHERE event_id=?
                """,
                (event_row["event_id"],),
            ).fetchone()

        event = self.store._event(event_row)
        adjacency = event["coverage"][
            "telegram_ambiguous_adjacency"
        ]
        self.assertTrue(adjacency["ambiguous"])
        self.assertEqual(
            adjacency["adjacent_prior_message_keys"],
            ["thor-1105-a", "thor-1105-b"],
        )
        self.assertIsNone(
            adjacency["selected_target_message_key"]
        )
        self.assertFalse(adjacency["target_message_resolved"])
        self.assertFalse(
            adjacency["response_linkage_established"]
        )
        self.assertFalse(
            adjacency["adjacency_can_establish_reply_target"]
        )
        self.assertFalse(
            event["coverage"]["telegram_reply_target"][
                "established"
            ]
        )

        action_metadata = json.loads(action_row["metadata_json"])
        self.assertEqual(
            action_metadata["telegram_ambiguous_adjacency"][
                "state"
            ],
            "ambiguous_multiple_adjacent_candidates",
        )
        self.assertIsNone(
            action_metadata["telegram_ambiguous_adjacency"][
                "selected_target_message_key"
            ]
        )

    def test_overlapping_screenshots_dedupe_canonical_group_actions(self):
        first = self.candidate()
        first["artifact_id"] = "raw-screenshot-a"
        first["artifact_sha256"] = "d" * 64
        first["payload"]["interaction_candidate"]["source_policy"].update({
            "raw_source": True,
            "raw_asset_anchor": True,
            "derived_runtime_copy": False,
            "runtime_eligible": True,
            "event_origin": "migrated_legacy_source",
            "source_tier": "tier1",
        })
        for index, obs in enumerate(
            first["payload"]["interaction_candidate"]["observations"],
            start=1,
        ):
            obs["source_ref"] = "lt-raw-screenshot-group:shared"
            obs["source_revision_id"] = "e" * 64
            obs["observation_key"] = f"shared-message-{index}"

        second = copy.deepcopy(first)
        second["artifact_id"] = "raw-screenshot-b"
        second["artifact_sha256"] = "f" * 64

        one = materialize_learning_thor_interaction_candidate(
            first,
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        two = materialize_learning_thor_interaction_candidate(
            second,
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertEqual(one["deduplicated_events"], 0)
        self.assertEqual(two["deduplicated_events"], 3)
        self.assertEqual(two["deduplicated_actions"], 3)
        with self.store.connect() as c:
            self.assertEqual(
                c.execute(
                    "SELECT COUNT(*) FROM evidence_events WHERE relation_id=?",
                    (self.relation["relation_id"],),
                ).fetchone()[0],
                3,
            )
            self.assertEqual(
                c.execute(
                    "SELECT COUNT(*) FROM action_observations WHERE relation_id=?",
                    (self.relation["relation_id"],),
                ).fetchone()[0],
                3,
            )

    def test_unbound_source_label_is_not_silently_aliased(self):
        candidate = self.candidate()
        candidate["payload"]["interaction_candidate"]["observations"] = [
            {
                "observation_key": "unknown-speaker",
                "event_time": "2026-09-14T07:04:00-05:00",
                "channel": "The Squad",
                "speaker_label": "UnknownPerson",
                "modality": "text",
            }
        ]
        result = materialize_learning_thor_interaction_candidate(
            candidate,
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "rejected_no_bound_interactions")
        self.assertEqual(
            result["unresolved_source_labels"],
            ["UnknownPerson"],
        )


if __name__ == "__main__":
    unittest.main()
