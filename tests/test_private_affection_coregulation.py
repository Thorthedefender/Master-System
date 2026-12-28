import tempfile
import unittest
from pathlib import Path

from services.relational.msc_private_affection_coregulation import (
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
    PrivateAffectionCoregulationEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class PrivateAffectionCoregulationEngineTests(unittest.TestCase):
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
        self.engine = PrivateAffectionCoregulationEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def event(
        self,
        suffix,
        *,
        relation_id=None,
        private_affection=True,
        coregulation=True,
        formal_dc=False,
        governed=True,
        source_tier="tier2",
        runtime_eligible=False,
    ):
        metadata = {
            "private_affection_coregulation_observation": governed,
            "source_basis": (
                "Historical manual reinforcement: private affection functioned "
                "as co-regulation before formal durable choice was established."
            ),
        }
        if private_affection is not ...:
            metadata["private_affection_observed"] = private_affection
        if coregulation is not ...:
            metadata["coregulation_function_observed"] = coregulation
        if formal_dc is not ...:
            metadata["formal_durable_choice_established"] = formal_dc
        return self.store.record_event(
            relation_id=relation_id or self.relation_id,
            source_kind="historical_manual_reinforcement",
            source_ref="private-affection-coregulation:" + suffix,
            source_revision_id="rev-1",
            evidence_unit_id="private-affection-coregulation-unit:" + suffix,
            event_time="2025-10-20T18:04:00-05:00",
            available_to_engine_at="2026-09-30T12:00:00-05:00",
            source_tier=source_tier,
            modality="historical_reconstruction",
            summary="private affection used as co-regulation",
            event_origin="retrospective_reanalysis",
            runtime_eligible=runtime_eligible,
            channel="direct_dm",
            metadata=metadata,
        )

    def evaluate(self, *, event=None, **overrides):
        event = event or self.event("default")
        payload = {
            "relation_id": self.relation_id,
            "source_event_id": event["event_id"],
        }
        payload.update(overrides)
        return self.engine.evaluate(**payload)

    def test_private_affection_coregulation_before_formal_dc_is_supported(self):
        before = self.store.state(self.relation_id)
        result = self.evaluate()
        after = self.store.state(self.relation_id)

        self.assertEqual(result["schema"], SCHEMA)
        self.assertTrue(result["preformal_coregulation_supported"])
        self.assertEqual(
            result["result_state"],
            "PRIVATE_AFFECTION_COREGULATION_BEFORE_FORMAL_DC",
        )
        self.assertEqual(result["status"], "PREFORMAL_CO_REGULATION_SUPPORTED")
        self.assertTrue(result["relationship_state_unchanged_by_evaluation"])
        self.assertTrue(result["formal_selection_unchanged_by_evaluation"])
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertTrue(result["verification"]["ok"])

    def test_private_affection_does_not_require_formal_dc(self):
        metadata = self.evaluate()["metadata"]
        self.assertTrue(metadata["private_affection_can_function_as_coregulation"])
        self.assertFalse(
            metadata["private_affection_requires_formal_durable_choice"]
        )
        self.assertTrue(
            metadata["preformal_coregulation_requires_formal_dc_unestablished"]
        )

    def test_missing_private_affection_gets_no_credit(self):
        result = self.evaluate(event=self.event("missing-affection", private_affection=...))
        self.assertFalse(result["preformal_coregulation_supported"])
        self.assertEqual(
            result["result_state"],
            "PRIVATE_AFFECTION_NOT_ESTABLISHED",
        )
        self.assertEqual(result["status"], "NO_CO_REGULATION_CREDIT")

    def test_explicit_no_private_affection_gets_no_credit(self):
        result = self.evaluate(event=self.event("no-affection", private_affection=False))
        self.assertFalse(result["preformal_coregulation_supported"])
        self.assertEqual(
            result["result_state"],
            "PRIVATE_AFFECTION_NOT_ESTABLISHED",
        )

    def test_missing_coregulation_stays_unknown(self):
        result = self.evaluate(event=self.event("unknown-coreg", coregulation=...))
        self.assertFalse(result["preformal_coregulation_supported"])
        self.assertEqual(
            result["result_state"],
            "PRIVATE_AFFECTION_COREGULATION_UNKNOWN",
        )
        self.assertEqual(result["status"], "UNKNOWN_PARTIAL_DATA")

    def test_explicit_no_coregulation_preserves_affection_without_support(self):
        result = self.evaluate(event=self.event("no-coreg", coregulation=False))
        self.assertFalse(result["preformal_coregulation_supported"])
        self.assertEqual(
            result["result_state"],
            "PRIVATE_AFFECTION_WITHOUT_COREGULATION_SUPPORT",
        )
        self.assertEqual(result["status"], "NO_CO_REGULATION_SUPPORT")

    def test_missing_formal_dc_status_does_not_assume_unestablished(self):
        result = self.evaluate(event=self.event("unknown-dc", formal_dc=...))
        self.assertFalse(result["preformal_coregulation_supported"])
        self.assertEqual(
            result["result_state"],
            "PRIVATE_AFFECTION_FORMAL_DC_STATUS_UNKNOWN",
        )
        self.assertFalse(
            result["metadata"]["missing_formal_dc_status_is_unestablished"]
        )

    def test_established_formal_dc_does_not_get_preformal_credit(self):
        result = self.evaluate(event=self.event("formal-dc", formal_dc=True))
        self.assertFalse(result["preformal_coregulation_supported"])
        self.assertEqual(
            result["result_state"],
            "PRIVATE_AFFECTION_COREGULATION_AFTER_FORMAL_DC",
        )
        self.assertEqual(
            result["status"],
            "CO_REGULATION_OBSERVED_FORMAL_DC_ESTABLISHED",
        )

    def test_ungoverned_source_rejects(self):
        with self.assertRaisesRegex(ValueError, "not governed"):
            self.evaluate(event=self.event("ungoverned", governed=False))

    def test_nonboolean_source_semantics_reject(self):
        with self.assertRaisesRegex(ValueError, "must be boolean"):
            self.evaluate(
                event=self.event("bad-bool", coregulation="yes")
            )

    def test_source_event_must_belong_to_relation(self):
        other = self.store.create_relation(
            person_a_id="person-a",
            person_b_id="person-b",
            label="Other",
        )
        event = self.event("wrong-relation", relation_id=other["relation_id"])
        with self.assertRaisesRegex(ValueError, "does not belong to relation"):
            self.evaluate(event=event)

    def test_historical_source_remains_historical_and_nonpromoting(self):
        result = self.evaluate()
        source = result["source_manifest"]
        metadata = result["metadata"]
        self.assertEqual(source["source_tier"], "tier2")
        self.assertFalse(source["runtime_eligible"])
        self.assertFalse(
            metadata["historical_private_affection_mutates_live_relationship_state"]
        )
        self.assertFalse(
            metadata["historical_private_affection_mutates_live_regulation_state"]
        )
        self.assertFalse(
            metadata["historical_private_affection_self_promotes_current"]
        )

    def test_affection_and_coregulation_do_not_imply_selection_or_title(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(
            metadata["private_affection_implies_behavioral_selection"]
        )
        self.assertFalse(metadata["private_affection_implies_formal_selection"])
        self.assertFalse(metadata["coregulation_implies_formal_selection"])
        self.assertFalse(metadata["coregulation_implies_relationship_title"])
        self.assertFalse(metadata["coregulation_implies_exclusivity"])

    def test_affection_and_coregulation_do_not_imply_enactment_or_consent(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["coregulation_implies_enactment"])
        self.assertFalse(metadata["coregulation_implies_consent"])
        self.assertFalse(metadata["evaluation_mutates_gate_state"])
        self.assertFalse(metadata["evaluation_mutates_consent"])

    def test_transaction_12_regulation_foundation_remains_read_only(self):
        metadata = self.evaluate()["metadata"]
        self.assertEqual(metadata["foundation_transactions"], [9, 12])
        self.assertFalse(metadata["evaluation_mutates_thor_regulation_state"])
        self.assertFalse(
            metadata["historical_private_affection_mutates_live_regulation_state"]
        )

    def test_authority_partition_is_explicit(self):
        metadata = self.evaluate()["metadata"]
        self.assertEqual(metadata["primary_authority_law"], PRIMARY_AUTHORITY_LAW)
        self.assertEqual(metadata["authority_laws"], list(AUTHORITY_LAWS))
        self.assertEqual(metadata["owner"], "Relationship State/Co-regulation")

    def test_evaluation_mutates_no_authoritative_state(self):
        metadata = self.evaluate()["metadata"]
        for key in (
            "evaluation_mutates_source_evidence",
            "evaluation_mutates_relationship_state",
            "evaluation_mutates_thor_regulation_state",
            "evaluation_mutates_behavioral_selection",
            "evaluation_mutates_formal_selection",
            "evaluation_mutates_relationship_title",
            "evaluation_mutates_enactment",
            "evaluation_mutates_gate_state",
            "evaluation_mutates_consent",
            "evaluation_mutates_calibration",
        ):
            self.assertFalse(metadata[key])

    def test_equivalent_request_deduplicates_after_verification(self):
        event = self.event("dedupe")
        first = self.evaluate(event=event)
        second = self.evaluate(event=event)
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_source_creates_new_receipt(self):
        first = self.evaluate(event=self.event("source-a"))
        second = self.evaluate(event=self.event("source-b"))
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(self.engine.verify_evaluation(first["evaluation_id"])["ok"])
        self.assertTrue(self.engine.verify_evaluation(second["evaluation_id"])["ok"])

    def test_tamper_detection_blocks_deduped_readback(self):
        event = self.event("tamper")
        first = self.evaluate(event=event)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE private_affection_coregulation_evaluations
                SET result_state='TAMPERED'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("result_state_mismatch", verification["errors"])
        self.assertIn("source_manifest_sha256_mismatch", verification["errors"])
        with self.assertRaisesRegex(RuntimeError, "readback verification failed"):
            self.evaluate(event=event)

    def test_adjacent_capabilities_remain_separate(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(
            metadata["transaction_163_boundary_respect_implemented_here"]
        )
        self.assertFalse(
            metadata["cap_258_cuddle_domain_separation_implemented_here"]
        )
        self.assertFalse(metadata["cap_260_shared_time_agency_implemented_here"])

    def test_list_filter_and_required_identity_validation(self):
        supported = self.evaluate(event=self.event("list-supported"))
        unsupported = self.evaluate(
            event=self.event("list-unsupported", coregulation=False)
        )
        items = self.engine.list_evaluations(
            self.relation_id,
            preformal_coregulation_supported=True,
        )
        ids = [item["evaluation_id"] for item in items]
        self.assertIn(supported["evaluation_id"], ids)
        self.assertNotIn(unsupported["evaluation_id"], ids)
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                source_event_id=supported["source_event_id"],
            )


if __name__ == "__main__":
    unittest.main()
