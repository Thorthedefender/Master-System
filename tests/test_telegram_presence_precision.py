import unittest

from services.relational.msc_telegram_presence_precision import classify_presence_precision
from services.relational.msc_interaction_decoder import decode_packet, decode_interaction_observation
from services.ingest.msc_source_tier import (
    PRESENCE_PRECISION_ERROR, presence_precision_provenance, require_offline_ui_telemetry,
)


class TelegramPresencePrecisionTests(unittest.TestCase):
    def test_four_categories(self):
        for state, expected, last_seen in (
            ("ONLINE_NOW", "screenshot_time", "UNKNOWN"),
            ("LAST_SEEN_EXACT", "exact", "EXACT"),
            ("LAST_SEEN_COARSE", "coarse", "COARSE"),
            ("PRESENCE_UNKNOWN", "unknown", "UNKNOWN"),
        ):
            with self.subTest(state=state):
                result = classify_presence_precision({"state": state})
                self.assertEqual(result["state"], state)
                self.assertEqual(result["precision"], expected)
                self.assertEqual(result["last_seen_precision"], last_seen)

    def test_missing_is_unknown_not_offline(self):
        for data in ({}, {"state": None}):
            result = classify_presence_precision(data)
            self.assertEqual(result["state"], "PRESENCE_UNKNOWN")
            self.assertEqual(result["last_seen_precision"], "UNKNOWN")
            self.assertFalse(result["offline_established"])
            self.assertIsNone(result["currently_online"])

    def test_no_time_for_any_category(self):
        for state in ("ONLINE_NOW", "LAST_SEEN_EXACT", "LAST_SEEN_COARSE",
                      "PRESENCE_UNKNOWN"):
            result = classify_presence_precision({"state": state})
            self.assertIsNone(result["last_seen_at"])
            self.assertIsNone(result["observed_at"])
            self.assertFalse(result["timestamp_invented"])
            self.assertFalse(result["timestamp_retained"])

    def test_invalid_categories_rejected(self):
        for state in ("recently", "12:34", "", True, [], {}):
            with self.subTest(state=state), self.assertRaises(ValueError):
                classify_presence_precision({"state": state})

    def test_reject_personal_payload_and_caller_precision(self):
        for field in ("person_id", "account_ref", "last_seen_at", "observed_at",
                      "history", "raw_status_text", "precision", "source_tier"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                classify_presence_precision({"state": "LAST_SEEN_COARSE", field: "fixture"})

    def test_no_runtime_or_evidence_authority(self):
        result = classify_presence_precision({"state": "LAST_SEEN_EXACT"})
        for key in ("identity_bound", "source_authenticity_verified", "source_tier_promoted",
                    "live_runtime_eligible", "eligible_for_relational_evidence",
                    "proves_specific_message_seen", "creates_message_seen_at", "proves_reply",
                    "proves_intent", "proves_consent", "moves_relational_state",
                    "moves_wall_state", "moves_gate_state", "moves_calibration_state"):
            self.assertFalse(result[key])

    def test_provenance_guard(self):
        self.assertTrue(presence_precision_provenance("telegram_presence_precision"))
        self.assertTrue(presence_precision_provenance(provenance={
            "metadata": {"schema": "MSC-TELEGRAM-PRESENCE-PRECISION-1.0"}}))
        self.assertFalse(presence_precision_provenance(provenance={"text": "presence precision"}))
        for fn in (decode_packet, decode_interaction_observation):
            with self.assertRaisesRegex(ValueError, PRESENCE_PRECISION_ERROR):
                fn({"telegram_presence_precision": {"state": "LAST_SEEN_COARSE"}})
        with self.assertRaisesRegex(ValueError, PRESENCE_PRECISION_ERROR):
            require_offline_ui_telemetry(provenance={"coverage": {
                "telegram_presence_precision": {}}})


if __name__ == "__main__":
    unittest.main()
