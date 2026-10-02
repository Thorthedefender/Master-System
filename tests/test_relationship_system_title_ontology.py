import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relationship_system_title_ontology import (
    AUTHORITY_LAWS,
    ERROR,
    SCHEMA,
    SOURCE_RULES,
    RelationshipSystemTitleOntologyEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class RelationshipSystemTitleOntologyEngineTests(unittest.TestCase):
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
        self.engine = RelationshipSystemTitleOntologyEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def packet(
        self,
        suffix,
        *,
        system="CONTINUING",
        title="UNESTABLISHED",
        title_value=None,
        formal_configuration=None,
        observed_at="2026-09-13T18:00:00-05:00",
        source_ref=None,
    ):
        return {
            "packet_id": "relationship-status-" + suffix,
            "relationship_system_state": system,
            "relationship_title_state": title,
            "relationship_title_value": title_value,
            "formal_configuration": formal_configuration or {},
            "source_ref": source_ref or "daily-growth-tracker:" + suffix,
            "source_tier": "tier2",
            "source_identity": "Daily Growth Tracker 2026-09-13",
            "observed_at": observed_at,
        }

    def evaluate(self, packets=None, **overrides):
        payload = {
            "relation_id": self.relation_id,
            "horizon_kind": "CURRENT",
            "relationship_status_packets": (
                [self.packet("default")] if packets is None else packets
            ),
        }
        payload.update(overrides)
        return self.engine.evaluate(**payload)

    def test_container_can_continue_without_formal_title(self):
        result = self.evaluate()
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["relationship_system_state"], "CONTINUING")
        self.assertEqual(result["relationship_title_state"], "UNESTABLISHED")
        self.assertEqual(
            result["result_state"],
            "RELATIONSHIP_SYSTEM_TITLE_DECONFLATED",
        )
        self.assertEqual(result["status"], "ONTOLOGY_RESOLVED")
        self.assertFalse(result["contradiction_present"])
        self.assertTrue(result["verification"]["ok"])

    def test_container_and_title_can_both_be_established_without_collapsing_axes(self):
        result = self.evaluate(
            [
                self.packet(
                    "both",
                    system="ESTABLISHED",
                    title="ESTABLISHED",
                    title_value="PARTNER",
                    formal_configuration={"formal_selection": "ESTABLISHED"},
                )
            ]
        )
        self.assertEqual(result["relationship_system_state"], "ESTABLISHED")
        self.assertEqual(result["relationship_title_state"], "ESTABLISHED")
        self.assertEqual(result["relationship_title_value"], "PARTNER")
        self.assertEqual(
            result["formal_configuration"]["formal_selection"],
            "ESTABLISHED",
        )
        self.assertEqual(
            result["result_state"],
            "RELATIONSHIP_SYSTEM_TITLE_DECONFLATED",
        )

    def test_title_absence_does_not_make_system_absent(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["title_absence_means_relationship_system_absence"])
        self.assertFalse(metadata["relationship_system_state_is_relationship_title"])
        self.assertFalse(metadata["relationship_title_state_is_relationship_system"])

    def test_system_presence_does_not_create_title(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["relationship_system_presence_creates_title"])

    def test_title_does_not_create_system(self):
        result = self.evaluate(
            [
                self.packet(
                    "title-only-unknown-system",
                    system="UNKNOWN",
                    title="ESTABLISHED",
                    title_value="PARTNER",
                )
            ]
        )
        self.assertEqual(result["relationship_system_state"], "UNKNOWN")
        self.assertEqual(result["relationship_title_state"], "ESTABLISHED")
        self.assertEqual(
            result["result_state"],
            "RELATIONSHIP_SYSTEM_TITLE_PARTIAL_UNKNOWN",
        )
        self.assertFalse(result["metadata"]["formal_title_creates_relationship_system"])

    def test_explicit_title_with_explicit_no_system_preserves_contradiction(self):
        result = self.evaluate(
            [
                self.packet(
                    "contradiction",
                    system="NOT_ESTABLISHED",
                    title="ESTABLISHED",
                    title_value="PARTNER",
                )
            ]
        )
        self.assertTrue(result["contradiction_present"])
        self.assertEqual(
            result["result_state"],
            "RELATIONSHIP_SYSTEM_TITLE_CONTRADICTION_PRESERVED",
        )
        self.assertEqual(result["status"], "CONTRADICTION_PRESERVED")
        self.assertTrue(
            result["metadata"]["contradiction_is_preserved_not_auto_repaired"]
        )

    def test_unknown_axis_stays_partial_unknown(self):
        result = self.evaluate(
            [self.packet("unknown-title", title="UNKNOWN")]
        )
        self.assertEqual(
            result["result_state"],
            "RELATIONSHIP_SYSTEM_TITLE_PARTIAL_UNKNOWN",
        )
        self.assertEqual(result["status"], "UNKNOWN_PARTIAL_DATA")

    def test_empty_packets_is_unknown_no_data(self):
        result = self.evaluate([])
        self.assertIsNone(result["relationship_system_state"])
        self.assertIsNone(result["relationship_title_state"])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_RELATIONSHIP_STATUS_PACKET",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")

    def test_relationship_default_container_and_formal_language_rules_are_explicit(self):
        metadata = self.evaluate()["metadata"]
        self.assertEqual(metadata["source_rules"], list(SOURCE_RULES))
        self.assertTrue(
            metadata[
                "relationship_defaults_to_container_unless_formal_status_context_says_otherwise"
            ]
        )
        self.assertTrue(metadata["formal_title_language_requires_supporting_evidence"])
        self.assertTrue(
            metadata["correction_lineage_relationship_not_title_persists"]
        )
        self.assertTrue(
            metadata["partner_shaped_behavior_can_exist_while_formal_status_unselected"]
        )

    def test_title_does_not_create_selection_enactment_or_consent(self):
        metadata = self.evaluate(
            [
                self.packet(
                    "title-firewall",
                    title="ESTABLISHED",
                    title_value="PARTNER",
                )
            ]
        )["metadata"]
        self.assertFalse(metadata["title_creates_formal_selection"])
        self.assertFalse(metadata["title_creates_enactment"])
        self.assertFalse(metadata["title_creates_consent"])
        self.assertFalse(metadata["behavioral_selection_creates_title"])
        self.assertFalse(metadata["formal_selection_creates_title"])
        self.assertFalse(metadata["relationship_enactment_creates_title"])

    def test_evaluation_does_not_mutate_relational_state(self):
        before = self.store.state(self.relation_id)
        self.evaluate()
        after = self.store.state(self.relation_id)
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])

    def test_mutation_firewalls_are_explicit(self):
        metadata = self.evaluate()["metadata"]
        for key in (
            "evaluation_mutates_source_evidence",
            "evaluation_mutates_relationship_state",
            "evaluation_mutates_relationship_title",
            "evaluation_mutates_behavioral_selection",
            "evaluation_mutates_formal_selection",
            "evaluation_mutates_enactment",
            "evaluation_mutates_gate_state",
            "evaluation_mutates_consent",
            "evaluation_mutates_calibration",
        ):
            self.assertFalse(metadata[key])
        self.assertIn("AUTH-036", AUTHORITY_LAWS)

    def test_latest_packet_by_observation_time_wins(self):
        earlier = self.packet(
            "earlier",
            system="CONTINUING",
            title="UNESTABLISHED",
            observed_at="2026-09-13T10:00:00-05:00",
        )
        later = self.packet(
            "later",
            system="CONTINUING",
            title="ESTABLISHED",
            title_value="PARTNER",
            observed_at="2026-09-13T20:00:00-05:00",
        )
        result = self.evaluate([later, earlier])
        self.assertEqual(result["selected_packet_id"], later["packet_id"])
        self.assertEqual(result["relationship_title_state"], "ESTABLISHED")

    def test_source_native_state_aliases_are_preserved(self):
        result = self.evaluate(
            [
                self.packet(
                    "aliases",
                    system="ACTIVE",
                    title="NO_TITLE",
                )
            ]
        )
        packet = result["source_manifest"][0]
        self.assertEqual(packet["relationship_system_state"], "CONTINUING")
        self.assertEqual(
            packet["relationship_system_state_source_native"],
            "ACTIVE",
        )
        self.assertEqual(packet["relationship_title_state"], "UNESTABLISHED")
        self.assertEqual(
            packet["relationship_title_state_source_native"],
            "NO_TITLE",
        )

    def test_invalid_system_state_rejects(self):
        with self.assertRaisesRegex(ValueError, "relationship_system_state"):
            self.evaluate([self.packet("bad-system", system="ROMANTIC")])

    def test_invalid_title_state_rejects(self):
        with self.assertRaisesRegex(ValueError, "relationship_title_state"):
            self.evaluate([self.packet("bad-title", title="MAYBE")])

    def test_missing_or_naive_timestamp_rejects(self):
        packet = self.packet("missing-time")
        packet["observed_at"] = ""
        with self.assertRaisesRegex(ValueError, "observed_at is required"):
            self.evaluate([packet])
        packet = self.packet("naive-time", observed_at="2026-09-13T18:00:00")
        with self.assertRaisesRegex(ValueError, "include timezone"):
            self.evaluate([packet])

    def test_duplicate_packet_ids_reject(self):
        first = self.packet("dup")
        second = self.packet("dup", title="ESTABLISHED")
        with self.assertRaisesRegex(ValueError, "packet_id values must be unique"):
            self.evaluate([first, second])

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
                    source_ref="daily-growth-tracker:source-change:corrected",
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

    def test_current_and_historical_horizons_are_separate(self):
        packets = [self.packet("horizon")]
        current = self.evaluate(packets, horizon_kind="CURRENT")
        historical = self.evaluate(packets, horizon_kind="HISTORICAL")
        self.assertNotEqual(current["evaluation_id"], historical["evaluation_id"])
        self.assertFalse(
            historical["metadata"]["historical_state_can_self_promote_current"]
        )

    def test_tamper_detection_blocks_deduplicated_readback(self):
        packets = [self.packet("tamper")]
        first = self.evaluate(packets)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relationship_system_title_evaluations
                SET relationship_title_state='ESTABLISHED'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("relationship_title_state_mismatch", verification["errors"])
        self.assertIn("source_manifest_sha256_mismatch", verification["errors"])
        with self.assertRaisesRegex(RuntimeError, "readback verification failed"):
            self.evaluate(packets)

    def test_adjacent_capabilities_remain_separate(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["cap_147_formal_selection_hold_implemented_here"])
        self.assertFalse(
            metadata["cap_257_boundary_respect_continuity_implemented_here"]
        )

    def test_list_filters_and_required_relation_validation(self):
        current = self.evaluate([self.packet("current")])
        historical = self.evaluate(
            [self.packet("historical")],
            horizon_kind="HISTORICAL",
        )
        current_items = self.engine.list_evaluations(
            self.relation_id,
            horizon_kind="CURRENT",
            relationship_system_state="CONTINUING",
            relationship_title_state="UNESTABLISHED",
        )
        self.assertIn(
            current["evaluation_id"],
            [item["evaluation_id"] for item in current_items],
        )
        self.assertNotIn(
            historical["evaluation_id"],
            [item["evaluation_id"] for item in current_items],
        )
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                horizon_kind="CURRENT",
                relationship_status_packets=[],
            )
        with self.assertRaisesRegex(ValueError, "CURRENT or HISTORICAL"):
            self.evaluate(horizon_kind="FUTURE")


if __name__ == "__main__":
    unittest.main()
