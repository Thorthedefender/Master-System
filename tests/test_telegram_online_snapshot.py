import unittest

from services.relational.msc_telegram_online_snapshot import decode_online_snapshot
from services.relational.msc_interaction_decoder import decode_packet, decode_interaction_observation
from services.ingest.msc_source_tier import (
    ONLINE_SNAPSHOT_ERROR, online_snapshot_provenance, require_offline_ui_telemetry,
)


class TelegramOnlineSnapshotTests(unittest.TestCase):
    def test_explicit_signals_are_capture_scoped(self):
        for signal in ("blue_online_dot", "explicit_online_status"):
            with self.subTest(signal=signal):
                result = decode_online_snapshot({"ui_signal": signal})
                self.assertEqual(result["state"], "ONLINE_NOW")
                self.assertEqual(result["precision"], "screenshot_time")
                self.assertTrue(result["online_at_source_capture"])
                self.assertIsNone(result["currently_online"])
                self.assertIsNone(result["last_seen_at"])

    def test_missing_and_obscured_are_unknown(self):
        for data in ({}, {"ui_signal": None}, {"ui_signal": "obscured_status"}):
            result = decode_online_snapshot(data)
            self.assertEqual(result["state"], "PRESENCE_UNKNOWN")
            self.assertIsNone(result["online_at_source_capture"])
            self.assertFalse(result["offline_established"])

    def test_other_ui_signals_not_conflated(self):
        for signal in ("blue_numbered_circle", "last_seen_recently",
                       "green_avatar_ring", True, [], ""):
            with self.subTest(signal=signal), self.assertRaises(ValueError):
                decode_online_snapshot({"ui_signal": signal})

    def test_identity_history_and_time_fields_not_accepted(self):
        for field in ("account_ref", "person_id", "observed_at", "history", "poll_interval",
                      "last_seen_at", "raw_status_text", "seen_at"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                decode_online_snapshot({"ui_signal": "blue_online_dot", field: "fixture"})

    def test_no_evidentiary_or_runtime_authority(self):
        result = decode_online_snapshot({"ui_signal": "blue_online_dot"})
        for key in ("identity_bound", "source_authenticity_verified", "source_tier_promoted",
                    "live_runtime_eligible", "proves_specific_message_seen", "creates_message_seen_at",
                    "proves_reply", "proves_intent", "proves_consent", "moves_relational_state",
                    "moves_wall_state", "moves_gate_state", "moves_calibration_state"):
            self.assertFalse(result[key])

    def test_exact_provenance_guard(self):
        self.assertTrue(online_snapshot_provenance("telegram_online_snapshot"))
        self.assertTrue(online_snapshot_provenance(provenance={
            "metadata": {"schema": "MSC-TELEGRAM-ONLINE-SNAPSHOT-1.0"}}))
        self.assertFalse(online_snapshot_provenance(provenance={"text": "online now"}))
        for fn in (decode_packet, decode_interaction_observation):
            with self.assertRaisesRegex(ValueError, ONLINE_SNAPSHOT_ERROR):
                fn({"telegram_online_snapshot": {"ui_signal": "blue_online_dot"}})
        with self.assertRaisesRegex(ValueError, ONLINE_SNAPSHOT_ERROR):
            require_offline_ui_telemetry(provenance={"coverage": {
                "telegram_online_snapshot": {}}})


if __name__ == "__main__":
    unittest.main()
