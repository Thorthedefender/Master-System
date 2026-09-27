import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import RelationalCalibrationStore
from services.relational.msc_relational_historian import RelationalHistorian


class RelationalHistorianTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(Path(self.temp.name) / "rel.sqlite3")
        relation = self.store.create_relation(
            person_a_id="person-a",
            person_b_id="person-b",
        )
        self.relation_id = relation["relation_id"]
        self.historian = RelationalHistorian(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def add_event(self, suffix, episode, channel="telegram", domain=None):
        event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref=f"artifact-{episode}",
            source_revision_id="v1",
            evidence_unit_id=f"unit-{suffix}",
            episode_id=episode,
            source_tier="tier1",
            modality="message",
            channel=channel,
            event_time=f"2026-09-15T12:{int(suffix):02d}:00-05:00",
            available_to_engine_at=f"2026-09-15T12:{int(suffix):02d}:00-05:00",
            summary=f"event {suffix}",
            coverage={"message_visible": True, "timing_exact": True},
        )
        if domain:
            self.store.record_action_observation(
                relation_id=self.relation_id,
                event_id=event["event_id"],
                domain=domain,
                observed_or_received="observed",
                confidence=0.9,
            )
        return event

    def test_multiple_turns_in_one_episode_do_not_become_independent_anchors(self):
        self.add_event("01", "burst-1", domain="affection")
        self.add_event("02", "burst-1", domain="affection")
        self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="burst-1",
            context_regime="normal",
            domains=["affection"],
            control_role="case",
            independence_key="burst-1",
        )
        result = self.historian.query_patterns(
            self.relation_id,
            context_regime="normal",
            domain="affection",
        )
        self.assertEqual(result["summary"]["episode_count"], 1)
        self.assertEqual(result["summary"]["independent_anchor_count"], 1)
        self.assertEqual(result["episodes"][0]["event_count"], 2)
        self.assertTrue(
            result["independence"]["multiple_turns_in_burst_are_not_longitudinal_anchors"]
        )

    def test_shared_independence_key_caps_correlated_episodes(self):
        self.add_event("01", "episode-a")
        self.add_event("02", "episode-b")
        for episode in ("episode-a", "episode-b"):
            self.historian.annotate_episode(
                relation_id=self.relation_id,
                episode_id=episode,
                context_regime="travel",
                control_role="case",
                independence_key="same-source-burst",
            )
        result = self.historian.query_patterns(self.relation_id)
        self.assertEqual(result["summary"]["episode_count"], 2)
        self.assertEqual(result["summary"]["independent_anchor_count"], 1)
        self.assertEqual(
            result["independence"]["groups"]["same-source-burst"],
            ["episode-a", "episode-b"],
        )

    def test_controls_contradictions_and_sampling_bias_are_explicit(self):
        roles = [
            ("case-1", "case", "telegram"),
            ("control-1", "negative_control", "telegram"),
            ("contradiction-1", "contradictory", "telegram"),
            ("neutral-1", "neutral_control", "sms"),
        ]
        for index, (episode, role, channel) in enumerate(roles, start=1):
            self.add_event(f"0{index}", episode, channel=channel)
            self.historian.annotate_episode(
                relation_id=self.relation_id,
                episode_id=episode,
                context_regime="normal",
                control_role=role,
            )
        result = self.historian.query_patterns(self.relation_id)
        self.assertEqual(result["summary"]["negative_or_neutral_control_count"], 2)
        self.assertEqual(result["summary"]["contradictory_example_count"], 1)
        self.assertFalse(result["sampling_bias"]["channel_concentration_warning"])
        self.assertTrue(result["sampling_bias"]["absence_is_not_inactivity"])

    def test_annotation_is_versioned_not_overwritten(self):
        self.add_event("01", "episode-a")
        first = self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="episode-a",
            context_regime="unknown",
            control_role="unknown",
        )
        second = self.historian.annotate_episode(
            relation_id=self.relation_id,
            episode_id="episode-a",
            context_regime="normal",
            control_role="case",
            note="owner corrected classification",
        )
        self.assertEqual(first["version"], 1)
        self.assertEqual(second["version"], 2)
        with self.store.connect() as con:
            rows = con.execute(
                """
                SELECT version,active FROM relational_episode_annotations
                WHERE relation_id=? AND episode_id=?
                ORDER BY version
                """,
                (self.relation_id, "episode-a"),
            ).fetchall()
        self.assertEqual([(row["version"], row["active"]) for row in rows], [(1, 0), (2, 1)])

    def test_historian_is_not_hidden_state_or_evidence_authority(self):
        self.add_event("01", "episode-a")
        result = self.historian.query_patterns(self.relation_id)
        self.assertFalse(result["authority"]["creates_evidence"])
        self.assertFalse(result["authority"]["hidden_state_oracle"])
        self.assertFalse(result["authority"]["same_event_post_state_allowed"])
        self.assertFalse(result["authority"]["historical_prior_is_current_fact"])


if __name__ == "__main__":
    unittest.main()
