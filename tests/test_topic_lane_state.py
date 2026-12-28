import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import RelationalCalibrationStore
from services.relational.msc_topic_lane_state import (
    AUTHORITY_LAWS,
    ERROR,
    LANE_STATES,
    SCHEMA,
    TopicLaneStateEngine,
)


class TopicLaneStateEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(Path(self.temp.name) / "relational.sqlite3")
        relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-els",
            label="Learning Thor",
        )
        self.relation_id = relation["relation_id"]
        self.engine = TopicLaneStateEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def packet(
        self,
        suffix,
        *,
        topic_key="family-plans",
        lane_state="OPEN",
        observed_at="2026-09-24T18:00:00Z",
        source_ref=None,
    ):
        return {
            "packet_id": "topic-" + suffix,
            "topic_key": topic_key,
            "lane_state": lane_state,
            "observed_at": observed_at,
            "source_ref": source_ref or "live-wall:" + suffix,
            "source_tier": "tier2",
            "source_identity": "Live Wall 2026-09-24",
        }

    def evaluate(self, history=None, **overrides):
        payload = {
            "relation_id": self.relation_id,
            "horizon_kind": "CURRENT",
            "topic_key": "family-plans",
            "topic_packet_history": history if history is not None else [self.packet("open")],
        }
        payload.update(overrides)
        return self.engine.evaluate(**payload)

    def test_open_lane_projects_latest_explicit_state(self):
        result = self.evaluate([self.packet("open")])
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["current_lane_state"], "OPEN")
        self.assertEqual(result["result_state"], "TOPIC_LANE_OPEN")
        self.assertEqual(result["selected_packet_id"], "topic-open")
        self.assertTrue(result["verification"]["ok"])

    def test_capped_lane_projects_latest_explicit_state(self):
        result = self.evaluate([self.packet("cap", lane_state="CAPPED")])
        self.assertEqual(result["current_lane_state"], "CAPPED")
        self.assertEqual(result["result_state"], "TOPIC_LANE_CAPPED")

    def test_downshifted_lane_projects_latest_explicit_state(self):
        result = self.evaluate([self.packet("down", lane_state="DOWNSHIFTED")])
        self.assertEqual(result["current_lane_state"], "DOWNSHIFTED")
        self.assertEqual(result["result_state"], "TOPIC_LANE_DOWNSHIFTED")

    def test_latest_observation_wins_within_same_topic(self):
        result = self.evaluate(
            [
                self.packet("open-early", lane_state="OPEN", observed_at="2026-09-24T10:00:00Z"),
                self.packet("cap-mid", lane_state="CAPPED", observed_at="2026-09-24T12:00:00Z"),
                self.packet("down-late", lane_state="DOWNSHIFTED", observed_at="2026-09-24T14:00:00Z"),
            ]
        )
        self.assertEqual(result["current_lane_state"], "DOWNSHIFTED")
        self.assertEqual(result["selected_packet_id"], "topic-down-late")
        self.assertEqual(result["packet_count"], 3)

    def test_empty_history_is_unknown_not_negative(self):
        result = self.evaluate([])
        self.assertEqual(result["result_state"], "UNKNOWN_NO_TOPIC_LANE_HISTORY")
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(result["current_lane_state"])
        self.assertIsNone(result["selected_packet_id"])
        self.assertFalse(
            result["metadata"]["missing_topic_history_is_negative_relationship_evidence"]
        )

    def test_lane_state_aliases_normalize_and_preserve_source_native(self):
        result = self.evaluate(
            [
                self.packet("opened", lane_state="OPENED"),
                self.packet("cap", lane_state="CAP", observed_at="2026-09-24T19:00:00Z"),
                self.packet("downshift", lane_state="DOWNSHIFT", observed_at="2026-09-24T20:00:00Z"),
            ]
        )
        self.assertEqual(result["current_lane_state"], "DOWNSHIFTED")
        by_id = {p["packet_id"]: p for p in result["source_manifest"]}
        self.assertEqual(by_id["topic-opened"]["lane_state_source_native"], "OPENED")
        self.assertEqual(by_id["topic-cap"]["lane_state_source_native"], "CAP")
        self.assertEqual(by_id["topic-downshift"]["lane_state_source_native"], "DOWNSHIFT")

    def test_invalid_lane_state_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "OPEN, CAPPED, or DOWNSHIFTED"):
            self.evaluate([self.packet("bad", lane_state="ESCALATED")])

    def test_missing_packet_provenance_is_rejected(self):
        packet = self.packet("missing")
        packet["source_ref"] = ""
        with self.assertRaisesRegex(ValueError, "every packet requires"):
            self.evaluate([packet])

    def test_invalid_observed_at_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "ISO-8601"):
            self.evaluate([self.packet("bad-time", observed_at="not-a-time")])

    def test_cross_topic_packet_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "must match topic_key"):
            self.evaluate([self.packet("other", topic_key="another-topic")])

    def test_duplicate_packet_ids_are_rejected(self):
        first = self.packet("dup", lane_state="OPEN")
        second = self.packet("dup", lane_state="CAPPED", observed_at="2026-09-24T19:00:00Z")
        with self.assertRaisesRegex(ValueError, "packet_id values must be unique"):
            self.evaluate([first, second])

    def test_equivalent_request_deduplicates_after_verification(self):
        history = [self.packet("dedupe")]
        first = self.evaluate(history)
        second = self.evaluate(history)
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_source_creates_new_receipt(self):
        first = self.evaluate([self.packet("source")])
        second = self.evaluate(
            [self.packet("source", source_ref="live-wall:source:corrected")]
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(self.engine.verify_evaluation(first["evaluation_id"])["ok"])
        self.assertTrue(self.engine.verify_evaluation(second["evaluation_id"])["ok"])

    def test_later_history_creates_new_receipt_and_preserves_prior(self):
        first_packet = self.packet("history-a", lane_state="OPEN")
        first = self.evaluate([first_packet])
        second_packet = self.packet(
            "history-b",
            lane_state="CAPPED",
            observed_at="2026-09-24T20:00:00Z",
        )
        second = self.evaluate([first_packet, second_packet])
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["current_lane_state"], "OPEN")
        self.assertEqual(second["current_lane_state"], "CAPPED")
        self.assertTrue(self.engine.verify_evaluation(first["evaluation_id"])["ok"])

    def test_current_and_historical_horizons_are_separate(self):
        history = [self.packet("horizon")]
        current = self.evaluate(history, horizon_kind="CURRENT")
        historical = self.evaluate(history, horizon_kind="HISTORICAL")
        self.assertNotEqual(current["evaluation_id"], historical["evaluation_id"])
        self.assertFalse(
            historical["metadata"]["historical_state_can_self_promote_current"]
        )

    def test_tamper_detection_blocks_deduplicated_readback(self):
        history = [self.packet("tamper")]
        first = self.evaluate(history)
        with self.store.connect() as con:
            con.execute(
                "UPDATE topic_lane_state_evaluations SET current_lane_state='CAPPED' WHERE evaluation_id=?",
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("current_lane_state_mismatch", verification["errors"])
        self.assertIn("source_manifest_sha256_mismatch", verification["errors"])
        with self.assertRaisesRegex(RuntimeError, "readback verification failed"):
            self.evaluate(history)

    def test_evaluation_does_not_mutate_relational_state(self):
        before = self.store.state(self.relation_id)
        self.evaluate([self.packet("mutation")])
        after = self.store.state(self.relation_id)
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])

    def test_local_lane_states_do_not_imply_global_wall_movement(self):
        metadata = self.evaluate()["metadata"]
        self.assertTrue(metadata["lane_can_open_without_global_wall_movement"])
        self.assertTrue(metadata["lane_can_cap_without_global_wall_movement"])
        self.assertTrue(metadata["lane_can_downshift_without_global_wall_movement"])
        self.assertFalse(metadata["lane_state_implies_global_escalation"])
        self.assertFalse(metadata["evaluation_mutates_global_wall"])
        self.assertEqual(metadata["authority_laws"], AUTHORITY_LAWS)

    def test_numeric_selection_enactment_consent_firewalls_are_explicit(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["lane_state_is_numeric_wall_delta"])
        self.assertFalse(metadata["lane_state_is_behavioral_selection"])
        self.assertFalse(metadata["lane_state_is_formal_selection"])
        self.assertFalse(metadata["lane_state_is_enactment"])
        self.assertFalse(metadata["lane_state_is_consent"])
        self.assertFalse(metadata["evaluation_mutates_r_wall"])
        self.assertFalse(metadata["evaluation_mutates_s_wall"])
        self.assertFalse(metadata["evaluation_mutates_formal_selection"])
        self.assertFalse(metadata["evaluation_mutates_enactment"])
        self.assertFalse(metadata["evaluation_mutates_gate_state"])
        self.assertFalse(metadata["evaluation_mutates_consent"])
        self.assertFalse(metadata["evaluation_mutates_calibration"])

    def test_no_invented_recurrence_threshold(self):
        metadata = self.evaluate([self.packet("single")])["metadata"]
        self.assertTrue(metadata["packet_volume_does_not_create_recurrence_threshold"])
        self.assertIn("OPEN", LANE_STATES)

    def test_branch_steer_and_targeted_return_scopes_remain_separate(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["cap_144_branch_steer_downshift_implemented_here"])
        self.assertFalse(metadata["cap_145_targeted_return_credit_implemented_here"])

    def test_list_filters_and_required_identity_validation(self):
        family = self.evaluate([self.packet("family")])
        health = self.engine.evaluate(
            relation_id=self.relation_id,
            horizon_kind="HISTORICAL",
            topic_key="health",
            topic_packet_history=[
                self.packet("health", topic_key="health", lane_state="CAPPED")
            ],
        )
        current_family = self.engine.list_evaluations(
            self.relation_id,
            horizon_kind="CURRENT",
            topic_key="family-plans",
        )
        historical_health = self.engine.list_evaluations(
            self.relation_id,
            horizon_kind="HISTORICAL",
            topic_key="health",
        )
        self.assertEqual([r["evaluation_id"] for r in current_family], [family["evaluation_id"]])
        self.assertEqual([r["evaluation_id"] for r in historical_health], [health["evaluation_id"]])
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                horizon_kind="CURRENT",
                topic_key="family-plans",
                topic_packet_history=[],
            )
        with self.assertRaisesRegex(ValueError, "CURRENT or HISTORICAL"):
            self.evaluate(horizon_kind="FUTURE")


if __name__ == "__main__":
    unittest.main()
