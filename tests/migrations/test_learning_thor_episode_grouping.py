import json
import tempfile
import unittest
from pathlib import Path

from services.ingest.msc_source_tier import assign_source_tier
from services.migrations.msc_learning_thor_interaction import (
    CANDIDATE_SCHEMA,
    REPLAY_SCHEMA,
    interaction_candidate_from_raw_screenshot,
    materialize_learning_thor_interaction_candidate,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class _MigrationBindingStub:
    def __init__(self, binding):
        self.binding = dict(binding)

    def learning_thor_project_binding_for_job(self, job_id):
        assert job_id == "job-episode-fixture"
        return dict(self.binding)


class LearningThorEpisodeGroupingTests(unittest.TestCase):
    def _package(self, *, group_id="burst-one", count=10):
        messages = []
        for index in range(1, count + 1):
            speaker = "Thor" if index % 2 else "Els"
            target = "Els" if speaker == "Thor" else "Thor"
            messages.append(
                {
                    "message_key": f"{group_id}-message-{index}",
                    "message_index": index,
                    "event_time": f"2026-09-28T20:{index:02d}:00",
                    "source_time_precision": "minute_local",
                    "source_timezone": "America/Chicago",
                    "speaker_label": speaker,
                    "target_label": target,
                    "reply_descriptor": f"formal reply to {target}",
                    "formal_reply": True,
                    "modality": "text",
                    "text": f"message {index}",
                }
            )
        section = {
            "schema": "MSC-LT-CANONICAL-SCREENSHOT-DECODE-1.0",
            "group_id": group_id,
            "reference_path": "Timeline/2026-09-28.md",
            "reference_artifact_class": "CURRENT_TIMELINE",
            "heading": "20:01–20:10 Direct DM",
            "event_date": "2026-09-28",
            "channel": "direct_dm",
            "source_timezone": "America/Chicago",
            "linked_screenshot_names": ["10001.jpg"],
            "messages": messages,
            "content_origin": "package_canonical_reference_text",
            "ocr_performed": False,
            "image_semantics_inferred": False,
            "section_sha256": "b" * 64,
        }
        return {
            "artifact_class": "RAW_SCREENSHOT",
            "raw_source": True,
            "source_tier": "TIER1_RAW_SCREENSHOT",
            "source_tier_assignment": assign_source_tier(
                declared_source_tier="RAW_SOURCE",
                artifact_class="RAW_SCREENSHOT",
                raw_source=True,
                trusted_manifest=True,
            ),
            "evidence_credit": "eligible_once",
            "canonical_interaction_decode_available": True,
            "canonical_interaction_decode": [section],
        }

    def test_ten_turn_burst_is_one_longitudinal_anchor(self):
        interaction = interaction_candidate_from_raw_screenshot(
            self._package()
        )
        self.assertIsNotNone(interaction)
        self.assertEqual(interaction["schema"], CANDIDATE_SCHEMA)
        self.assertEqual(interaction["observation_count"], 10)
        self.assertEqual(interaction["episode_count"], 1)
        self.assertEqual(interaction["longitudinal_anchor_count"], 1)

        episodes = interaction["episodes"]
        self.assertEqual(len(episodes), 1)
        episode = episodes[0]
        self.assertEqual(episode["member_count"], 10)
        self.assertEqual(episode["longitudinal_anchor_credit"], 1.0)
        self.assertEqual(
            episode["turn_incremental_longitudinal_credit"],
            0.0,
        )
        self.assertTrue(
            episode["cross_day_replication_required_for_new_anchor"]
        )

        observations = interaction["observations"]
        self.assertEqual(
            {item["episode_id"] for item in observations},
            {episode["episode_id"]},
        )
        self.assertEqual(
            {item["longitudinal_anchor_id"] for item in observations},
            {episode["longitudinal_anchor_id"]},
        )
        self.assertEqual(
            [item["episode_member_index"] for item in observations],
            list(range(1, 11)),
        )
        self.assertEqual(
            {item["episode_member_count"] for item in observations},
            {10},
        )
        self.assertEqual(
            {item["turn_incremental_longitudinal_credit"] for item in observations},
            {0.0},
        )

        with tempfile.TemporaryDirectory(prefix="msc-episode-grouping-") as td:
            store = RelationalCalibrationStore(
                Path(td) / "relational.sqlite3"
            )
            relation = store.create_relation(
                person_a_id="person-thor",
                person_b_id="person-els",
                label="Learning Thor fixture",
            )
            migration = _MigrationBindingStub(
                {
                    "relation_id": relation["relation_id"],
                    "actor_person_id": "person-thor",
                    "counterpart_person_id": "person-els",
                    "source_label_bindings": {
                        "Thor": "person-thor",
                        "Els": "person-els",
                    },
                }
            )
            candidate = {
                "status": "approved",
                "job_id": "job-episode-fixture",
                "artifact_id": "artifact-episode-fixture",
                "artifact_sha256": "a" * 64,
                "relative_path": "Source Screenshots/10001.jpg",
                "updated_at": "2026-09-28T21:00:00-05:00",
                "payload": {
                    "schema": REPLAY_SCHEMA,
                    "interaction_candidate": interaction,
                },
            }

            result = materialize_learning_thor_interaction_candidate(
                candidate,
                migration_store=migration,
                relational_store=store,
                actor="test",
            )
            self.assertTrue(result["materialized"])
            self.assertEqual(result["event_count"], 10)
            self.assertEqual(result["action_observation_count"], 10)
            self.assertEqual(result["episode_count"], 1)
            self.assertEqual(result["longitudinal_anchor_count"], 1)
            self.assertEqual(
                result["turn_incremental_longitudinal_credit"],
                0.0,
            )

            persisted = store.list_evidence_episodes(
                relation["relation_id"]
            )
            self.assertEqual(len(persisted), 1)
            self.assertEqual(persisted[0]["member_count"], 10)
            self.assertEqual(
                persisted[0]["longitudinal_anchor_credit"],
                1.0,
            )
            self.assertEqual(
                persisted[0]["grouping_basis"],
                "canonical_decode_group",
            )

            with store.connect() as c:
                rows = c.execute(
                    """
                    SELECT episode_id,coverage_json,source_cursor_json
                    FROM evidence_events
                    WHERE relation_id=?
                    ORDER BY event_time,ingest_sequence
                    """,
                    (relation["relation_id"],),
                ).fetchall()
            self.assertEqual(len(rows), 10)
            self.assertEqual(
                {row["episode_id"] for row in rows},
                {persisted[0]["episode_id"]},
            )
            coverage = [
                json.loads(row["coverage_json"])
                for row in rows
            ]
            self.assertEqual(
                {
                    item["longitudinal_anchor_id"]
                    for item in coverage
                },
                {persisted[0]["longitudinal_anchor_id"]},
            )
            self.assertEqual(
                {
                    item["turn_incremental_longitudinal_credit"]
                    for item in coverage
                },
                {0.0},
            )
            self.assertEqual(
                {
                    item["longitudinal_replication_unit"]
                    for item in coverage
                },
                {"episode"},
            )

            # Replaying the same approved candidate keeps one durable episode
            # anchor and deduplicates the underlying event/action identities.
            replay = materialize_learning_thor_interaction_candidate(
                candidate,
                migration_store=migration,
                relational_store=store,
                actor="test",
            )
            self.assertEqual(replay["episode_count"], 1)
            self.assertEqual(replay["longitudinal_anchor_count"], 1)
            self.assertEqual(replay["deduplicated_events"], 10)
            self.assertEqual(replay["deduplicated_actions"], 10)
            self.assertEqual(
                len(
                    store.list_evidence_episodes(
                        relation["relation_id"]
                    )
                ),
                1,
            )

    def test_distinct_canonical_groups_remain_distinct_episodes(self):
        package = self._package(group_id="burst-one", count=5)
        package["canonical_interaction_decode"].append(
            self._package(
                group_id="burst-two",
                count=5,
            )["canonical_interaction_decode"][0]
        )
        interaction = interaction_candidate_from_raw_screenshot(package)
        self.assertIsNotNone(interaction)
        self.assertEqual(interaction["observation_count"], 10)
        self.assertEqual(interaction["episode_count"], 2)
        self.assertEqual(interaction["longitudinal_anchor_count"], 2)
        self.assertEqual(
            len({
                item["episode_id"]
                for item in interaction["observations"]
            }),
            2,
        )
        self.assertEqual(
            len({
                item["longitudinal_anchor_id"]
                for item in interaction["observations"]
            }),
            2,
        )


if __name__ == "__main__":
    unittest.main()
