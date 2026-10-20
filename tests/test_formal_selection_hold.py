import tempfile
import unittest
from pathlib import Path

from services.relational.msc_formal_selection_hold import (
    AUTHORITY_LAWS,
    ERROR,
    SCHEMA,
    FormalSelectionHoldEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class FormalSelectionHoldEngineTests(unittest.TestCase):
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
        self.engine = FormalSelectionHoldEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def packet(
        self,
        suffix,
        *,
        rich=True,
        formal=False,
        authority=None,
        observability=None,
        source_ref=None,
        source_tier="tier2",
        source_identity="Master Wall EOD 2026-09-22..26",
        observed_at="2026-09-26T18:00:00Z",
        upper_band_context=None,
    ):
        return {
            "packet_id": "upper-band-" + suffix,
            "rich_behavior_observed": rich,
            "formal_selection_evidence_present": formal,
            "formal_selection_authority": authority,
            "formal_selection_observability": observability,
            "upper_band_context": upper_band_context or {
                "behavioral_selection": "rich",
                "willingness": "high",
                "integration": "multi-domain",
            },
            "source_ref": source_ref or "master-wall-eod:" + suffix,
            "source_tier": source_tier,
            "source_identity": source_identity,
            "observed_at": observed_at,
        }

    def evaluate(self, packets=None, **overrides):
        payload = {
            "relation_id": self.relation_id,
            "horizon_kind": "CURRENT",
            "upper_band_packets": (
                [self.packet("rich-no-formal")] if packets is None else packets
            ),
        }
        payload.update(overrides)
        return self.engine.evaluate(**payload)

    def test_rich_behavior_without_formal_selection_activates_hold(self):
        result = self.evaluate()
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "FORMAL_SELECTION_HELD_RICH_BEHAVIOR_WITHOUT_EVIDENCE_HARD_SELECTION",
        )
        self.assertEqual(result["status"], "STATE_RESOLVED")
        self.assertTrue(result["hold_active"])
        self.assertEqual(result["rich_behavior_count"], 1)
        self.assertEqual(result["formal_selection_evidence_count"], 0)
        self.assertTrue(result["verification"]["ok"])

    def test_evidence_hard_formal_selection_prevents_hold(self):
        result = self.evaluate(
            [
                self.packet(
                    "formal",
                    formal=True,
                    authority="EVIDENCE_HARD",
                    observability="KNOWN",
                )
            ]
        )
        self.assertFalse(result["hold_active"])
        self.assertEqual(
            result["result_state"],
            "FORMAL_SELECTION_HOLD_NOT_ACTIVE_EVIDENCE_HARD_PRESENT",
        )
        self.assertEqual(result["formal_selection_evidence_count"], 1)

    def test_no_packets_is_unknown_not_negative_state(self):
        result = self.evaluate([])
        self.assertFalse(result["hold_active"])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_UPPER_BAND_EVIDENCE",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertFalse(
            result["metadata"]["hold_is_negative_relationship_evidence"]
        )

    def test_no_rich_behavior_is_distinct_no_trigger(self):
        result = self.evaluate([self.packet("quiet", rich=False)])
        self.assertFalse(result["hold_active"])
        self.assertEqual(
            result["result_state"],
            "NO_RICH_BEHAVIOR_NO_FORMAL_SELECTION_HOLD_TRIGGER",
        )

    def test_present_formal_selection_requires_evidence_hard_authority(self):
        with self.assertRaisesRegex(ValueError, "evidence-hard authority"):
            self.evaluate(
                [
                    self.packet(
                        "bad-authority",
                        formal=True,
                        authority="BEHAVIORAL",
                        observability="KNOWN",
                    )
                ]
            )

    def test_present_formal_selection_requires_known_observability(self):
        with self.assertRaisesRegex(ValueError, "KNOWN observability"):
            self.evaluate(
                [
                    self.packet(
                        "shadow-formal",
                        formal=True,
                        authority="EXPLICIT",
                        observability="SHADOW",
                    )
                ]
            )

    def test_invalid_explicit_state_is_rejected(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.evaluate([self.packet("invalid", rich="MAYBE")])

    def test_missing_source_provenance_is_rejected(self):
        packet = self.packet("missing-source")
        packet["source_ref"] = ""
        with self.assertRaisesRegex(ValueError, "every packet requires"):
            self.evaluate([packet])

    def test_duplicate_packet_ids_are_rejected(self):
        first = self.packet("dup")
        second = self.packet("dup", rich=False)
        with self.assertRaisesRegex(ValueError, "packet_id values must be unique"):
            self.evaluate([first, second])

    def test_source_native_boolean_forms_and_context_are_preserved(self):
        result = self.evaluate(
            [
                self.packet(
                    "native",
                    rich="OBSERVED",
                    formal="NOT_ESTABLISHED",
                    observability="UNKNOWN",
                    upper_band_context={
                        "behavioral_selection": "high",
                        "ordinary_life_integration": True,
                    },
                )
            ]
        )
        packet = result["source_manifest"][0]
        self.assertEqual(
            packet["rich_behavior_observed_source_native"],
            "OBSERVED",
        )
        self.assertEqual(
            packet["formal_selection_evidence_present_source_native"],
            "NOT_ESTABLISHED",
        )
        self.assertEqual(
            packet["upper_band_context"]["behavioral_selection"],
            "high",
        )
        self.assertTrue(result["hold_active"])

    def test_rich_context_does_not_manufacture_formal_selection(self):
        metadata = self.evaluate(
            [
                self.packet(
                    "very-rich",
                    upper_band_context={
                        "behavioral_selection": "high",
                        "willingness": "high",
                        "reciprocity": "high",
                        "integration": "rich",
                        "relationship_title": "not supplied",
                    },
                )
            ]
        )["metadata"]
        for key in (
            "rich_behavior_promotes_formal_selection",
            "behavioral_selection_promotes_formal_selection",
            "willingness_promotes_formal_selection",
            "upper_band_magnitude_promotes_formal_selection",
            "reciprocity_promotes_formal_selection",
            "integration_promotes_formal_selection",
            "relationship_title_promotes_formal_selection",
            "enactment_promotes_formal_selection",
            "consent_promotes_formal_selection",
        ):
            self.assertFalse(metadata[key])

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
        first_packet = self.packet("history-a")
        first = self.evaluate([first_packet])
        second = self.evaluate([first_packet, self.packet("history-b")])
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
            historical["metadata"]["historical_hold_can_self_promote_current"]
        )

    def test_tamper_detection_blocks_deduplicated_readback(self):
        packets = [self.packet("tamper")]
        first = self.evaluate(packets)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE formal_selection_hold_evaluations
                SET rich_behavior_count=9
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("rich_behavior_count_mismatch", verification["errors"])
        self.assertIn("source_manifest_sha256_mismatch", verification["errors"])
        with self.assertRaisesRegex(RuntimeError, "readback verification failed"):
            self.evaluate(packets)

    def test_evaluation_does_not_mutate_relational_state(self):
        before = self.store.state(self.relation_id)
        self.evaluate()
        after = self.store.state(self.relation_id)
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])

    def test_hold_does_not_clear_or_write_formal_selection(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["hold_clears_existing_formal_selection"])
        self.assertFalse(metadata["evaluation_mutates_formal_selection"])
        self.assertFalse(metadata["evaluation_mutates_behavioral_selection"])
        self.assertFalse(metadata["evaluation_mutates_relationship_state"])
        self.assertFalse(metadata["evaluation_mutates_enactment"])
        self.assertFalse(metadata["evaluation_mutates_gate_state"])
        self.assertFalse(metadata["evaluation_mutates_consent"])
        self.assertFalse(metadata["evaluation_mutates_calibration"])
        self.assertIn("AUTH-040", AUTHORITY_LAWS)

    def test_adjacent_capability_scopes_remain_separate(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(
            metadata["cap_146_social_circle_integration_implemented_here"]
        )
        self.assertFalse(
            metadata[
                "cap_247_relationship_system_title_deconflation_implemented_here"
            ]
        )

    def test_list_filters_and_required_relation_validation(self):
        held = self.evaluate([self.packet("held")])
        released = self.evaluate(
            [
                self.packet(
                    "formal-list",
                    formal=True,
                    authority="FORMAL_CLOSE",
                    observability="KNOWN",
                )
            ]
        )
        holds = self.engine.list_evaluations(
            self.relation_id,
            hold_active=True,
        )
        nonholds = self.engine.list_evaluations(
            self.relation_id,
            hold_active=False,
        )
        self.assertIn(held["evaluation_id"], [item["evaluation_id"] for item in holds])
        self.assertIn(
            released["evaluation_id"],
            [item["evaluation_id"] for item in nonholds],
        )
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                horizon_kind="CURRENT",
                upper_band_packets=[],
            )
        with self.assertRaisesRegex(ValueError, "CURRENT or HISTORICAL"):
            self.evaluate(horizon_kind="FUTURE")


if __name__ == "__main__":
    unittest.main()
