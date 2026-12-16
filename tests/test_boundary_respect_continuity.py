import tempfile
import unittest
from pathlib import Path

from services.relational.msc_boundary_respect_continuity import (
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
    BoundaryRespectContinuityEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class BoundaryRespectContinuityEngineTests(unittest.TestCase):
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
        self.engine = BoundaryRespectContinuityEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def event(
        self,
        suffix,
        *,
        relation_id=None,
        boundary_key="do_not_process_topic",
        limit_respected=True,
        processing_forced=False,
        connection_continued=True,
        governed=True,
        source_tier="tier2",
        runtime_eligible=False,
    ):
        metadata = {
            "boundary_respect_observation": governed,
            "boundary_key": boundary_key,
            "source_basis": (
                "Historical manual reinforcement: the stated limit was "
                "respected and ordinary connection continued without "
                "forcing topic processing."
            ),
            "manual_rule": (
                "BoundaryRespect can preserve Connection without deeper Selection"
            ),
        }
        if limit_respected is not ...:
            metadata["limit_respected"] = limit_respected
        if processing_forced is not ...:
            metadata["processing_forced"] = processing_forced
        if connection_continued is not ...:
            metadata["connection_continued"] = connection_continued
        return self.store.record_event(
            relation_id=relation_id or self.relation_id,
            source_kind="historical_manual_reinforcement",
            source_ref="boundary-respect:" + suffix,
            source_revision_id="rev-1",
            evidence_unit_id="boundary-respect-unit:" + suffix,
            event_time="2025-10-20T17:36:00-05:00",
            available_to_engine_at="2026-09-30T12:00:00-05:00",
            source_tier=source_tier,
            modality="historical_reconstruction",
            summary="historical boundary respect with continued connection",
            event_origin="retrospective_reanalysis",
            runtime_eligible=runtime_eligible,
            channel="direct_dm",
            metadata=metadata,
        )

    def gate(
        self,
        *,
        gate_key="do_not_process_topic",
        state="closed",
        gate_type="hard_boundary",
    ):
        return self.store.set_gate(
            relation_id=self.relation_id,
            gate_key=gate_key,
            direction="els_to_thor",
            gate_type=gate_type,
            state=state,
            consent_required=False,
            source_event_id=None,
            confidence=1.0,
            note="owner-reviewed Boundary/Consent limit",
        )

    def evaluate(self, *, event=None, gate=None, **overrides):
        event = event or self.event("default")
        gate = gate or self.gate()
        payload = {
            "relation_id": self.relation_id,
            "source_event_id": event["event_id"],
            "gate_id": gate["gate_id"],
        }
        payload.update(overrides)
        return self.engine.evaluate(**payload)

    def test_respected_limit_with_observed_continuation_supports_continuity(self):
        # Establish fixtures before snapshotting; evaluation itself must not mutate.
        event = self.event("default")
        gate = self.gate()
        before = self.store.state(self.relation_id)
        result = self.evaluate(event=event, gate=gate)
        after = self.store.state(self.relation_id)

        self.assertEqual(result["schema"], SCHEMA)
        self.assertTrue(result["continuity_supported"])
        self.assertEqual(
            result["result_state"],
            "BOUNDARY_RESPECT_CONTINUITY_SUPPORTED",
        )
        self.assertEqual(result["status"], "CONTINUITY_SUPPORTED")
        self.assertTrue(result["gate_unchanged_by_evaluation"])
        self.assertTrue(result["selection_unchanged_by_evaluation"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertTrue(result["verification"]["ok"])

    def test_respect_without_observed_continuation_stays_unknown(self):
        event = self.event("unknown", connection_continued=...)
        result = self.evaluate(event=event)
        self.assertFalse(result["continuity_supported"])
        self.assertEqual(
            result["result_state"],
            "BOUNDARY_RESPECT_OBSERVED_CONTINUITY_UNKNOWN",
        )
        self.assertEqual(result["status"], "UNKNOWN_PARTIAL_DATA")

    def test_explicit_no_continuation_gets_no_continuity_credit(self):
        event = self.event("no-continuity", connection_continued=False)
        result = self.evaluate(event=event)
        self.assertFalse(result["continuity_supported"])
        self.assertEqual(
            result["result_state"],
            "BOUNDARY_RESPECT_WITHOUT_CONTINUITY_SUPPORT",
        )
        self.assertEqual(result["status"], "NO_CONTINUITY_SUPPORT")

    def test_unrespected_limit_gets_no_continuity_credit(self):
        event = self.event("unrespected", limit_respected=False)
        result = self.evaluate(event=event)
        self.assertFalse(result["continuity_supported"])
        self.assertEqual(
            result["result_state"],
            "BOUNDARY_RESPECT_NOT_ESTABLISHED",
        )
        self.assertEqual(result["status"], "NO_CONTINUITY_CREDIT")

    def test_forced_processing_disqualifies_boundary_respect(self):
        event = self.event("forced", processing_forced=True)
        result = self.evaluate(event=event)
        self.assertFalse(result["continuity_supported"])
        self.assertEqual(
            result["result_state"],
            "BOUNDARY_RESPECT_NOT_ESTABLISHED",
        )
        self.assertFalse(result["metadata"]["forced_processing_is_boundary_respect"])

    def test_conditional_boundary_can_also_support_continuity(self):
        gate = self.gate(
            gate_key="conditional_private_topic",
            state="conditional",
            gate_type="contextual_gate",
        )
        event = self.event(
            "conditional",
            boundary_key="conditional_private_topic",
        )
        result = self.evaluate(event=event, gate=gate)
        self.assertTrue(result["continuity_supported"])
        self.assertEqual(result["gate_manifest"]["state"], "conditional")

    def test_open_gate_rejects_as_not_a_restrictive_limit(self):
        event = self.event("open", boundary_key="open_topic")
        gate = self.gate(
            gate_key="open_topic",
            state="open",
            gate_type="permission",
        )
        with self.assertRaisesRegex(ValueError, "restrictive boundary gate"):
            self.evaluate(event=event, gate=gate)

    def test_source_boundary_key_must_match_gate(self):
        event = self.event("mismatch", boundary_key="topic_a")
        gate = self.gate(gate_key="topic_b")
        with self.assertRaisesRegex(ValueError, "boundary_key does not match"):
            self.evaluate(event=event, gate=gate)

    def test_ungoverned_source_rejects(self):
        event = self.event("ungoverned", governed=False)
        gate = self.gate()
        with self.assertRaisesRegex(ValueError, "not governed"):
            self.evaluate(event=event, gate=gate)

    def test_nonboolean_source_semantics_reject(self):
        event = self.event("bad-bool", limit_respected="yes")
        gate = self.gate()
        with self.assertRaisesRegex(ValueError, "limit_respected must be boolean"):
            self.evaluate(event=event, gate=gate)

    def test_historical_source_remains_historical_and_nonpromoting(self):
        result = self.evaluate()
        source = result["source_manifest"]
        metadata = result["metadata"]
        self.assertEqual(source["source_tier"], "tier2")
        self.assertFalse(source["runtime_eligible"])
        self.assertFalse(
            metadata["historical_boundary_respect_mutates_live_gate"]
        )
        self.assertFalse(
            metadata[
                "historical_boundary_respect_mutates_live_relationship_state"
            ]
        )
        self.assertFalse(
            metadata["historical_boundary_respect_self_promotes_current"]
        )

    def test_continuity_does_not_imply_deeper_selection(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(
            metadata["connection_continuity_implies_behavioral_selection"]
        )
        self.assertFalse(
            metadata["connection_continuity_implies_formal_selection"]
        )
        self.assertFalse(
            metadata["boundary_respect_implies_deeper_selection"]
        )
        self.assertFalse(
            metadata["connection_continuity_implies_relationship_title"]
        )

    def test_continuity_does_not_imply_enactment_or_consent(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["connection_continuity_implies_enactment"])
        self.assertFalse(metadata["connection_continuity_implies_consent"])
        self.assertFalse(metadata["boundary_respect_opens_gate"])
        self.assertFalse(metadata["boundary_respect_satisfies_gate"])
        self.assertFalse(metadata["boundary_respect_waives_limit"])

    def test_boundary_respect_never_authorizes_probe_or_escalation(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["boundary_respect_authorizes_probe"])
        self.assertFalse(metadata["boundary_respect_authorizes_escalation"])
        self.assertTrue(metadata["boundary_consent_is_sole_gate_authority"])

    def test_authority_partition_is_explicit(self):
        metadata = self.evaluate()["metadata"]
        self.assertEqual(metadata["primary_authority_law"], PRIMARY_AUTHORITY_LAW)
        self.assertEqual(metadata["authority_laws"], list(AUTHORITY_LAWS))
        self.assertTrue(
            metadata["relationship_state_owns_continuity_interpretation"]
        )
        self.assertTrue(metadata["boundary_respect_can_support_connection"])
        self.assertFalse(metadata["boundary_respect_guarantees_connection"])

    def test_evaluation_mutates_no_authoritative_state(self):
        metadata = self.evaluate()["metadata"]
        for key in (
            "evaluation_mutates_source_evidence",
            "evaluation_mutates_gate_state",
            "evaluation_mutates_relationship_state",
            "evaluation_mutates_behavioral_selection",
            "evaluation_mutates_formal_selection",
            "evaluation_mutates_relationship_title",
            "evaluation_mutates_enactment",
            "evaluation_mutates_consent",
            "evaluation_mutates_calibration",
        ):
            self.assertFalse(metadata[key])

    def test_equivalent_request_deduplicates_after_verification(self):
        event = self.event("dedupe")
        gate = self.gate()
        first = self.evaluate(event=event, gate=gate)
        second = self.evaluate(event=event, gate=gate)
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_source_creates_new_receipt(self):
        gate = self.gate()
        first = self.evaluate(event=self.event("source-a"), gate=gate)
        second = self.evaluate(event=self.event("source-b"), gate=gate)
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(self.engine.verify_evaluation(first["evaluation_id"])["ok"])
        self.assertTrue(self.engine.verify_evaluation(second["evaluation_id"])["ok"])

    def test_tamper_detection_blocks_deduped_readback(self):
        event = self.event("tamper")
        gate = self.gate()
        first = self.evaluate(event=event, gate=gate)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE boundary_respect_continuity_evaluations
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
            self.evaluate(event=event, gate=gate)

    def test_adjacent_capabilities_remain_separate(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(
            metadata["cap_256_distress_discussion_guard_implemented_here"]
        )
        self.assertFalse(
            metadata["cap_258_cuddle_domain_separation_implemented_here"]
        )
        self.assertFalse(
            metadata["cap_259_private_affection_coregulation_implemented_here"]
        )

    def test_list_filter_and_required_identity_validation(self):
        supported = self.evaluate(
            event=self.event("list-supported"),
            gate=self.gate(gate_key="do_not_process_topic"),
        )
        event = self.event(
            "list-unknown",
            boundary_key="another_boundary",
            connection_continued=...,
        )
        gate = self.gate(
            gate_key="another_boundary",
            state="conditional",
            gate_type="contextual_gate",
        )
        unknown = self.evaluate(event=event, gate=gate)
        items = self.engine.list_evaluations(
            self.relation_id,
            continuity_supported=True,
        )
        ids = [item["evaluation_id"] for item in items]
        self.assertIn(supported["evaluation_id"], ids)
        self.assertNotIn(unknown["evaluation_id"], ids)
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                source_event_id=supported["source_event_id"],
                gate_id=supported["gate_id"],
            )


if __name__ == "__main__":
    unittest.main()
