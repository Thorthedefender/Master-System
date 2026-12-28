import tempfile
import unittest
from pathlib import Path

from services.relational.msc_physical_enactment_channel import (
    AUTHORITY_LAWS,
    BLOCKING_BOUNDARY_CLASSES,
    BOUNDARY_CLASSES,
    CHANNEL,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
    PhysicalEnactmentChannelEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class PhysicalEnactmentChannelEngineTests(unittest.TestCase):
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
        self.engine = PhysicalEnactmentChannelEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def evidence(
        evidence_id,
        *,
        boundary="UNKNOWN",
        physical_enactment=None,
        horizon="current",
        observed_at=None,
        metadata=None,
    ):
        item = {
            "evidence_id": evidence_id,
            "horizon_kind": horizon,
            "source_ref": "fixture:" + evidence_id,
            "source_tier": "tier1",
            "source_identity": "source:" + evidence_id,
            "observed_at": observed_at or "2026-09-23T16:18:00-05:00",
            "boundary_class": boundary,
            "metadata": metadata or {},
        }
        if physical_enactment is not None:
            item["physical_enactment"] = physical_enactment
        return item

    def evaluate(self, evidence, *, horizon="current"):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            horizon_kind=horizon,
            physical_evidence=evidence,
        )

    def test_explicit_physical_enactment_resolves_without_mutation(self):
        before = self.store.state(self.relation_id)
        result = self.evaluate(
            [
                self.evidence(
                    "physical",
                    boundary="PERMISSION_OPEN_CHANNEL",
                    physical_enactment="PRESENT",
                )
            ]
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["channel"], CHANNEL)
        self.assertEqual(result["physical_enactment"], "PRESENT")
        self.assertEqual(
            result["result_state"],
            "PHYSICAL_ENACTMENT_CHANNEL_RESOLVED",
        )
        self.assertFalse(result["boundary_blocks_downstream"])
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertTrue(result["verification"]["ok"])

    def test_hard_closed_boundary_preserves_observation_and_blocks_downstream(self):
        result = self.evaluate(
            [
                self.evidence(
                    "hard-closed",
                    boundary="HARD_CLOSED",
                    physical_enactment="OBSERVED",
                )
            ]
        )
        self.assertEqual(result["physical_enactment"], "OBSERVED")
        self.assertTrue(result["boundary_blocks_downstream"])
        self.assertEqual(
            result["result_state"],
            "PHYSICAL_ENACTMENT_RESOLVED_HARD_BOUNDARY",
        )
        self.assertFalse(
            result["source_manifest"]["projection"][
                "hard_closed_boundary_overridden"
            ]
        )

    def test_severe_intoxication_hard_closure_remains_blocking(self):
        result = self.evaluate(
            [
                self.evidence(
                    "intoxication",
                    boundary="HARD_CLOSED",
                    physical_enactment="OBSERVED",
                    metadata={"severe_intoxication": True},
                )
            ]
        )
        self.assertTrue(result["boundary_blocks_downstream"])
        self.assertFalse(
            result["metadata"][
                "severe_intoxication_hard_closure_overridden"
            ]
        )

    def test_private_space_conditional_boundary_remains_blocking(self):
        result = self.evaluate(
            [
                self.evidence(
                    "private-space",
                    boundary="CONDITIONAL",
                    physical_enactment="OBSERVED",
                    metadata={"route": "room_sleep_private_space"},
                )
            ]
        )
        self.assertTrue(result["boundary_blocks_downstream"])
        self.assertEqual(
            result["result_state"],
            "PHYSICAL_ENACTMENT_RESOLVED_BOUNDARY_BLOCKED",
        )
        self.assertFalse(
            result["metadata"][
                "room_sleep_private_space_condition_overridden"
            ]
        )

    def test_permission_does_not_generate_physical_enactment(self):
        result = self.evaluate(
            [self.evidence("permission", boundary="PERMISSION_OPEN_CHANNEL")]
        )
        self.assertIsNone(result["physical_enactment"])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_EXPLICIT_PHYSICAL_ENACTMENT",
        )
        self.assertFalse(
            result["source_manifest"]["projection"][
                "consent_infers_physical_enactment"
            ]
        )

    def test_physical_enactment_does_not_generate_consent(self):
        result = self.evaluate(
            [
                self.evidence(
                    "physical-only",
                    boundary="UNKNOWN",
                    physical_enactment="PRESENT",
                )
            ]
        )
        self.assertEqual(result["physical_enactment"], "PRESENT")
        self.assertFalse(
            result["source_manifest"]["projection"][
                "physical_enactment_infers_consent"
            ]
        )
        self.assertFalse(result["consent_mutated"])

    def test_open_route_does_not_equal_open_escalation(self):
        result = self.evaluate(
            [
                self.evidence(
                    "open",
                    boundary="OPEN",
                    physical_enactment="PRESENT",
                )
            ]
        )
        self.assertTrue(result["boundary_blocks_downstream"])
        self.assertEqual(
            result["result_state"],
            "PHYSICAL_ENACTMENT_RESOLVED_BOUNDARY_BLOCKED",
        )
        self.assertFalse(
            result["source_manifest"]["projection"][
                "open_route_infers_open_escalation"
            ]
        )

    def test_tolerated_instance_does_not_create_blanket_permission(self):
        result = self.evaluate(
            [
                self.evidence(
                    "tolerated",
                    boundary="PREFERENCE",
                    physical_enactment="TOLERATED_INSTANCE",
                )
            ]
        )
        self.assertFalse(
            result["source_manifest"]["projection"][
                "one_tolerated_instance_infers_blanket_permission"
            ]
        )

    def test_actor_romantic_enactment_does_not_generate_physical_channel(self):
        result = self.evaluate(
            [
                self.evidence(
                    "actor",
                    boundary="UNKNOWN",
                    metadata={"E_R_Thor": "PRESENT"},
                )
            ]
        )
        self.assertIsNone(result["physical_enactment"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "actor_romantic_enactment_infers_physical_enactment"
            ]
        )

    def test_selection_and_generic_enactment_do_not_generate_physical_channel(self):
        result = self.evaluate(
            [
                self.evidence(
                    "other-axis",
                    boundary="UNKNOWN",
                    metadata={
                        "behavioral_selection": 0.8,
                        "formal_selection": "SELECTED",
                        "enactment": "PRESENT",
                    },
                )
            ]
        )
        projection = result["source_manifest"]["projection"]
        self.assertIsNone(result["physical_enactment"])
        self.assertFalse(projection["selection_infers_physical_enactment"])
        self.assertFalse(
            projection["generic_enactment_infers_physical_enactment"]
        )

    def test_current_and_historical_physical_channels_are_separate(self):
        evidence = [
            self.evidence(
                "historical",
                boundary="OPEN",
                physical_enactment="HISTORICAL_PRESENT",
                horizon="historical",
                observed_at="2025-09-23T16:18:00-05:00",
            ),
            self.evidence(
                "current",
                boundary="OPEN",
                physical_enactment="CURRENT_PRESENT",
                observed_at="2026-09-23T16:18:00-05:00",
            ),
        ]
        current = self.evaluate(evidence, horizon="current")
        historical = self.evaluate(evidence, horizon="historical")
        self.assertEqual(current["physical_enactment"], "CURRENT_PRESENT")
        self.assertEqual(historical["physical_enactment"], "HISTORICAL_PRESENT")
        self.assertFalse(
            current["source_manifest"]["projection"][
                "historical_physical_enactment_promoted_to_current"
            ]
        )

    def test_empty_evidence_is_unknown(self):
        result = self.evaluate([])
        self.assertEqual(result["result_state"], "UNKNOWN_NO_PHYSICAL_EVIDENCE")
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(result["boundary_class"], "UNKNOWN")

    def test_boundary_only_evidence_is_unknown_not_zero(self):
        result = self.evaluate(
            [self.evidence("boundary-only", boundary="HARD_CLOSED")]
        )
        self.assertIsNone(result["physical_enactment"])
        self.assertTrue(result["boundary_blocks_downstream"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "missing_physical_enactment_interpreted_as_zero_or_negative"
            ]
        )

    def test_exact_duplicate_evidence_id_deduplicates(self):
        item = self.evidence(
            "dup",
            boundary="OPEN",
            physical_enactment="PRESENT",
        )
        result = self.evaluate([item, dict(item)])
        self.assertEqual(len(result["physical_evidence"]), 1)
        self.assertEqual(result["target_evidence_count"], 1)

    def test_conflicting_duplicate_evidence_id_rejects(self):
        first = self.evidence(
            "dup-conflict",
            boundary="OPEN",
            physical_enactment="HELD",
        )
        second = dict(first)
        second["physical_enactment"] = "PRESENT"
        with self.assertRaisesRegex(
            ValueError,
            "conflicting duplicate evidence_id",
        ):
            self.evaluate([first, second])

    def test_reordered_request_deduplicates_deterministically(self):
        early = self.evidence(
            "a",
            boundary="CONDITIONAL",
            physical_enactment="HELD",
            observed_at="2026-09-23T10:00:00-05:00",
        )
        later = self.evidence(
            "b",
            boundary="OPEN",
            physical_enactment="PRESENT",
            observed_at="2026-09-23T16:18:00-05:00",
        )
        first = self.evaluate([later, early])
        second = self.evaluate([early, later])
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["selected_evidence_id"], "b")
        self.assertEqual(first["boundary_class"], "OPEN")

    def test_contradictory_physical_values_are_preserved(self):
        result = self.evaluate(
            [
                self.evidence(
                    "early",
                    boundary="CONDITIONAL",
                    physical_enactment="HELD",
                    observed_at="2026-09-23T10:00:00-05:00",
                ),
                self.evidence(
                    "later",
                    boundary="OPEN",
                    physical_enactment="PRESENT",
                    observed_at="2026-09-23T16:18:00-05:00",
                ),
            ]
        )
        self.assertTrue(result["physical_contradiction_present"])
        self.assertEqual(
            result["explicit_physical_values"],
            ["HELD", "PRESENT"],
        )
        self.assertFalse(
            result["source_manifest"]["projection"]["contradictions_collapsed"]
        )

    def test_structured_source_native_physical_value_is_preserved(self):
        value = {
            "state": "PRESENT",
            "modality": "physical",
            "source_native": True,
        }
        result = self.evaluate(
            [
                self.evidence(
                    "structured",
                    boundary="OPEN",
                    physical_enactment=value,
                )
            ]
        )
        self.assertEqual(result["physical_enactment"], value)

    def test_invalid_boundary_class_rejects(self):
        with self.assertRaisesRegex(ValueError, "boundary_class must be one of"):
            self.evaluate(
                [
                    self.evidence(
                        "invalid-boundary",
                        boundary="MAYBE_OPEN",
                        physical_enactment="PRESENT",
                    )
                ]
            )

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        evidence = [
            self.evidence(
                "tamper",
                boundary="OPEN",
                physical_enactment="HELD",
            )
        ]
        kwargs = {
            "relation_id": self.relation_id,
            "horizon_kind": "current",
            "physical_evidence": evidence,
        }
        first = self.engine.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE physical_enactment_channel_evaluations
                SET physical_enactment_json='"PRESENT"'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("physical_enactment_mismatch", verification["errors"])
        with self.assertRaisesRegex(
            RuntimeError,
            "readback verification failed",
        ):
            self.engine.evaluate(**kwargs)

    def test_authority_scope_and_native_error_identity_are_stable(self):
        self.assertEqual(CHANNEL, "E_R_phys")
        self.assertEqual(PRIMARY_AUTHORITY_LAW, "AUTH-025")
        self.assertIn("AUTH-009", AUTHORITY_LAWS)
        self.assertIn("HARD_CLOSED", BOUNDARY_CLASSES)
        self.assertIn("CONDITIONAL", BLOCKING_BOUNDARY_CLASSES)
        result = self.evaluate(
            [
                self.evidence(
                    "authority",
                    boundary="OPEN",
                    physical_enactment="PRESENT",
                )
            ]
        )
        self.assertEqual(result["metadata"]["boundary_authority_law"], "AUTH-009")
        self.assertFalse(
            result["metadata"][
                "relationship_enactment_channel_implemented_here"
            ]
        )
        self.assertFalse(result["metadata"]["evaluation_mutates_boundary_state"])
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                horizon_kind="current",
                physical_evidence=[],
            )


if __name__ == "__main__":
    unittest.main()
