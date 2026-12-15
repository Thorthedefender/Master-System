import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_settlement_density import (
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
    SettlementDensityEngine,
)


class SettlementDensityEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        self.relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-els",
            label="Learning Thor",
        )
        self.relation_id = self.relation["relation_id"]
        self.engine = SettlementDensityEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def episode(
        episode_id,
        day,
        *,
        direction="Aff:positive-settlement",
        density=None,
        independence_key=None,
        observed_at=None,
        source_ref=None,
        source_tier="tier1",
        metadata=None,
    ):
        item = {
            "episode_id": episode_id,
            "independence_key": independence_key or episode_id,
            "episode_day": day,
            "observed_at": observed_at or (day + "T12:00:00-05:00"),
            "direction_key": direction,
            "source_ref": source_ref or ("fixture:" + episode_id),
            "source_tier": source_tier,
            "metadata": metadata or {},
        }
        if density is not None:
            item["settlement_density"] = density
        return item

    def evaluate(
        self,
        episodes,
        *,
        subject="Aff",
        direction="Aff:positive-settlement",
    ):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            subject_key=subject,
            target_direction_key=direction,
            independent_episodes=episodes,
        )

    def test_explicit_density_over_independent_episodes_resolves(self):
        episodes = [
            self.episode(
                "ep-1",
                "2026-09-17",
                density="HIGH / INCREASED",
            )
        ]
        before = self.store.state(self.relation_id)
        result = self.evaluate(episodes)
        after = self.store.state(self.relation_id)

        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["settlement_density"], "HIGH / INCREASED")
        self.assertEqual(result["result_state"], "SETTLEMENT_DENSITY_RESOLVED")
        self.assertEqual(result["status"], "STATE_RESOLVED")
        self.assertEqual(result["target_episode_count"], 1)
        self.assertFalse(result["cross_day_recurrence"])
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertTrue(result["verification"]["ok"])

    def test_cross_day_same_direction_recurrence_is_explicit(self):
        episodes = [
            self.episode(
                "sept17",
                "2026-09-17",
                density="HIGH / INCREASED",
            ),
            self.episode(
                "sept18",
                "2026-09-18",
                density="+small-to-moderate cumulative D+1 increment",
                metadata={"ordinary_contact_resumed": True, "floor_delta": 0},
            ),
        ]
        result = self.evaluate(episodes)

        self.assertEqual(result["target_episode_count"], 2)
        self.assertEqual(result["target_unique_day_count"], 2)
        self.assertTrue(result["cross_day_recurrence"])
        self.assertEqual(
            result["settlement_density"],
            "+small-to-moderate cumulative D+1 increment",
        )
        projection = result["source_manifest"]["projection"]
        self.assertFalse(projection["floor_level_movement_applied"])
        self.assertFalse(projection["floor_confidence_movement_applied"])
        self.assertTrue(
            projection["same_day_volume_is_not_cross_day_recurrence"]
        )

    def test_same_day_multiple_independent_episodes_do_not_fake_cross_day(self):
        episodes = [
            self.episode(
                "same-day-a",
                "2026-09-17",
                density="INCREASED",
                observed_at="2026-09-17T10:00:00-05:00",
            ),
            self.episode(
                "same-day-b",
                "2026-09-17",
                density="HIGH / INCREASED",
                observed_at="2026-09-17T16:18:00-05:00",
            ),
        ]
        result = self.evaluate(episodes)

        self.assertEqual(result["target_episode_count"], 2)
        self.assertEqual(result["target_unique_day_count"], 1)
        self.assertFalse(result["cross_day_recurrence"])

    def test_episode_count_does_not_infer_missing_density(self):
        episodes = [
            self.episode("day1", "2026-09-17"),
            self.episode("day2", "2026-09-18"),
            self.episode("day3", "2026-09-19"),
        ]
        result = self.evaluate(episodes)

        self.assertTrue(result["cross_day_recurrence"])
        self.assertIsNone(result["settlement_density"])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_SETTLEMENT_DENSITY",
        )
        self.assertFalse(
            result["source_manifest"]["projection"][
                "episode_count_to_density_formula_applied"
            ]
        )
        self.assertFalse(
            result["source_manifest"]["projection"][
                "cross_day_count_to_density_formula_applied"
            ]
        )

    def test_no_target_direction_episodes_is_unknown(self):
        episodes = [
            self.episode(
                "other",
                "2026-09-17",
                direction="Aff:opposing-direction",
                density="HIGH",
            )
        ]
        result = self.evaluate(episodes)
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_TARGET_DIRECTION_EPISODES",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(result["settlement_density"])

    def test_empty_episode_set_is_unknown(self):
        result = self.evaluate([])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_TARGET_DIRECTION_EPISODES",
        )
        self.assertFalse(result["cross_day_recurrence"])
        self.assertEqual(result["target_episode_count"], 0)

    def test_direction_conflict_is_preserved_not_collapsed(self):
        episodes = [
            self.episode(
                "support",
                "2026-09-17",
                density="INCREASED",
            ),
            self.episode(
                "counter",
                "2026-09-18",
                direction="Aff:opposing-direction",
                density="DECREASED",
            ),
        ]
        result = self.evaluate(episodes)

        self.assertTrue(result["direction_conflict_present"])
        projection = result["source_manifest"]["projection"]
        self.assertEqual(
            projection["direction_counts"],
            {
                "Aff:opposing-direction": 1,
                "Aff:positive-settlement": 1,
            },
        )
        self.assertFalse(projection["direction_conflict_collapsed"])
        self.assertEqual(result["settlement_density"], "INCREASED")

    def test_exact_duplicate_episode_id_deduplicates(self):
        episode = self.episode(
            "dup",
            "2026-09-17",
            density="HIGH",
        )
        result = self.evaluate([episode, dict(episode)])
        self.assertEqual(result["target_episode_count"], 1)
        self.assertEqual(len(result["independent_episodes"]), 1)

    def test_conflicting_duplicate_episode_id_rejects(self):
        first = self.episode(
            "dup-conflict",
            "2026-09-17",
            density="HIGH",
        )
        second = dict(first)
        second["settlement_density"] = "LOW"
        with self.assertRaisesRegex(ValueError, "conflicting duplicate episode_id"):
            self.evaluate([first, second])

    def test_same_independence_key_cannot_stack_multiple_episode_ids(self):
        episodes = [
            self.episode(
                "view-a",
                "2026-09-17",
                independence_key="real-world-episode-1",
                density="INCREASED",
            ),
            self.episode(
                "view-b",
                "2026-09-17",
                independence_key="real-world-episode-1",
                density="INCREASED",
            ),
        ]
        with self.assertRaisesRegex(ValueError, "independence_key cannot be stacked"):
            self.evaluate(episodes)

    def test_invalid_episode_day_rejects(self):
        bad = self.episode(
            "bad-day",
            "09/17/2026",
            density="INCREASED",
        )
        with self.assertRaisesRegex(ValueError, "YYYY-MM-DD"):
            self.evaluate([bad])

    def test_latest_explicit_density_in_target_direction_is_projected(self):
        episodes = [
            self.episode(
                "early",
                "2026-09-17",
                density="INCREASED",
            ),
            self.episode(
                "mid-no-density",
                "2026-09-18",
            ),
            self.episode(
                "late",
                "2026-09-19",
                density="HIGH",
            ),
        ]
        result = self.evaluate(episodes)
        self.assertEqual(result["settlement_density"], "HIGH")
        self.assertEqual(result["density_source_episode_id"], "late")

    def test_reordered_request_deduplicates_deterministically(self):
        first = self.episode(
            "a",
            "2026-09-17",
            density="INCREASED",
        )
        second = self.episode(
            "b",
            "2026-09-18",
            density="HIGH",
        )
        one = self.evaluate([second, first])
        two = self.evaluate([first, second])

        self.assertFalse(one["deduplicated"])
        self.assertTrue(two["deduplicated"])
        self.assertEqual(one["evaluation_id"], two["evaluation_id"])
        self.assertEqual(
            [x["episode_id"] for x in one["independent_episodes"]],
            ["a", "b"],
        )

    def test_structured_density_state_is_preserved_exactly(self):
        density = {
            "level": "HIGH",
            "change": "INCREASED",
            "floor_delta": 0,
            "pending": "cross-day replication",
        }
        result = self.evaluate(
            [
                self.episode(
                    "structured",
                    "2026-09-17",
                    density=density,
                )
            ]
        )
        self.assertEqual(result["settlement_density"], density)
        self.assertFalse(
            result["metadata"]["episode_count_to_density_formula_invented_here"]
        )

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        episodes = [
            self.episode(
                "tamper",
                "2026-09-17",
                density="HIGH",
            )
        ]
        kwargs = {
            "relation_id": self.relation_id,
            "subject_key": "Aff",
            "target_direction_key": "Aff:positive-settlement",
            "independent_episodes": episodes,
        }
        first = self.engine.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE settlement_density_evaluations
                SET settlement_density_json='"LOW"'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("settlement_density_mismatch", verification["errors"])
        with self.assertRaisesRegex(RuntimeError, "readback verification failed"):
            self.engine.evaluate(**kwargs)

    def test_later_cross_day_assessment_creates_new_receipt_preserving_prior(self):
        first_episode = self.episode(
            "first",
            "2026-09-17",
            density="INCREASED",
        )
        first = self.evaluate([first_episode])
        second_episode = self.episode(
            "second",
            "2026-09-18",
            density="HIGH / INCREASED",
        )
        second = self.evaluate([first_episode, second_episode])

        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["settlement_density"], "INCREASED")
        self.assertEqual(second["settlement_density"], "HIGH / INCREASED")
        self.assertFalse(first["cross_day_recurrence"])
        self.assertTrue(second["cross_day_recurrence"])
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.engine.verify_evaluation(second["evaluation_id"])["ok"]
        )

    def test_authority_and_native_error_identity_are_stable(self):
        self.assertEqual(PRIMARY_AUTHORITY_LAW, "AUTH-023")
        self.assertIn("AUTH-002", AUTHORITY_LAWS)
        self.assertIn("AUTH-028", AUTHORITY_LAWS)
        result = self.evaluate(
            [
                self.episode(
                    "authority",
                    "2026-09-17",
                    density="HIGH / INCREASED",
                )
            ]
        )
        self.assertFalse(
            result["metadata"]["single_episode_automatically_moves_floor"]
        )
        self.assertFalse(
            result["metadata"]["evaluation_mutates_floor_confidence"]
        )
        self.assertFalse(
            result["metadata"]["evaluation_mutates_formal_selection"]
        )
        self.assertFalse(
            result["metadata"]["evaluation_mutates_consent"]
        )
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                subject_key="",
                target_direction_key="",
                independent_episodes=[],
            )


if __name__ == "__main__":
    unittest.main()
