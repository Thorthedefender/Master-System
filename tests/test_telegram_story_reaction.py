import unittest

from services.ingest.msc_source_tier import (
    STORY_REACTION_ERROR, story_reaction_provenance, require_offline_story_telemetry,
)
from services.relational.msc_telegram_story_reaction import decode_story_reaction_telemetry
from services.relational.msc_interaction_decoder import decode_packet, decode_interaction_observation


class TelegramStoryReactionTests(unittest.TestCase):
    def sample(self, **changes):
        data = {"ui_signal": "own_story_reaction_panel", "story_ref": "fixture-story",
                "owner_account_ref": "fixture-owner", "observer_account_ref": "fixture-owner",
                "source_ref": "fixture-capture", "era": "historical",
                "posted_at": "2026-09-12T10:00:00-05:00",
                "observed_at": "2026-09-12T12:00:00-05:00"}
        data.update(changes)
        return data

    def row(self, **changes):
        data = {"reaction_ref": "fixture-row", "reactor_ref": "fixture-account",
                "reaction_label": "heart", "reacted_at": "2026-09-12T11:00:00-05:00"}
        data.update(changes)
        return data

    def test_explicit_record_preserves_source_without_view_claim(self):
        result = decode_story_reaction_telemetry(self.sample(total_reaction_count=3,
            reaction_records=[self.row()]))
        self.assertEqual(result["state"], "SOURCE_REACTION_TELEMETRY")
        self.assertEqual(result["total_reaction_count"], 3)
        self.assertEqual(result["reaction_records"][0]["reaction_label"], "heart")
        self.assertIsNone(result["story_viewed"])
        self.assertIsNone(result["reaction_list_complete"])

    def test_count_only_and_empty_not_individual_absence(self):
        for count in (None, 0, 5):
            result = decode_story_reaction_telemetry(self.sample(total_reaction_count=count))
            self.assertEqual(result["total_reaction_count"], count)
            self.assertIsNone(result["reaction_records"])
            self.assertFalse(result["non_reaction_established"])
        result = decode_story_reaction_telemetry(self.sample(reaction_records=[]))
        self.assertEqual(result["reaction_records"], [])
        self.assertIsNone(result["reaction_list_complete"])

    def test_unknown_actor_and_time_preserved(self):
        result = decode_story_reaction_telemetry(self.sample(
            reaction_records=[self.row(reactor_ref=None, reacted_at=None)]))
        self.assertIsNone(result["reaction_records"][0]["reactor_ref"])
        self.assertIsNone(result["reaction_records"][0]["reacted_at"])

    def test_missing_binding_suppresses_records(self):
        for key in ("source_ref", "owner_account_ref", "observer_account_ref", "story_ref"):
            with self.subTest(key=key):
                result = decode_story_reaction_telemetry(self.sample(**{key: None},
                    total_reaction_count=1, reaction_records=[self.row()]))
                self.assertEqual(result["state"], "UNBOUND_REACTION_SIGNAL")
                self.assertIsNone(result["reaction_records"])
                self.assertIsNone(result["total_reaction_count"])

    def test_panel_owner_and_source_signal_required(self):
        for changes in ({"observer_account_ref": "other"}, {"ui_signal": "own_story_viewer_panel"},
                        {"ui_signal": None, "total_reaction_count": 1}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                decode_story_reaction_telemetry(self.sample(**changes))

    def test_invalid_fields_counts_and_chronology_rejected(self):
        for changes in ({"total_reaction_count": True}, {"total_reaction_count": -1},
                {"total_reaction_count": 0, "reaction_records": [self.row()]},
                {"reaction_records": [self.row(), self.row()]},
                {"reaction_records": [self.row(reaction_label=None)]},
                {"reaction_records": [self.row(reacted_at="2026-09-12T09:00:00-05:00")]},
                {"reaction_records": [self.row(reacted_at="2026-09-12T13:00:00-05:00")]},
                {"reaction_records": [self.row(reacted_at="2026-09-12T11:00:00")]},
                {"reaction_records": [self.row(viewed_at="2026-09-12T11:00:00-05:00")]},
                {"viewer_records": []}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                decode_story_reaction_telemetry(self.sample(**changes))

    def test_no_state_or_authority_promotion(self):
        for era in ("historical", "current", "unknown"):
            result = decode_story_reaction_telemetry(self.sample(era=era))
            for key in ("source_tier_promoted", "live_runtime_eligible",
                        "moves_relational_state", "moves_wall_state", "moves_gate_state",
                        "moves_calibration_state", "creates_authenticated_reaction_receipt",
                        "creates_authenticated_view_receipt", "intent_inferred", "consent_inferred",
                        "relational_meaning_inferred"):
                self.assertFalse(result[key])
            self.assertTrue(result["engagement_context_required"])

    def test_exact_provenance_and_generic_decoder_guard(self):
        self.assertTrue(story_reaction_provenance("telegram_story_reaction"))
        self.assertTrue(story_reaction_provenance(provenance={"metadata": {"story_reaction_telemetry": {}}}))
        self.assertTrue(story_reaction_provenance(provenance={"schema": "MSC-TELEGRAM-STORY-REACTION-1.0"}))
        self.assertFalse(story_reaction_provenance(provenance={"text": "story reaction"}))
        self.assertFalse(story_reaction_provenance("telegram_story_availability"))
        for fn in (decode_packet, decode_interaction_observation):
            with self.assertRaisesRegex(ValueError, STORY_REACTION_ERROR):
                fn({"story_reaction_telemetry": self.sample()})
        with self.assertRaisesRegex(ValueError, STORY_REACTION_ERROR):
            require_offline_story_telemetry(provenance={"coverage": {"story_reacted": True}})
        require_offline_story_telemetry(provenance={"story_reacted": None})


if __name__ == "__main__":
    unittest.main()
