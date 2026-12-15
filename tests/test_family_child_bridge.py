import tempfile
import unittest
from pathlib import Path

from services.relational.msc_family_child_bridge import (
    AUTHORITY_LAWS,
    ERROR,
    REFERENCE_KINDS,
    SCHEMA,
    SOURCE_RULES,
    FamilyChildBridgeEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class FamilyChildBridgeEngineTests(unittest.TestCase):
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
        self.engine = FamilyChildBridgeEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def packet(
        self,
        suffix: str,
        *,
        reference_kind="family",
        reference_key="family-thread",
        targeted=True,
        continuity=True,
        source_ref=None,
        source_tier="tier2",
        source_identity="Master Wall EOD 2026-09-23",
        observed_at="2026-09-23T18:00:00Z",
    ):
        return {
            "packet_id": "family-child-" + suffix,
            "reference_kind": reference_kind,
            "reference_key": reference_key,
            "targeted_response_observed": targeted,
            "continuity_observed": continuity,
            "source_ref": source_ref or "master-wall-eod:" + suffix,
            "source_tier": source_tier,
            "source_identity": source_identity,
            "observed_at": observed_at,
        }

    def evaluate(self, packets=None, **overrides):
        payload = {
            "relation_id": self.relation_id,
            "horizon_kind": "CURRENT",
            "bridge_packets": packets or [self.packet("family")],
        }
        payload.update(overrides)
        return self.engine.evaluate(**payload)

    def test_targeted_family_response_with_continuity_is_bridge_evidence(self):
        result = self.evaluate()
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "FAMILY_CHILD_TARGETED_CONTINUITY_BRIDGE_EVIDENCE",
        )
        self.assertEqual(result["status"], "STATE_RESOLVED")
        self.assertTrue(result["bridge_evidence_eligible"])
        self.assertEqual(result["targeted_response_count"], 1)
        self.assertEqual(result["continuity_count"], 1)
        self.assertEqual(result["bridge_packet_count"], 1)
        self.assertTrue(result["verification"]["ok"])

    def test_targeted_child_response_with_continuity_is_bridge_evidence(self):
        result = self.evaluate(
            [
                self.packet(
                    "child",
                    reference_kind="child",
                    reference_key="child-thread",
                )
            ]
        )
        self.assertTrue(result["bridge_evidence_eligible"])
        self.assertEqual(result["reference_kinds"], ["child"])

    def test_targeted_response_without_continuity_is_not_bridge_credit(self):
        result = self.evaluate(
            [self.packet("targeted-only", targeted=True, continuity=False)]
        )
        self.assertEqual(
            result["result_state"],
            "FAMILY_CHILD_TARGETED_RESPONSE_WITHOUT_CONTINUITY",
        )
        self.assertFalse(result["bridge_evidence_eligible"])
        self.assertEqual(result["targeted_response_count"], 1)
        self.assertEqual(result["continuity_count"], 0)
        self.assertEqual(result["bridge_packet_count"], 0)

    def test_continuity_without_targeted_response_is_not_bridge_credit(self):
        result = self.evaluate(
            [self.packet("continuity-only", targeted=False, continuity=True)]
        )
        self.assertEqual(
            result["result_state"],
            "FAMILY_CHILD_CONTINUITY_WITHOUT_TARGETED_RESPONSE",
        )
        self.assertFalse(result["bridge_evidence_eligible"])
        self.assertEqual(result["targeted_response_count"], 0)
        self.assertEqual(result["continuity_count"], 1)

    def test_no_targeted_response_or_continuity_is_no_bridge_signal(self):
        result = self.evaluate(
            [self.packet("none", targeted=False, continuity=False)]
        )
        self.assertEqual(
            result["result_state"],
            "FAMILY_CHILD_REFERENCE_NO_BRIDGE_SIGNAL",
        )
        self.assertFalse(result["bridge_evidence_eligible"])
        self.assertFalse(
            result["metadata"][
                "missing_targeted_response_is_negative_relationship_evidence"
            ]
        )
        self.assertFalse(
            result["metadata"][
                "missing_continuity_is_negative_relationship_evidence"
            ]
        )

    def test_family_and_child_reference_kinds_are_both_supported(self):
        result = self.evaluate(
            [
                self.packet("family-kind", reference_kind="family"),
                self.packet(
                    "child-kind",
                    reference_kind="child",
                    reference_key="child-thread",
                ),
            ]
        )
        self.assertEqual(result["reference_kinds"], ["child", "family"])
        self.assertEqual(set(result["reference_kinds"]), REFERENCE_KINDS)

    def test_unsupported_reference_kind_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "family or child"):
            self.evaluate(
                [self.packet("friend", reference_kind="friend")]
            )

    def test_missing_packet_provenance_is_rejected(self):
        packet = self.packet("missing-provenance")
        packet["source_identity"] = ""
        with self.assertRaisesRegex(ValueError, "each packet requires"):
            self.evaluate([packet])

    def test_invalid_targeted_response_state_is_rejected(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.evaluate(
                [self.packet("invalid-targeted", targeted="MAYBE")]
            )

    def test_invalid_continuity_state_is_rejected(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.evaluate(
                [self.packet("invalid-continuity", continuity="MAYBE")]
            )

    def test_empty_packet_array_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "non-empty array"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                horizon_kind="CURRENT",
                bridge_packets=[],
            )

    def test_duplicate_packet_ids_are_rejected(self):
        first = self.packet("duplicate", reference_kind="family")
        second = self.packet(
            "duplicate",
            reference_kind="child",
            reference_key="child-thread",
        )
        with self.assertRaisesRegex(ValueError, "packet_id values must be unique"):
            self.evaluate([first, second])

    def test_explicit_boolean_forms_normalize_and_preserve_source_native(self):
        result = self.evaluate(
            [
                self.packet(
                    "native",
                    targeted="YES",
                    continuity="CONTINUING",
                )
            ]
        )
        packet = result["source_manifest"][0]
        self.assertTrue(packet["targeted_response_observed"])
        self.assertTrue(packet["continuity_observed"])
        self.assertEqual(
            packet["targeted_response_observed_source_native"],
            "YES",
        )
        self.assertEqual(
            packet["continuity_observed_source_native"],
            "CONTINUING",
        )

    def test_equivalent_evaluation_deduplicates_after_verification(self):
        packets = [self.packet("dedupe")]
        first = self.evaluate(packets)
        second = self.evaluate(packets)
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["verification"]["ok"])

    def test_changed_source_creates_new_receipt(self):
        first = self.evaluate([self.packet("source-change")])
        changed = self.packet(
            "source-change",
            source_ref="master-wall-eod:source-change:corrected",
        )
        second = self.evaluate([changed])
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.engine.verify_evaluation(second["evaluation_id"])["ok"]
        )

    def test_later_packet_set_creates_new_receipt_and_preserves_old(self):
        first_packet = self.packet("history-a", reference_kind="family")
        first = self.evaluate([first_packet])
        second_packet = self.packet(
            "history-b",
            reference_kind="child",
            reference_key="child-thread",
        )
        second = self.evaluate([first_packet, second_packet])
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["packet_count"], 1)
        self.assertEqual(second["packet_count"], 2)
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.engine.verify_evaluation(second["evaluation_id"])["ok"]
        )

    def test_current_and_historical_horizons_are_separate(self):
        packets = [self.packet("horizon")]
        current = self.evaluate(packets, horizon_kind="CURRENT")
        historical = self.evaluate(packets, horizon_kind="HISTORICAL")
        self.assertNotEqual(current["evaluation_id"], historical["evaluation_id"])
        self.assertEqual(current["horizon_kind"], "CURRENT")
        self.assertEqual(historical["horizon_kind"], "HISTORICAL")
        self.assertFalse(
            historical["metadata"]["historical_signal_can_self_promote_current"]
        )

    def test_tamper_detection_blocks_deduplicated_readback(self):
        packets = [self.packet("tamper")]
        first = self.evaluate(packets)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE family_child_bridge_evaluations
                SET bridge_packet_count=9
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("bridge_packet_count_mismatch", verification["errors"])
        self.assertIn("source_manifest_sha256_mismatch", verification["errors"])
        with self.assertRaisesRegex(
            RuntimeError,
            "existing evaluation readback verification failed",
        ):
            self.evaluate(packets)

    def test_evaluation_does_not_mutate_relational_state(self):
        before = self.store.state(self.relation_id)
        self.evaluate(
            [
                self.packet("family-mutation", reference_kind="family"),
                self.packet(
                    "child-mutation",
                    reference_kind="child",
                    reference_key="child-thread",
                ),
            ]
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])

    def test_third_party_romance_title_and_parental_role_firewalls_are_explicit(self):
        metadata = self.evaluate()["metadata"]
        self.assertEqual(metadata["source_rules"], SOURCE_RULES)
        self.assertFalse(metadata["third_party_is_telemetry_device"])
        self.assertFalse(metadata["third_party_hidden_state_inferred"])
        self.assertFalse(metadata["bridge_signal_inflates_romance_automatically"])
        self.assertFalse(metadata["bridge_signal_is_partner_title"])
        self.assertFalse(metadata["bridge_signal_is_parental_or_coparenting_role"])
        self.assertEqual(metadata["authority_laws"], AUTHORITY_LAWS)

    def test_numeric_selection_enactment_consent_and_calibration_firewalls_are_explicit(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["bridge_signal_is_numeric_wall_delta"])
        self.assertFalse(metadata["bridge_signal_moves_r_or_s_automatically"])
        self.assertFalse(metadata["bridge_signal_is_behavioral_selection"])
        self.assertFalse(metadata["bridge_signal_is_formal_selection"])
        self.assertFalse(metadata["bridge_signal_is_enactment"])
        self.assertFalse(metadata["bridge_signal_is_consent"])
        self.assertFalse(metadata["evaluation_mutates_r_wall"])
        self.assertFalse(metadata["evaluation_mutates_s_wall"])
        self.assertFalse(metadata["evaluation_mutates_formal_selection"])
        self.assertFalse(metadata["evaluation_mutates_enactment"])
        self.assertFalse(metadata["evaluation_mutates_gate_state"])
        self.assertFalse(metadata["evaluation_mutates_consent"])
        self.assertFalse(metadata["evaluation_mutates_calibration"])

    def test_future_topic_lane_and_social_circle_scopes_remain_separate(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["cap_143_topic_lane_state_implemented_here"])
        self.assertFalse(
            metadata["cap_146_external_social_circle_integration_implemented_here"]
        )

    def test_list_filters_and_required_identity_validation(self):
        family = self.evaluate(
            [self.packet("list-family", reference_kind="family")]
        )
        child = self.evaluate(
            [
                self.packet(
                    "list-child",
                    reference_kind="child",
                    reference_key="child-thread",
                )
            ],
            horizon_kind="HISTORICAL",
        )
        current_family = self.engine.list_evaluations(
            self.relation_id,
            horizon_kind="CURRENT",
            reference_kind="family",
        )
        historical_child = self.engine.list_evaluations(
            self.relation_id,
            horizon_kind="HISTORICAL",
            reference_kind="child",
        )
        self.assertEqual(
            [row["evaluation_id"] for row in current_family],
            [family["evaluation_id"]],
        )
        self.assertEqual(
            [row["evaluation_id"] for row in historical_child],
            [child["evaluation_id"]],
        )
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                horizon_kind="CURRENT",
                bridge_packets=[self.packet("bad-relation")],
            )
        with self.assertRaisesRegex(ValueError, "CURRENT or HISTORICAL"):
            self.evaluate(horizon_kind="FUTURE")


if __name__ == "__main__":
    unittest.main()
