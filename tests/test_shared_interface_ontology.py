import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_shared_interface_ontology import (
    AUTHORITY_LAWS,
    ERROR,
    ONTOLOGY_KEY,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
    SharedInterfaceOntologyEngine,
)


class SharedInterfaceOntologyEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        self.relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-els",
            label="Learning Thor",
        )
        self.relation_id = self.relation["relation_id"]
        self.engine = SharedInterfaceOntologyEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def event(
        self,
        suffix: str,
        *,
        relation_id: str | None = None,
        source_tier: str = "tier1",
        runtime_eligible: bool = True,
        governed: bool = True,
        scope: str = "shared_dyad",
        summary: str = "governed evidence of shared connection/interface traffic",
    ):
        return self.store.record_event(
            relation_id=relation_id or self.relation_id,
            source_kind="telegram",
            source_ref="c-te:" + suffix,
            source_revision_id="rev-1",
            evidence_unit_id="c-te-unit:" + suffix,
            event_time="2026-09-13T10:40:00-05:00",
            available_to_engine_at="2026-09-13T10:41:00-05:00",
            source_tier=source_tier,
            modality="message",
            summary=summary,
            runtime_eligible=runtime_eligible,
            channel="direct_dm",
            metadata={
                "c_interface_evidence": governed,
                "c_interface_scope": scope,
                "source_ontology": "Sept13-C_TE",
            },
        )

    def test_missing_c_evidence_is_unknown_and_does_not_mutate_state(self):
        before = self.store.state(self.relation_id)
        result = self.engine.evaluate(relation_id=self.relation_id)
        after = self.store.state(self.relation_id)

        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["ontology_key"], ONTOLOGY_KEY)
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_C_INTERFACE_EVIDENCE",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(result["evidence_count"], 0)
        self.assertEqual(result["evidence_event_ids"], [])
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertEqual(before["snapshots"], after["snapshots"])

    def test_governed_evidence_resolves_c_te_shared_interface_ontology(self):
        event = self.event("one")
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            evidence_event_ids=[event["event_id"]],
        )

        self.assertEqual(
            result["result_state"],
            "C_TE_SHARED_INTERFACE_ONTOLOGY_RESOLVED",
        )
        self.assertEqual(result["status"], "ONTOLOGY_RESOLVED")
        self.assertEqual(result["evidence_count"], 1)
        self.assertEqual(result["evidence_event_ids"], [event["event_id"]])
        topology = result["topology"]
        self.assertEqual(
            topology["shared_interface"]["working_topology"],
            "F_E <-> C_TE <-> F_T",
        )
        self.assertEqual(
            topology["shared_interface"]["semantic_role"],
            "fiber/interface/transport",
        )
        self.assertTrue(
            topology["relationship_system"][
                "partner_configuration_is_separate"
            ]
        )
        self.assertFalse(
            topology["relationship_system"][
                "legacy_rel_off_means_relationship_absent"
            ]
        )
        self.assertTrue(
            topology["semantic_rules"][
                "interface_continuity_can_coexist_with_service_contraction"
            ]
        )
        self.assertFalse(
            topology["semantic_rules"][
                "behaviorally_constituted_state_requires_ceremonial_label"
            ]
        )
        self.assertTrue(
            topology["semantic_rules"][
                "selection_or_enactment_requirements_remain_when_constitutive"
            ]
        )
        self.assertTrue(result["verification"]["ok"])

    def test_authority_separation_preserves_c_state_calibration_and_selection(self):
        event = self.event("authority")
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            evidence_event_ids=[event["event_id"]],
        )
        metadata = result["metadata"]

        self.assertEqual(metadata["primary_authority_law"], PRIMARY_AUTHORITY_LAW)
        self.assertEqual(metadata["authority_laws"], list(AUTHORITY_LAWS))
        self.assertTrue(metadata["c_te_is_shared_interface_not_first_depth_node"])
        self.assertTrue(metadata["relationship_system_is_whole_container"])
        self.assertFalse(metadata["formal_title_is_relationship_existence_switch"])
        self.assertFalse(metadata["receive_or_nonreject_is_same_code_reciprocity"])
        self.assertFalse(metadata["behavioral_selection_is_formal_selection"])
        self.assertFalse(metadata["selection_is_enactment"])
        self.assertFalse(metadata["evaluation_mutates_c_coordinate"])
        self.assertFalse(metadata["evaluation_mutates_relationship_state"])
        self.assertFalse(metadata["evaluation_mutates_formal_selection"])
        self.assertFalse(metadata["evaluation_mutates_enactment"])
        self.assertFalse(metadata["numeric_c_magnitude_owned_here"])
        self.assertFalse(
            metadata["transaction_124_c_shared_interface_state_implemented_here"]
        )

    def test_source_tier_and_historical_lane_are_frozen_without_promotion(self):
        historical = self.event(
            "historical",
            source_tier="tier2",
            runtime_eligible=False,
        )
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            evidence_event_ids=[historical["event_id"]],
        )
        frozen = result["evidence_manifest"][0]

        self.assertEqual(frozen["source_tier"], "tier2")
        self.assertFalse(frozen["runtime_eligible"])
        self.assertFalse(result["metadata"]["derived_output_can_upgrade_source_tier"])
        self.assertFalse(
            result["metadata"]["historical_evidence_can_become_current_event"]
        )
        self.assertFalse(
            result["metadata"]["old_snapshot_reinterpreted_under_new_ontology"]
        )

    def test_ungoverned_or_wrong_scope_event_is_ignored_and_selection_fails(self):
        ungoverned = self.event("ungoverned", governed=False)
        wrong_scope = self.event("wrong-scope", scope="actor_only")
        result = self.engine.evaluate(relation_id=self.relation_id)
        self.assertEqual(result["evidence_count"], 0)

        for item in (ungoverned, wrong_scope):
            with self.assertRaisesRegex(
                ValueError,
                "not governed C_TE shared-interface evidence",
            ):
                self.engine.evaluate(
                    relation_id=self.relation_id,
                    evidence_event_ids=[item["event_id"]],
                )

    def test_explicit_selection_cannot_cross_relation(self):
        other = self.store.create_relation(
            person_a_id="person-a",
            person_b_id="person-b",
            label="Other",
        )
        foreign = self.event(
            "foreign",
            relation_id=other["relation_id"],
        )
        with self.assertRaisesRegex(ValueError, "another relation"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                evidence_event_ids=[foreign["event_id"]],
            )

    def test_equivalent_evaluation_deduplicates_after_verification(self):
        event = self.event("dedupe")
        kwargs = {
            "relation_id": self.relation_id,
            "evidence_event_ids": [event["event_id"]],
        }
        first = self.engine.evaluate(**kwargs)
        second = self.engine.evaluate(**kwargs)

        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["verification"]["ok"])

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        event = self.event("tamper")
        kwargs = {
            "relation_id": self.relation_id,
            "evidence_event_ids": [event["event_id"]],
        }
        first = self.engine.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE shared_interface_ontology_evaluations
                SET evidence_count=9
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("evidence_count_mismatch", verification["errors"])
        self.assertIn(
            "source_manifest_sha256_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing evaluation readback verification failed",
        ):
            self.engine.evaluate(**kwargs)

    def test_later_c_evidence_creates_new_receipt_and_preserves_old(self):
        first_event = self.event("history-a")
        first = self.engine.evaluate(
            relation_id=self.relation_id,
        )
        self.assertEqual(first["evidence_count"], 1)
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )

        second_event = self.event(
            "history-b",
            source_tier="tier2",
            summary="later governed C_TE evidence from a distinct source unit",
        )
        second = self.engine.evaluate(
            relation_id=self.relation_id,
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["evidence_event_ids"], [first_event["event_id"]])
        self.assertEqual(second["evidence_count"], 2)
        self.assertEqual(
            second["evidence_event_ids"],
            [first_event["event_id"], second_event["event_id"]],
        )
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.engine.verify_evaluation(second["evaluation_id"])["ok"]
        )

    def test_native_error_identity_is_stable(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(relation_id="")


if __name__ == "__main__":
    unittest.main()
