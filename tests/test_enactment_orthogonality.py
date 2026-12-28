import tempfile
import unittest
from pathlib import Path

from services.relational.msc_enactment_orthogonality import (
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
    EnactmentOrthogonalityEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class EnactmentOrthogonalityEngineTests(unittest.TestCase):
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
        self.engine = EnactmentOrthogonalityEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def evidence(
        evidence_id,
        *,
        domain="R",
        horizon="current",
        enactment=None,
        observed_at=None,
        metadata=None,
    ):
        item = {
            "evidence_id": evidence_id,
            "domain_key": domain,
            "horizon_kind": horizon,
            "source_ref": "fixture:" + evidence_id,
            "source_tier": "tier1",
            "source_identity": "source:" + evidence_id,
            "observed_at": observed_at or "2026-09-23T16:18:00-05:00",
            "metadata": metadata or {},
        }
        if enactment is not None:
            item["enactment"] = enactment
        return item

    def evaluate(self, evidence, *, domain="R", horizon="current"):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            domain_key=domain,
            horizon_kind=horizon,
            enactment_evidence=evidence,
        )

    def test_explicit_enactment_resolves_without_mutation(self):
        before = self.store.state(self.relation_id)
        result = self.evaluate(
            [self.evidence("explicit", enactment="ENACTED")]
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["enactment"], "ENACTED")
        self.assertEqual(
            result["result_state"],
            "ENACTMENT_ORTHOGONALITY_RESOLVED",
        )
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertTrue(result["verification"]["ok"])

    def test_deep_telemetry_does_not_generate_enactment(self):
        result = self.evaluate(
            [
                self.evidence(
                    "deep",
                    metadata={"inspectable_depth": "TRACE_DIAGNOSTIC"},
                )
            ]
        )
        self.assertIsNone(result["enactment"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "deep_telemetry_infers_enactment"
            ]
        )

    def test_state_valence_does_not_generate_enactment(self):
        result = self.evaluate(
            [
                self.evidence(
                    "valence",
                    metadata={"state_valence": "POSITIVE"},
                )
            ]
        )
        self.assertIsNone(result["enactment"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "state_valence_infers_enactment"
            ]
        )

    def test_behavioral_selection_does_not_generate_enactment(self):
        result = self.evaluate(
            [
                self.evidence(
                    "behavioral-selection",
                    metadata={"behavioral_selection": 0.84},
                )
            ]
        )
        self.assertIsNone(result["enactment"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "behavioral_selection_infers_enactment"
            ]
        )

    def test_formal_selection_does_not_generate_enactment(self):
        result = self.evaluate(
            [
                self.evidence(
                    "formal-selection",
                    metadata={"formal_selection": "SELECTED"},
                )
            ]
        )
        self.assertIsNone(result["enactment"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "formal_selection_infers_enactment"
            ]
        )

    def test_action_rung_and_reciprocity_alone_do_not_generate_enactment(self):
        result = self.evaluate(
            [
                self.evidence(
                    "action",
                    metadata={"action_rung": "R6", "reciprocity": 5},
                )
            ]
        )
        self.assertIsNone(result["enactment"])
        projection = result["source_manifest"]["projection"]
        self.assertFalse(projection["action_rung_alone_infers_enactment"])
        self.assertFalse(projection["reciprocity_infers_enactment"])

    def test_consent_and_relationship_title_do_not_generate_enactment(self):
        result = self.evaluate(
            [
                self.evidence(
                    "consent-title",
                    metadata={
                        "consent": "OPEN",
                        "relationship_title": "PARTNER",
                    },
                )
            ]
        )
        self.assertIsNone(result["enactment"])
        projection = result["source_manifest"]["projection"]
        self.assertFalse(projection["consent_infers_enactment"])
        self.assertFalse(projection["relationship_title_infers_enactment"])

    def test_unilateral_actor_hint_does_not_generate_mutual_enactment(self):
        result = self.evaluate(
            [
                self.evidence(
                    "unilateral",
                    metadata={
                        "E_R_Thor": "OBSERVED",
                        "E_R_Els": "UNESTABLISHED",
                        "E_R_Mutual": "UNESTABLISHED",
                    },
                )
            ]
        )
        self.assertIsNone(result["enactment"])
        projection = result["source_manifest"]["projection"]
        self.assertFalse(projection["unilateral_action_infers_mutual_enactment"])
        self.assertFalse(projection["actor_resolved_channels_projected"])

    def test_observed_morphology_does_not_generate_enactment(self):
        result = self.evaluate(
            [
                self.evidence(
                    "morphology",
                    metadata={"observed_morphology": "ROMANTIC_SHADOW"},
                )
            ]
        )
        self.assertIsNone(result["enactment"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "observed_morphology_infers_enactment"
            ]
        )

    def test_current_and_historical_enactment_are_separate(self):
        evidence = [
            self.evidence(
                "historical",
                horizon="historical",
                enactment="ENACTED",
                observed_at="2025-10-20T17:02:00-05:00",
            ),
            self.evidence(
                "current",
                horizon="current",
                enactment="NOT_ESTABLISHED",
                observed_at="2026-09-23T16:18:00-05:00",
            ),
        ]
        current = self.evaluate(evidence, horizon="current")
        historical = self.evaluate(evidence, horizon="historical")
        self.assertEqual(current["enactment"], "NOT_ESTABLISHED")
        self.assertEqual(historical["enactment"], "ENACTED")
        self.assertFalse(
            current["source_manifest"]["projection"][
                "historical_enactment_promoted_to_current"
            ]
        )

    def test_empty_evidence_is_unknown(self):
        result = self.evaluate([])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_ENACTMENT_EVIDENCE",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")

    def test_matching_telemetry_without_enactment_is_unknown_not_zero(self):
        result = self.evaluate(
            [self.evidence("telemetry", metadata={"telemetry_present": True})]
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_EXPLICIT_ENACTMENT",
        )
        self.assertFalse(
            result["source_manifest"]["projection"][
                "missing_enactment_interpreted_as_zero_or_negative"
            ]
        )

    def test_cross_domain_evidence_is_isolated(self):
        evidence = [
            self.evidence("r", domain="R", enactment="R_ENACTED"),
            self.evidence("s", domain="S", enactment="S_HELD"),
        ]
        self.assertEqual(
            self.evaluate(evidence, domain="R")["enactment"],
            "R_ENACTED",
        )
        self.assertEqual(
            self.evaluate(evidence, domain="S")["enactment"],
            "S_HELD",
        )

    def test_exact_duplicate_evidence_id_deduplicates(self):
        item = self.evidence("dup", enactment="HELD")
        result = self.evaluate([item, dict(item)])
        self.assertEqual(len(result["enactment_evidence"]), 1)
        self.assertEqual(result["target_evidence_count"], 1)

    def test_conflicting_duplicate_evidence_id_rejects(self):
        first = self.evidence("dup-conflict", enactment="HELD")
        second = dict(first)
        second["enactment"] = "ENACTED"
        with self.assertRaisesRegex(
            ValueError,
            "conflicting duplicate evidence_id",
        ):
            self.evaluate([first, second])

    def test_reordered_request_deduplicates_deterministically(self):
        early = self.evidence(
            "a",
            enactment="HELD",
            observed_at="2026-09-23T10:00:00-05:00",
        )
        later = self.evidence(
            "b",
            enactment="ENACTED",
            observed_at="2026-09-23T16:18:00-05:00",
        )
        first = self.evaluate([later, early])
        second = self.evaluate([early, later])
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["selected_evidence_id"], "b")

    def test_contradictory_explicit_enactment_is_preserved(self):
        result = self.evaluate(
            [
                self.evidence(
                    "early",
                    enactment="HELD",
                    observed_at="2026-09-23T10:00:00-05:00",
                ),
                self.evidence(
                    "later",
                    enactment="ENACTED",
                    observed_at="2026-09-23T16:18:00-05:00",
                ),
            ]
        )
        self.assertTrue(result["enactment_contradiction_present"])
        self.assertEqual(
            result["explicit_enactment_values"],
            ["HELD", "ENACTED"],
        )
        self.assertEqual(result["enactment"], "ENACTED")
        self.assertFalse(
            result["source_manifest"]["projection"]["contradictions_collapsed"]
        )

    def test_structured_source_native_enactment_is_preserved(self):
        value = {
            "domain": "R",
            "state": "HELD",
            "source_native": True,
        }
        result = self.evaluate(
            [self.evidence("structured", enactment=value)]
        )
        self.assertEqual(result["enactment"], value)

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        evidence = [self.evidence("tamper", enactment="HELD")]
        kwargs = {
            "relation_id": self.relation_id,
            "domain_key": "R",
            "horizon_kind": "current",
            "enactment_evidence": evidence,
        }
        first = self.engine.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE enactment_orthogonality_evaluations
                SET enactment_json='"ENACTED"'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(
            first["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn("enactment_mismatch", verification["errors"])
        with self.assertRaisesRegex(
            RuntimeError,
            "readback verification failed",
        ):
            self.engine.evaluate(**kwargs)

    def test_later_enactment_creates_new_receipt_preserving_prior(self):
        early = self.evidence(
            "early",
            enactment="HELD",
            observed_at="2026-09-23T10:00:00-05:00",
        )
        first = self.evaluate([early])
        later = self.evidence(
            "later",
            enactment="ENACTED",
            observed_at="2026-09-23T16:18:00-05:00",
        )
        second = self.evaluate([early, later])
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["enactment"], "HELD")
        self.assertEqual(second["enactment"], "ENACTED")
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.engine.verify_evaluation(second["evaluation_id"])["ok"]
        )

    def test_authority_scope_and_native_error_identity_are_stable(self):
        self.assertEqual(PRIMARY_AUTHORITY_LAW, "AUTH-025")
        self.assertIn("AUTH-009", AUTHORITY_LAWS)
        self.assertIn("AUTH-024", AUTHORITY_LAWS)
        self.assertIn("AUTH-040", AUTHORITY_LAWS)
        result = self.evaluate(
            [self.evidence("authority", enactment="HELD")]
        )
        self.assertFalse(
            result["metadata"]["actor_resolved_enactment_implemented_here"]
        )
        self.assertFalse(
            result["metadata"]["physical_enactment_channel_implemented_here"]
        )
        self.assertFalse(
            result["metadata"][
                "relationship_enactment_channel_implemented_here"
            ]
        )
        self.assertFalse(
            result["metadata"]["evaluation_mutates_enactment_channels"]
        )
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                domain_key="",
                horizon_kind="current",
                enactment_evidence=[],
            )


if __name__ == "__main__":
    unittest.main()
