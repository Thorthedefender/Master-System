import unittest

from services.relational.msc_telegram_pinned_chat import decode_pinned_chat
from services.relational.msc_interaction_decoder import decode_packet, decode_interaction_observation
from services.ingest.msc_source_tier import (
    CHAT_PIN_ERROR, chat_pin_provenance, require_offline_ui_telemetry,
    govern_contextual_telemetry, assign_source_tier,
)


class TelegramPinnedChatTests(unittest.TestCase):
    def sample(self, **changes):
        row = {"ui_signal": "pin_icon_beside_chat_time", "chat_ref": "fixture-chat",
               "observer_account_ref": "fixture-owner", "source_ref": "fixture-capture",
               "viewed_folder_ref": "fixture-folder",
               "observed_at": "2026-09-12T12:00:00-05:00", "era": "historical"}
        row.update(changes)
        return row

    def test_positive_icon_is_folder_specific(self):
        result = decode_pinned_chat(self.sample())
        self.assertEqual(result["state"], "BOUND_FOLDER_PIN_CONTEXT")
        self.assertEqual(result["viewed_folder_ref"], "fixture-folder")
        self.assertTrue(result["pinned_in_viewed_folder"])
        self.assertIsNone(result["pinned_in_other_folders"])
        self.assertIsNone(result["pin_rank"])

    def test_missing_icon_is_not_unpinned(self):
        result = decode_pinned_chat(self.sample(ui_signal=None))
        self.assertEqual(result["state"], "UNKNOWN")
        self.assertIsNone(result["pinned_in_viewed_folder"])
        self.assertFalse(result["unpinned_established"])

    def test_all_scope_bindings_required(self):
        for field in ("chat_ref", "observer_account_ref", "source_ref", "viewed_folder_ref"):
            with self.subTest(field=field):
                result = decode_pinned_chat(self.sample(**{field: None}))
                self.assertEqual(result["state"], "UNBOUND_PIN_SIGNAL")
                self.assertIsNone(result["pinned_in_viewed_folder"])

    def test_report_never_establishes_pin(self):
        result = decode_pinned_chat(self.sample(ui_signal=None,
            reported_context="Usually near the top"))
        self.assertEqual(result["reported_context"], "Usually near the top")
        self.assertEqual(result["reported_context_source"], "user_report")
        self.assertFalse(result["reported_context_screenshot_verified"])
        self.assertFalse(result["reported_context_establishes_pin"])
        self.assertIsNone(result["pinned_in_viewed_folder"])
        both = decode_pinned_chat(self.sample(reported_context="Usually near the top"))
        self.assertTrue(both["pinned_in_viewed_folder"])
        self.assertFalse(both["reported_context_screenshot_verified"])

    def test_invalid_fields_rejected(self):
        for fields in ({"ui_signal": "top_row"}, {"ui_signal": "no_pin_icon"},
                {"viewed_folder_ref": ""}, {"observed_at": "2026-09-12T12:00:00"},
                {"pin_rank": 1}, {"pinned_in_other_folders": True}, {"unread_count": 2}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                decode_pinned_chat(self.sample(**fields))

    def test_no_state_authority_in_any_era(self):
        for era in ("historical", "current", "unknown"):
            result = decode_pinned_chat(self.sample(era=era))
            self.assertEqual(result["era"], era)
            for key in ("proves_specific_message_seen", "proves_intent", "proves_consent",
                        "source_tier_promoted", "live_runtime_eligible", "moves_relational_state",
                        "moves_wall_state", "moves_gate_state", "moves_calibration_state"):
                self.assertFalse(result[key])

    def test_context_policy_preserves_assigned_tier(self):
        assignment = assign_source_tier(artifact_class="UI_TELEMETRY", raw_source=True)
        result = govern_contextual_telemetry(telemetry_kind="presence",
            source_kind="telegram_pinned_chat", source_tier_assignment=assignment)
        self.assertEqual(result["telemetry_kind"], "pinned_chat")
        self.assertEqual(result["source_tier"], "tier1")
        self.assertEqual(result["lane"], "low_weight_contextual")
        self.assertFalse(result["may_independently_establish_behavioral_claim"])
        self.assertEqual(govern_contextual_telemetry(telemetry_kind="pin_rank_guess")["status"],
                         "not_applicable")

    def test_exact_provenance_guard(self):
        self.assertTrue(chat_pin_provenance("telegram_pinned_chat"))
        self.assertTrue(chat_pin_provenance(provenance={"metadata": {"chat_pin": {}}}))
        self.assertTrue(chat_pin_provenance(provenance={"schema": "MSC-TELEGRAM-PINNED-CHAT-1.0"}))
        self.assertFalse(chat_pin_provenance(provenance={"text": "pinned chat"}))
        for fn in (decode_packet, decode_interaction_observation):
            with self.assertRaisesRegex(ValueError, CHAT_PIN_ERROR):
                fn({"pinned_chat": self.sample()})
        with self.assertRaisesRegex(ValueError, CHAT_PIN_ERROR):
            require_offline_ui_telemetry(provenance={"coverage": {"pinned_chat": {}}})


if __name__ == "__main__":
    unittest.main()
