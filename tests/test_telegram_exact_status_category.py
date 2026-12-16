import unittest

from services.relational.msc_telegram_exact_status_category import decode_exact_status_category
from services.relational.msc_interaction_decoder import decode_packet, decode_interaction_observation
from services.ingest.msc_source_tier import (
    EXACT_STATUS_CATEGORY_ERROR, exact_status_category_provenance,
    require_offline_ui_telemetry,
)


class TelegramExactStatusCategoryTests(unittest.TestCase):
    def test_explicit_category_has_no_timestamp(self):
        result = decode_exact_status_category({"ui_signal": "explicit_exact_status"})
        self.assertEqual(result["state"], "LAST_SEEN_EXACT")
        self.assertTrue(result["exact_status_category_visible"])
        self.assertIsNone(result["last_seen_at"])
        self.assertFalse(result["timestamp_retained"])
        self.assertIsNone(result["currently_online"])

    def test_missing_or_obscured_is_unknown(self):
        for data in ({}, {"ui_signal": None}, {"ui_signal": "obscured_status"}):
            result = decode_exact_status_category(data)
            self.assertEqual(result["state"], "PRESENCE_UNKNOWN")
            self.assertIsNone(result["exact_status_category_visible"])
            self.assertFalse(result["offline_established"])

    def test_other_or_raw_signals_rejected(self):
        for signal in ("blue_online_dot", "last_seen_recently", "12:34", "", True, []):
            with self.subTest(signal=signal), self.assertRaises(ValueError):
                decode_exact_status_category({"ui_signal": signal})

    def test_personal_data_and_history_not_accepted(self):
        for field in ("account_ref", "person_id", "observed_at", "last_seen_at",
                      "raw_status_text", "history", "poll_interval", "seen_at"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                decode_exact_status_category({"ui_signal": "explicit_exact_status",
                                              field: "fixture"})

    def test_no_authority(self):
        result = decode_exact_status_category({"ui_signal": "explicit_exact_status"})
        for key in ("identity_bound", "source_authenticity_verified",
                    "source_tier_promoted", "live_runtime_eligible",
                    "eligible_for_relational_evidence", "proves_specific_message_seen",
                    "creates_message_seen_at", "proves_reply", "proves_intent",
                    "proves_consent", "moves_relational_state", "moves_wall_state",
                    "moves_gate_state", "moves_calibration_state"):
            self.assertFalse(result[key])

    def test_declared_provenance_rejected_not_text(self):
        self.assertTrue(exact_status_category_provenance("telegram_exact_status_category"))
        self.assertTrue(exact_status_category_provenance(provenance={
            "metadata": {"schema": "MSC-TELEGRAM-EXACT-STATUS-CATEGORY-1.0"}}))
        self.assertFalse(exact_status_category_provenance(provenance={
            "text": "last seen exact"}))
        for fn in (decode_packet, decode_interaction_observation):
            with self.assertRaisesRegex(ValueError, EXACT_STATUS_CATEGORY_ERROR):
                fn({"telegram_exact_status_category": {"ui_signal": "explicit_exact_status"}})
        with self.assertRaisesRegex(ValueError, EXACT_STATUS_CATEGORY_ERROR):
            require_offline_ui_telemetry(provenance={"coverage": {
                "telegram_exact_status_category": {}}})


if __name__ == "__main__":
    unittest.main()
