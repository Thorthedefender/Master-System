import unittest

from services.relational.msc_telegram_chat_folder import decode_chat_folder_membership
from services.relational.msc_interaction_decoder import decode_packet, decode_interaction_observation
from services.ingest.msc_source_tier import (
    CHAT_FOLDER_ERROR, chat_folder_provenance, require_offline_ui_telemetry,
    govern_contextual_telemetry, assign_source_tier,
)


class TelegramChatFolderTests(unittest.TestCase):
    def sample(self, **changes):
        row = {"ui_signal": "visible_chat_folder_labels", "chat_ref": "fixture-chat",
               "observer_account_ref": "fixture-owner", "source_ref": "fixture-capture",
               "observed_at": "2026-09-12T12:00:00-05:00", "era": "historical"}
        row.update(changes)
        return row

    def test_multiple_exact_labels_and_order(self):
        result = decode_chat_folder_membership(self.sample(folder_labels=[
            {"label": "Work", "visibility": "complete"},
            {"label": "Family", "visibility": "complete"},
            {"label": "Work", "visibility": "complete"},
            {"label": "work", "visibility": "complete"}]))
        self.assertEqual(result["observed_memberships"], ["Work", "Family", "work"])
        self.assertEqual(len(result["visible_labels"]), 4)
        self.assertEqual(result["state"], "BOUND_FOLDER_CONTEXT")
        self.assertIsNone(result["membership_list_complete"])

    def test_partial_labels_are_not_reconstructed(self):
        result = decode_chat_folder_membership(self.sample(folder_labels=[
            {"label": "Fam...", "visibility": "truncated"},
            {"label": None, "visibility": "obscured"},
            {"label": "Other", "visibility": "unknown"}]))
        self.assertEqual(result["observed_memberships"], [])
        self.assertEqual(result["visible_labels"][0]["label"], "Fam...")
        self.assertFalse(result["folder_labels_reconstructed"])

    def test_missing_and_empty_not_negative(self):
        for labels in (None, []):
            result = decode_chat_folder_membership(self.sample(folder_labels=labels))
            self.assertEqual(result["observed_memberships"], labels)
            self.assertFalse(result["nonmembership_established"])
        self.assertEqual(decode_chat_folder_membership({})["state"], "UNKNOWN")

    def test_binding_required(self):
        for field in ("chat_ref", "observer_account_ref", "source_ref"):
            with self.subTest(field=field):
                result = decode_chat_folder_membership(self.sample(**{field: None},
                    folder_labels=[{"label": "Work", "visibility": "complete"}]))
                self.assertEqual(result["state"], "UNBOUND_FOLDER_SIGNAL")
                self.assertIsNone(result["observed_memberships"])

    def test_invalid_fields_rejected(self):
        for fields in ({"ui_signal": "pin_icon"}, {"ui_signal": None, "folder_labels": []},
            {"folder_labels": "Work"}, {"folder_labels": [{"label": "Work"}]},
            {"folder_labels": [{"label": None, "visibility": "complete"}]},
            {"folder_labels": [{"label": "Work", "visibility": "complete", "pinned": True}]},
            {"observed_at": "2026-09-12T12:00:00"}, {"unread_count": 2}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                decode_chat_folder_membership(self.sample(**fields))

    def test_metadata_has_no_state_authority(self):
        for era in ("historical", "current", "unknown"):
            result = decode_chat_folder_membership(self.sample(era=era))
            self.assertEqual(result["era"], era)
            for key in ("proves_specific_message_seen", "proves_intent", "proves_consent",
                        "source_tier_promoted", "live_runtime_eligible", "moves_relational_state",
                        "moves_wall_state", "moves_gate_state", "moves_calibration_state"):
                self.assertFalse(result[key])

    def test_context_policy_exact_and_preserves_tier(self):
        assignment = assign_source_tier(artifact_class="UI_TELEMETRY", raw_source=True)
        result = govern_contextual_telemetry(telemetry_kind="presence",
            source_kind="telegram_chat_folder_membership", source_tier_assignment=assignment)
        self.assertEqual(result["telemetry_kind"], "chat_folder_membership")
        self.assertEqual(result["source_tier"], "tier1")
        self.assertEqual(result["lane"], "low_weight_contextual")
        self.assertFalse(result["may_independently_establish_behavioral_claim"])
        self.assertEqual(govern_contextual_telemetry(telemetry_kind="folder_membership_guess")["status"],
                         "not_applicable")

    def test_guard_exact_provenance(self):
        self.assertTrue(chat_folder_provenance("telegram_chat_folder_membership"))
        self.assertTrue(chat_folder_provenance(provenance={"metadata": {"chat_folder_membership": {}}}))
        self.assertFalse(chat_folder_provenance(provenance={"text": "chat folder membership"}))
        for fn in (decode_packet, decode_interaction_observation):
            with self.assertRaisesRegex(ValueError, CHAT_FOLDER_ERROR):
                fn({"chat_folder_membership": self.sample()})
        with self.assertRaisesRegex(ValueError, CHAT_FOLDER_ERROR):
            require_offline_ui_telemetry(provenance={"coverage": {"chat_folder_membership": {}}})


if __name__ == "__main__":
    unittest.main()
