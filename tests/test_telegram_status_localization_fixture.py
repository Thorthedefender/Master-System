import unittest

from services.relational.msc_telegram_status_localization_fixture import status_localization_fixture
from services.relational.msc_interaction_decoder import decode_packet, decode_interaction_observation
from services.ingest.msc_source_tier import (
    STATUS_LOCALIZATION_FIXTURE_ERROR, status_localization_fixture_provenance,
    require_offline_ui_telemetry,
)


class TelegramStatusLocalizationFixtureTests(unittest.TestCase):
    def test_literal_templates_preserved_separately_from_role(self):
        for fixture, literal in (
            ("standard_exact", "Last seen at HH:MM"),
            ("custom_exact", "Last active at HH:MM"),
            ("localized_exact", "Visto a las HH:MM"),
        ):
            with self.subTest(fixture=fixture):
                result = status_localization_fixture({"fixture_id": fixture})
                self.assertEqual(result["raw_status_text"], literal)
                self.assertEqual(result["state"], "LAST_SEEN_EXACT")
                self.assertIsNone(result["last_seen_at"])

    def test_coarse_online_and_missing_roles(self):
        for fixture, role in (
            ("standard_coarse", "LAST_SEEN_COARSE"),
            ("custom_coarse", "LAST_SEEN_COARSE"),
            ("standard_online", "ONLINE_NOW"),
            ("missing", "PRESENCE_UNKNOWN"),
        ):
            result = status_localization_fixture({"fixture_id": fixture})
            self.assertEqual(result["state"], role)
            self.assertFalse(result["timestamp_retained"])
        self.assertIsNone(status_localization_fixture({"fixture_id": "missing"})["raw_status_text"])

    def test_reject_arbitrary_fixture_ids(self):
        for fixture in ("unknown", "12:34", "", None, True, []):
            with self.subTest(fixture=fixture), self.assertRaises(ValueError):
                status_localization_fixture({"fixture_id": fixture})
        for value in ({}, None, []):
            with self.assertRaises(ValueError):
                status_localization_fixture(value)

    def test_reject_real_observation_fields(self):
        for field in ("raw_status_text", "state", "last_seen_at", "observed_at",
                      "account_ref", "person_id", "history", "source_ref"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                status_localization_fixture({"fixture_id": "custom_exact", field: "fixture"})

    def test_no_authority(self):
        result = status_localization_fixture({"fixture_id": "custom_exact"})
        self.assertTrue(result["synthetic_only"])
        self.assertTrue(result["semantic_role_declared_by_fixture"])
        for key in ("real_observation", "identity_bound", "source_authenticity_verified",
                    "source_tier_promoted", "live_runtime_eligible",
                    "eligible_for_relational_evidence", "proves_specific_message_seen",
                    "creates_message_seen_at", "proves_reply", "proves_intent",
                    "proves_consent", "moves_relational_state", "moves_wall_state",
                    "moves_gate_state", "moves_calibration_state"):
            self.assertFalse(result[key])

    def test_explicit_fixture_provenance_blocked(self):
        self.assertTrue(status_localization_fixture_provenance("telegram_status_localization_fixture"))
        self.assertTrue(status_localization_fixture_provenance(provenance={
            "metadata": {"schema": "MSC-TELEGRAM-STATUS-LOCALIZATION-FIXTURE-1.0"}}))
        self.assertFalse(status_localization_fixture_provenance(provenance={
            "text": "custom status localization"}))
        for fn in (decode_packet, decode_interaction_observation):
            with self.assertRaisesRegex(ValueError, STATUS_LOCALIZATION_FIXTURE_ERROR):
                fn({"telegram_status_localization_fixture": {"fixture_id": "custom_exact"}})
        with self.assertRaisesRegex(ValueError, STATUS_LOCALIZATION_FIXTURE_ERROR):
            require_offline_ui_telemetry(provenance={"coverage": {
                "telegram_status_localization_fixture": {}}})


if __name__ == "__main__":
    unittest.main()
