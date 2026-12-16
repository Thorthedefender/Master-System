import tempfile
import unittest
from pathlib import Path

from services.relational.msc_external_social_circle_integration import (
    AUTHORITY_LAWS,
    ERROR,
    SCHEMA,
    SOURCE_RULES,
    ExternalSocialCircleIntegrationEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class ExternalSocialCircleIntegrationEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-els",
            label="Learning Thor",
        )
        self.relation_id = relation["relation_id"]
        self.engine = ExternalSocialCircleIntegrationEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def packet(
        self,
        suffix: str,
        *,
        identity_key="external-person-a",
        identity_grounded=True,
        social_context=True,
        source_ref=None,
        source_tier="tier2",
        source_identity="Master Wall EOD 2026-09-26",
        observed_at="2026-09-26T18:00:00Z",
    ):
        return {
            "packet_id": "social-" + suffix,
            "identity_key": identity_key,
            "identity_grounded": identity_grounded,
            "social_context_observed": social_context,
            "source_ref": source_ref or "master-wall-eod:" + suffix,
            "source_tier": source_tier,
            "source_identity": source_identity,
            "observed_at": observed_at,
        }

    def evaluate(self, packets=None, **overrides):
        payload = {
            "relation_id": self.relation_id,
            "horizon_kind": "CURRENT",
            "social_context_packets": (
                [self.packet("established")] if packets is None else packets
            ),
        }
        payload.update(overrides)
        return self.engine.evaluate(**payload)

    def test_identity_grounded_social_context_establishes_integration(self):
        result = self.evaluate()
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "EXTERNAL_SOCIAL_CIRCLE_INTEGRATION_BY_IDENTITY_ESTABLISHED",
        )
        self.assertEqual(result["status"], "STATE_RESOLVED")
        self.assertTrue(result["integration_by_identity_established"])
        self.assertEqual(result["identity_grounded_count"], 1)
        self.assertEqual(result["social_context_count"], 1)
        self.assertEqual(result["established_packet_count"], 1)
        self.assertTrue(result["verification"]["ok"])

    def test_recovered_blocking_fixture_not_established(self):
        result = self.evaluate(
            [
                self.packet(
                    "blocking",
                    identity_grounded=False,
                    social_context=False,
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "EXTERNAL_SOCIAL_CIRCLE_INTEGRATION_BY_IDENTITY_NOT_ESTABLISHED",
        )
        self.assertFalse(result["integration_by_identity_established"])
        self.assertEqual(
            result["metadata"]["blocking_fixture"],
            "External/social-circle integration by identity: not established.",
        )

    def test_social_context_without_identity_is_no_integration(self):
        result = self.evaluate(
            [
                self.packet(
                    "social-only",
                    identity_grounded=False,
                    social_context=True,
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "SOCIAL_CONTEXT_WITHOUT_IDENTITY_NO_INTEGRATION",
        )
        self.assertFalse(result["integration_by_identity_established"])

    def test_identity_without_social_context_is_no_integration(self):
        result = self.evaluate(
            [
                self.packet(
                    "identity-only",
                    identity_grounded=True,
                    social_context=False,
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "IDENTITY_WITHOUT_SOCIAL_CONTEXT_NO_INTEGRATION",
        )
        self.assertFalse(result["integration_by_identity_established"])

    def test_empty_packets_resolve_unknown_no_data(self):
        result = self.evaluate([])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_SOCIAL_CONTEXT_PACKET",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertFalse(result["integration_by_identity_established"])

    def test_multiple_identities_preserve_identity_keys(self):
        result = self.evaluate(
            [
                self.packet("a", identity_key="external-person-a"),
                self.packet("b", identity_key="external-person-b"),
            ]
        )
        self.assertEqual(
            result["identity_keys"],
            ["external-person-a", "external-person-b"],
        )
        self.assertEqual(result["established_packet_count"], 2)

    def test_generic_social_presence_without_identity_never_counts(self):
        result = self.evaluate(
            [
                self.packet(
                    "generic-group",
                    identity_key="unresolved-group-member",
                    identity_grounded=False,
                    social_context=True,
                )
            ]
        )
        self.assertFalse(result["integration_by_identity_established"])
        self.assertFalse(
            result["metadata"]["generic_group_presence_is_identity_integration"]
        )
        self.assertFalse(
            result["metadata"]["unresolved_identity_is_identity_integration"]
        )

    def test_not_established_is_not_negative_relationship_evidence(self):
        result = self.evaluate(
            [self.packet("none", identity_grounded=False, social_context=False)]
        )
        self.assertFalse(
            result["metadata"]["not_established_is_negative_relationship_evidence"]
        )

    def test_missing_packet_provenance_is_rejected(self):
        packet = self.packet("missing")
        packet["source_ref"] = ""
        with self.assertRaisesRegex(ValueError, "every packet requires"):
            self.evaluate([packet])

    def test_missing_identity_key_is_rejected(self):
        packet = self.packet("missing-identity")
        packet["identity_key"] = ""
        with self.assertRaisesRegex(ValueError, "every packet requires"):
            self.evaluate([packet])

    def test_invalid_identity_grounded_state_is_rejected(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.evaluate(
                [self.packet("invalid-id", identity_grounded="MAYBE")]
            )

    def test_invalid_social_context_state_is_rejected(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.evaluate(
                [self.packet("invalid-social", social_context="MAYBE")]
            )

    def test_duplicate_packet_ids_are_rejected(self):
        first = self.packet("dup", identity_key="external-person-a")
        second = self.packet("dup", identity_key="external-person-b")
        with self.assertRaisesRegex(ValueError, "packet_id values must be unique"):
            self.evaluate([first, second])

    def test_source_native_boolean_forms_are_preserved(self):
        result = self.evaluate(
            [
                self.packet(
                    "native",
                    identity_grounded="ESTABLISHED",
                    social_context="OBSERVED",
                )
            ]
        )
        packet = result["source_manifest"][0]
        self.assertTrue(packet["identity_grounded"])
        self.assertTrue(packet["social_context_observed"])
        self.assertEqual(
            packet["identity_grounded_source_native"],
            "ESTABLISHED",
        )
        self.assertEqual(
            packet["social_context_observed_source_native"],
            "OBSERVED",
        )
        self.assertTrue(result["verification"]["ok"])

    def test_equivalent_request_deduplicates_after_verification(self):
        packets = [self.packet("dedupe")]
        first = self.evaluate(packets)
        second = self.evaluate(packets)
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_source_creates_new_receipt(self):
        first = self.evaluate([self.packet("source-change")])
        second = self.evaluate(
            [
                self.packet(
                    "source-change",
                    source_ref="master-wall-eod:source-change:corrected",
                )
            ]
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.engine.verify_evaluation(second["evaluation_id"])["ok"]
        )

    def test_later_packet_set_creates_new_receipt_and_preserves_prior(self):
        first_packet = self.packet("history-a", identity_key="external-a")
        first = self.evaluate([first_packet])
        second_packet = self.packet("history-b", identity_key="external-b")
        second = self.evaluate([first_packet, second_packet])
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["packet_count"], 1)
        self.assertEqual(second["packet_count"], 2)
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )

    def test_current_and_historical_horizons_are_separate(self):
        packets = [self.packet("horizon")]
        current = self.evaluate(packets, horizon_kind="CURRENT")
        historical = self.evaluate(packets, horizon_kind="HISTORICAL")
        self.assertNotEqual(current["evaluation_id"], historical["evaluation_id"])
        self.assertFalse(
            historical["metadata"]["historical_signal_can_self_promote_current"]
        )

    def test_tamper_detection_blocks_deduplicated_readback(self):
        packets = [self.packet("tamper")]
        first = self.evaluate(packets)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE external_social_circle_integration_evaluations
                SET established_packet_count=9
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("established_packet_count_mismatch", verification["errors"])
        self.assertIn("source_manifest_sha256_mismatch", verification["errors"])
        with self.assertRaisesRegex(
            RuntimeError,
            "readback verification failed",
        ):
            self.evaluate(packets)

    def test_evaluation_does_not_mutate_relational_state(self):
        before = self.store.state(self.relation_id)
        self.evaluate()
        after = self.store.state(self.relation_id)
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])

    def test_third_party_and_reciprocity_firewalls_are_explicit(self):
        metadata = self.evaluate()["metadata"]
        self.assertEqual(metadata["source_rules"], SOURCE_RULES)
        self.assertFalse(metadata["third_party_is_telemetry_device"])
        self.assertFalse(metadata["third_party_hidden_state_inferred"])
        self.assertFalse(metadata["receive_or_nonreject_implies_reciprocity"])
        self.assertEqual(metadata["authority_laws"], AUTHORITY_LAWS)

    def test_romance_title_numeric_selection_enactment_consent_firewalls_are_explicit(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["integration_signal_inflates_romance_automatically"])
        self.assertFalse(metadata["integration_signal_is_partner_title"])
        self.assertFalse(metadata["integration_signal_is_numeric_wall_delta"])
        self.assertFalse(metadata["integration_signal_moves_r_or_s_automatically"])
        self.assertFalse(metadata["integration_signal_is_behavioral_selection"])
        self.assertFalse(metadata["integration_signal_is_formal_selection"])
        self.assertFalse(metadata["integration_signal_is_enactment"])
        self.assertFalse(metadata["integration_signal_is_consent"])
        self.assertFalse(metadata["evaluation_mutates_r_wall"])
        self.assertFalse(metadata["evaluation_mutates_s_wall"])
        self.assertFalse(metadata["evaluation_mutates_formal_selection"])
        self.assertFalse(metadata["evaluation_mutates_enactment"])
        self.assertFalse(metadata["evaluation_mutates_gate_state"])
        self.assertFalse(metadata["evaluation_mutates_consent"])
        self.assertFalse(metadata["evaluation_mutates_calibration"])

    def test_cap_147_scope_remains_separate(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(
            metadata["cap_147_formal_selection_hold_implemented_here"]
        )

    def test_list_filters_and_required_identity_validation(self):
        current = self.evaluate(
            [self.packet("list-current", identity_key="external-current")]
        )
        historical = self.evaluate(
            [self.packet("list-historical", identity_key="external-historical")],
            horizon_kind="HISTORICAL",
        )
        current_rows = self.engine.list_evaluations(
            self.relation_id,
            horizon_kind="CURRENT",
            identity_key="external-current",
        )
        historical_rows = self.engine.list_evaluations(
            self.relation_id,
            horizon_kind="HISTORICAL",
            identity_key="external-historical",
        )
        self.assertEqual(
            [row["evaluation_id"] for row in current_rows],
            [current["evaluation_id"]],
        )
        self.assertEqual(
            [row["evaluation_id"] for row in historical_rows],
            [historical["evaluation_id"]],
        )
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                horizon_kind="CURRENT",
                social_context_packets=[],
            )
        with self.assertRaisesRegex(ValueError, "CURRENT or HISTORICAL"):
            self.evaluate(horizon_kind="FUTURE")


if __name__ == "__main__":
    unittest.main()
