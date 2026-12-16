import unittest

from services.relational.msc_telegram_unread_counter import decode_unread_counter
from services.relational.msc_interaction_decoder import decode_packet, decode_interaction_observation
from services.ingest.msc_source_tier import (
    UNREAD_COUNTER_ERROR, unread_counter_provenance, require_offline_ui_telemetry,
    govern_contextual_telemetry, assign_source_tier,
)


class TelegramUnreadCounterTests(unittest.TestCase):
    def sample(self, **changes):
        row = {"ui_signal": "gray_numbered_circle", "chat_ref": "fixture-chat",
               "observer_account_ref": "fixture-owner", "source_ref": "fixture-capture",
               "observed_at": "2026-09-12T12:00:00-05:00", "era": "historical",
               "visible_count": "12", "count_visibility": "complete"}
        row.update(changes)
        return row

    def test_gray_and_blue_badges(self):
        for signal, muted in (("gray_numbered_circle", True), ("blue_numbered_circle", False)):
            with self.subTest(signal=signal):
                result = decode_unread_counter(self.sample(ui_signal=signal))
                self.assertEqual(result["state"], "BOUND_UNREAD_COUNTER_CONTEXT")
                self.assertEqual(result["unread_count"], 12)
                self.assertIs(result["muted_in_observer_account"], muted)
                self.assertEqual(result["observer_account_ref"], "fixture-owner")

    def test_unclear_color_keeps_count_independent(self):
        result = decode_unread_counter(self.sample(ui_signal="numbered_circle_color_unresolved"))
        self.assertEqual(result["unread_count"], 12)
        self.assertIsNone(result["muted_in_observer_account"])

    def test_partial_count_not_reconstructed(self):
        for visibility, raw in (("truncated", "9..."), ("obscured", None),
                                ("unknown", "99+")):
            with self.subTest(visibility=visibility):
                result = decode_unread_counter(self.sample(visible_count=raw,
                    count_visibility=visibility))
                self.assertEqual(result["visible_count"], raw)
                self.assertIsNone(result["unread_count"])
                self.assertTrue(result["muted_in_observer_account"])
                self.assertFalse(result["count_reconstructed"])

    def test_missing_badge_is_unknown_not_zero(self):
        result = decode_unread_counter(self.sample(ui_signal=None,
            visible_count=None, count_visibility=None))
        self.assertEqual(result["state"], "UNKNOWN")
        self.assertIsNone(result["unread_count"])
        self.assertIsNone(result["muted_in_observer_account"])
        self.assertFalse(result["zero_unread_established"])

    def test_binding_required(self):
        for field in ("chat_ref", "observer_account_ref", "source_ref"):
            with self.subTest(field=field):
                result = decode_unread_counter(self.sample(**{field: None}))
                self.assertEqual(result["state"], "UNBOUND_UNREAD_SIGNAL")
                self.assertIsNone(result["unread_count"])
                self.assertIsNone(result["muted_in_observer_account"])

    def test_invalid_fields_rejected(self):
        for fields in ({"ui_signal": "green_circle"}, {"ui_signal": None},
            {"visible_count": "0"}, {"visible_count": "-1"}, {"visible_count": "1.5"},
            {"visible_count": "99+"}, {"visible_count": True}, {"visible_count": None},
            {"count_visibility": "guessed"}, {"observed_at": "2026-09-12T12:00:00"},
            {"other_person_read": True}, {"muted": False}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                decode_unread_counter(self.sample(**fields))

    def test_no_state_authority_in_any_era(self):
        for era in ("historical", "current", "unknown"):
            result = decode_unread_counter(self.sample(era=era))
            self.assertEqual(result["era"], era)
            for key in ("proves_specific_message_seen", "proves_other_person_attention",
                        "proves_intent", "proves_consent", "source_tier_promoted",
                        "live_runtime_eligible", "moves_relational_state", "moves_wall_state",
                        "moves_gate_state", "moves_calibration_state"):
                self.assertFalse(result[key])

    def test_context_policy_preserves_assigned_tier(self):
        assignment = assign_source_tier(artifact_class="UI_TELEMETRY", raw_source=True)
        result = govern_contextual_telemetry(telemetry_kind="presence",
            source_kind="telegram_unread_counter", source_tier_assignment=assignment)
        self.assertEqual(result["telemetry_kind"], "unread_counter")
        self.assertEqual(result["source_tier"], "tier1")
        self.assertEqual(result["lane"], "low_weight_contextual")
        self.assertFalse(result["may_independently_establish_behavioral_claim"])
        self.assertEqual(govern_contextual_telemetry(telemetry_kind="unread_guess")["status"],
                         "not_applicable")

    def test_exact_provenance_guard(self):
        self.assertTrue(unread_counter_provenance("telegram_unread_counter"))
        self.assertTrue(unread_counter_provenance(provenance={"metadata": {"unread_counter": {}}}))
        self.assertTrue(unread_counter_provenance(provenance={"schema": "MSC-TELEGRAM-UNREAD-COUNTER-1.0"}))
        self.assertFalse(unread_counter_provenance(provenance={"text": "unread counter"}))
        for fn in (decode_packet, decode_interaction_observation):
            with self.assertRaisesRegex(ValueError, UNREAD_COUNTER_ERROR):
                fn({"unread_counter": self.sample()})
        with self.assertRaisesRegex(ValueError, UNREAD_COUNTER_ERROR):
            require_offline_ui_telemetry(provenance={"coverage": {"unread_counter": {}}})


if __name__ == "__main__":
    unittest.main()
