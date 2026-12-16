import unittest

from services.relational.msc_interaction_decoder import (
    TELEGRAM_STORY_AVAILABILITY_SCHEMA, decode_story_availability,
    decode_packet, decode_interaction_observation,
)
from services.ingest.msc_source_tier import (
    assign_source_tier, govern_contextual_telemetry,
)


class TelegramStoryAvailabilityTests(unittest.TestCase):
    def sample(self, **changes):
        item = {"ui_signal": "green_avatar_ring", "account_ref": "account-a",
                "observer_account_ref": "account-b", "source_ref": "fixture-1",
                "observed_at": "2026-09-12T12:00:00-05:00", "era": "historical"}
        item.update(changes)
        return item

    def test_green_ring_is_scoped_availability(self):
        r = decode_story_availability(self.sample())
        self.assertEqual(r["schema"], TELEGRAM_STORY_AVAILABILITY_SCHEMA)
        self.assertEqual(r["state"], "AVAILABLE_AT_SOURCE_CAPTURE")
        self.assertTrue(r["story_available"])
        self.assertEqual(r["observer_account_ref"], "account-b")
        self.assertIsNone(r["post_count"])
        self.assertIsNone(r["specific_story_ref"])
        self.assertIsNone(r["audience_label"])
        self.assertFalse(r["audience_inferred"])

    def test_expanded_strip_keeps_declared_chain(self):
        r = decode_story_availability(self.sample(ui_signal="expanded_story_strip_account",
            post_count=3, specific_story_ref="story-2", audience_label="Contacts"))
        self.assertEqual(r["post_count"], 3)
        self.assertEqual(r["specific_story_ref"], "story-2")
        self.assertEqual(r["audience_label"], "Contacts")

    def test_missing_signal_is_unknown_not_negative(self):
        r = decode_story_availability(self.sample(ui_signal=None))
        self.assertEqual(r["state"], "UNKNOWN")
        self.assertIsNone(r["story_available"])
        self.assertFalse(r["absence_established"])

    def test_unbound_signal_does_not_guess_account(self):
        for key in ("account_ref", "observer_account_ref", "source_ref"):
            with self.subTest(key=key):
                r = decode_story_availability(self.sample(**{key: None}, post_count=2))
                self.assertEqual(r["state"], "UNBOUND_AVAILABILITY_SIGNAL")
                self.assertIsNone(r["story_available"])
                self.assertIsNone(r["post_count"])

    def test_unrecognized_signal_rejected(self):
        with self.assertRaisesRegex(ValueError, "unrecognized"):
            decode_story_availability(self.sample(ui_signal="blue_online_dot"))

    def test_invalid_count_rejected(self):
        for count in (True, 0, -1, 1.5, "3", 10001):
            with self.subTest(count=count), self.assertRaises(ValueError):
                decode_story_availability(self.sample(post_count=count))

    def test_details_without_availability_signal_rejected(self):
        with self.assertRaisesRegex(ValueError, "explicit availability signal"):
            decode_story_availability(self.sample(ui_signal=None, post_count=2))

    def test_timestamp_does_not_gain_invented_timezone(self):
        with self.assertRaisesRegex(ValueError, "offset timestamp"):
            decode_story_availability(self.sample(observed_at="2026-09-12T12:00:00"))
        self.assertIsNone(decode_story_availability(self.sample(observed_at=None))["observed_at"])

    def test_historical_context_no_live_promotion(self):
        r = decode_story_availability(self.sample())
        self.assertEqual(r["era"], "historical")
        for key in ("source_authenticity_verified", "source_tier_promoted",
                    "moves_relational_state", "moves_wall_state", "moves_gate_state",
                    "moves_calibration_state", "live_runtime_eligible",
                    "creates_view_receipt", "creates_reaction_receipt"):
            self.assertFalse(r[key])
        self.assertIsNone(r["story_viewed"])
        self.assertIsNone(r["story_reacted"])

    def test_future_viewer_reaction_fields_not_consumed(self):
        with self.assertRaisesRegex(ValueError, "unsupported"):
            decode_story_availability(self.sample(viewed_at="2026-09-12T12:00:00-05:00"))

    def test_packet_and_interaction_preserve_optional_context(self):
        packet = {"story_availability": self.sample()}
        self.assertEqual(decode_packet(packet)["story_availability"],
                         decode_interaction_observation(packet)["story_availability"])
        self.assertNotIn("story_availability", decode_packet({}))
        self.assertNotIn("story_availability", decode_interaction_observation({}))

    def test_governance_direct_provenance_context_only(self):
        assignment = assign_source_tier(artifact_class="UI_TELEMETRY", raw_source=True)
        r = govern_contextual_telemetry(telemetry_kind="telegram_story_availability",
                                       source_tier_assignment=assignment)
        self.assertEqual(r["source_tier"], "tier1")
        self.assertEqual(r["telemetry_kind"], "story_availability")
        self.assertEqual(r["lane"], "low_weight_contextual")
        self.assertIsNone(r["numeric_weight"])
        self.assertFalse(r["may_independently_establish_behavioral_claim"])
        self.assertFalse(r["moves_relational_state"])

    def test_availability_does_not_accept_message_view_claims(self):
        for key, value in (("seen_at", "2026-09-12T12:00:00-05:00"),
                           ("checkmarks", 2), ("story_viewed", True),
                           ("response_occurred", False), ("text", "message")):
            with self.subTest(key=key):
                packet = {"story_availability": self.sample(), key: value}
                for decode in (decode_packet, decode_interaction_observation):
                    with self.assertRaisesRegex(ValueError, "separate availability"):
                        decode(packet)

    def test_availability_policy_wins_over_generic_context_label(self):
        r = govern_contextual_telemetry(telemetry_kind="presence",
                                      source_kind="telegram_story_availability")
        self.assertEqual(r["telemetry_kind"], "story_availability")
        self.assertFalse(r["proves_story_viewed"])
        self.assertIsNone(r["story_viewed"])

    def test_no_fuzzy_story_view_or_reaction_classification(self):
        for kind in ("story_view", "telegram_story_reaction", "story_availability_viewed"):
            self.assertEqual(govern_contextual_telemetry(telemetry_kind=kind)["status"],
                             "not_applicable")


    def test_account_navigation_explicit_count_and_story(self):
        r = decode_story_availability(self.sample(ui_signal="account_story_navigation",
            post_count=4, specific_story_ref="fixture-story"))
        n = r["account_navigation"]
        self.assertEqual(n["source_capability"], "CAP-266")
        self.assertEqual(n["state"], "BOUND_ACCOUNT_NAVIGATION")
        self.assertEqual(n["account_ref"], "account-a")
        self.assertEqual(n["observer_account_ref"], "account-b")
        self.assertEqual(n["source_ref"], "fixture-1")
        self.assertEqual(n["post_count"], 4)
        self.assertEqual(n["specific_story_ref"], "fixture-story")
        self.assertEqual(n["post_count_basis"], "explicit_account_navigation")

    def test_navigation_count_and_specific_story_independent(self):
        for fields in ({"post_count": 5}, {"specific_story_ref": "fixture-story"}, {}):
            with self.subTest(fields=fields):
                n = decode_story_availability(self.sample(
                    ui_signal="account_story_navigation", **fields))["account_navigation"]
                self.assertEqual(n["post_count"], fields.get("post_count"))
                self.assertEqual(n["specific_story_ref"], fields.get("specific_story_ref"))
                self.assertFalse(n["count_inferred_from_story_reference"])

    def test_navigation_requires_bound_account_observer_capture(self):
        for field in ("account_ref", "observer_account_ref", "source_ref"):
            with self.subTest(field=field):
                r = decode_story_availability(self.sample(ui_signal="account_story_navigation",
                    post_count=4, specific_story_ref="fixture-story", **{field: None}))
                n = r["account_navigation"]
                self.assertEqual(n["state"], "UNBOUND_NAVIGATION_SIGNAL")
                self.assertIsNone(n["post_count"])
                self.assertIsNone(n["specific_story_ref"])
                self.assertIsNone(n["account_ref"])

    def test_ring_and_strip_do_not_manufacture_navigation(self):
        for signal in ("green_avatar_ring", "expanded_story_strip_account", None):
            r = decode_story_availability(self.sample(ui_signal=signal))
            self.assertNotIn("account_navigation", r)

    def test_navigation_remains_nonlive_and_not_viewing(self):
        for era in ("historical", "current", "unknown"):
            r = decode_story_availability(self.sample(ui_signal="account_story_navigation",
                post_count=2, era=era))
            n = r["account_navigation"]
            self.assertEqual(n["era"], era)
            for key in ("count_is_lifetime_total", "viewing_established", "reaction_established",
                        "source_tier_promoted", "live_runtime_eligible"):
                self.assertFalse(n[key])
            self.assertTrue(n["count_is_capture_scoped"])
            self.assertIsNone(r["story_viewed"])
            self.assertIsNone(r["story_reacted"])
            self.assertFalse(r["moves_relational_state"])

    def test_navigation_packet_preserves_context_and_rejects_view_claim(self):
        data = {"story_availability": self.sample(ui_signal="account_story_navigation", post_count=3)}
        self.assertEqual(decode_packet(data)["story_availability"]["account_navigation"],
                         decode_interaction_observation(data)["story_availability"]["account_navigation"])
        for fn in (decode_packet, decode_interaction_observation):
            with self.assertRaisesRegex(ValueError, "separate availability"):
                fn({**data, "story_viewed": True})

    def test_navigation_rejects_invalid_count_and_extra_viewer_fields(self):
        for fields in ({"post_count": 0}, {"post_count": True}, {"post_count": "3"},
                       {"viewer_records": []}, {"total_view_count": 3}, {"reaction_records": []}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                decode_story_availability(self.sample(ui_signal="account_story_navigation", **fields))


if __name__ == "__main__":
    unittest.main()
