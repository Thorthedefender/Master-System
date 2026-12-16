import unittest

from services.relational.msc_telegram_story_viewer import decode_story_viewer_telemetry
from services.ingest.msc_source_tier import story_viewer_provenance


class TelegramStoryViewerTests(unittest.TestCase):
    def sample(self, **changes):
        data = {"ui_signal": "own_story_viewer_panel", "story_ref": "fixture-story",
                "owner_account_ref": "fixture-owner", "observer_account_ref": "fixture-owner",
                "source_ref": "fixture-capture", "era": "historical",
                "posted_at": "2026-09-12T10:00:00-05:00",
                "observed_at": "2026-09-12T12:00:00-05:00"}
        data.update(changes)
        return data

    def test_explicit_viewer_and_timestamp_separate_from_reaction(self):
        result = decode_story_viewer_telemetry(self.sample(total_view_count=4,
            viewer_records=[{"viewer_ref": "fixture-viewer", "viewed_at": "2026-09-12T11:00:00-05:00"}]))
        self.assertEqual(result["state"], "SOURCE_VIEWER_TELEMETRY")
        self.assertEqual(result["total_view_count"], 4)
        self.assertEqual(result["viewer_records"][0]["viewed_at"], "2026-09-12T11:00:00-05:00")
        self.assertIsNone(result["story_reacted"])
        self.assertIsNone(result["viewer_list_complete"])

    def test_count_only_and_empty_are_not_nonviewing(self):
        for count in (None, 0, 4):
            result = decode_story_viewer_telemetry(self.sample(total_view_count=count))
            self.assertEqual(result["total_view_count"], count)
            self.assertIsNone(result["viewer_records"])
            self.assertFalse(result["non_viewing_established"])

    def test_missing_timestamp_remains_unknown(self):
        result = decode_story_viewer_telemetry(self.sample(viewer_records=[{"viewer_ref": "fixture-viewer"}]))
        self.assertIsNone(result["viewer_records"][0]["viewed_at"])

    def test_unbound_rows_not_promoted(self):
        result = decode_story_viewer_telemetry(self.sample(source_ref=None, total_view_count=1,
            viewer_records=[{"viewer_ref": "fixture-viewer"}]))
        self.assertEqual(result["state"], "UNBOUND_VIEWER_SIGNAL")
        self.assertIsNone(result["viewer_records"])
        self.assertIsNone(result["total_view_count"])

    def test_owner_and_panel_required(self):
        for changes in ({"observer_account_ref": "other"}, {"ui_signal": "green_avatar_ring"},
                        {"ui_signal": None, "total_view_count": 1}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                decode_story_viewer_telemetry(self.sample(**changes))

    def test_invalid_chronology_and_counts_rejected(self):
        for changes in ({"total_view_count": True}, {"total_view_count": -1},
            {"total_view_count": 0, "viewer_records": [{"viewer_ref": "x"}]},
            {"viewer_records": [{"viewer_ref": "x"}, {"viewer_ref": "x"}]},
            {"viewer_records": [{"viewer_ref": "x", "viewed_at": "2026-09-12T09:00:00-05:00"}]},
            {"viewer_records": [{"viewer_ref": "x", "viewed_at": "2026-09-12T13:00:00-05:00"}]},
            {"viewer_records": [{"viewer_ref": "x", "viewed_at": "2026-09-12T11:00:00"}]}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                decode_story_viewer_telemetry(self.sample(**changes))

    def test_no_reaction_or_authority(self):
        with self.assertRaises(ValueError):
            decode_story_viewer_telemetry(self.sample(viewer_records=[{"viewer_ref": "x", "reaction": "heart"}]))
        for era in ("historical", "current", "unknown"):
            result = decode_story_viewer_telemetry(self.sample(era=era))
            for field in ("source_tier_promoted", "live_runtime_eligible", "moves_relational_state",
                          "moves_wall_state", "moves_gate_state", "moves_calibration_state",
                          "creates_authenticated_view_receipt", "creates_reaction_receipt", "consent_inferred"):
                self.assertFalse(result[field])

    def test_provenance_is_exact_and_nested(self):
        self.assertTrue(story_viewer_provenance("telegram_story_viewer"))
        self.assertTrue(story_viewer_provenance(provenance={"metadata": {"story_viewer_telemetry": {}}}))
        self.assertTrue(story_viewer_provenance(provenance={"schema": "MSC-TELEGRAM-STORY-VIEWER-1.0"}))
        self.assertFalse(story_viewer_provenance(provenance={"text": "story viewer"}))
        self.assertFalse(story_viewer_provenance("telegram_story_availability"))


if __name__ == "__main__":
    unittest.main()
