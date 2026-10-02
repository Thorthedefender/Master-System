import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_state_valence_orthogonality import (
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
    StateValenceOrthogonalityEngine,
)


class StateValenceOrthogonalityEngineTests(unittest.TestCase):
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
        self.engine = StateValenceOrthogonalityEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def evidence(
        evidence_id,
        *,
        domain="GI",
        horizon="current",
        state_valence=None,
        observed_at=None,
        source_ref=None,
        source_tier="tier1",
        source_identity=None,
        metadata=None,
    ):
        item = {
            "evidence_id": evidence_id,
            "domain_key": domain,
            "horizon_kind": horizon,
            "source_ref": source_ref or ("fixture:" + evidence_id),
            "source_tier": source_tier,
            "source_identity": source_identity or ("source:" + evidence_id),
            "observed_at": observed_at or "2026-09-17T16:18:00-05:00",
            "metadata": metadata or {},
        }
        if state_valence is not None:
            item["state_valence"] = state_valence
        return item

    def evaluate(self, evidence, *, domain="GI", horizon="current"):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            domain_key=domain,
            horizon_kind=horizon,
            valence_evidence=evidence,
        )

    def test_explicit_mixed_valence_resolves_without_mutation(self):
        evidence = [
            self.evidence(
                "sept17",
                state_valence="MIXED",
                metadata={
                    "information_volume": "HIGH",
                    "inspectable_depth": "TRACE_DIAGNOSTIC",
                },
            )
        ]
        before = self.store.state(self.relation_id)
        result = self.evaluate(evidence)
        after = self.store.state(self.relation_id)

        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["state_valence"], "MIXED")
        self.assertEqual(
            result["result_state"],
            "STATE_VALENCE_ORTHOGONALITY_RESOLVED",
        )
        self.assertEqual(result["status"], "STATE_RESOLVED")
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertTrue(result["verification"]["ok"])

    def test_high_information_volume_does_not_generate_positive_valence(self):
        result = self.evaluate(
            [
                self.evidence(
                    "volume-only",
                    metadata={
                        "information_volume": "HIGH",
                        "interaction_volume": "HIGH",
                    },
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_EXPLICIT_STATE_VALENCE",
        )
        self.assertFalse(
            result["source_manifest"]["projection"][
                "information_volume_infers_positive_valence"
            ]
        )

    def test_deep_telemetry_does_not_generate_positive_valence(self):
        result = self.evaluate(
            [
                self.evidence(
                    "deep-only",
                    metadata={
                        "inspectable_depth": "TRACE_DIAGNOSTIC",
                        "diagnostic_permeability": "HIGH",
                    },
                )
            ]
        )
        self.assertIsNone(result["state_valence"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "deep_telemetry_infers_positive_valence"
            ]
        )
        self.assertFalse(
            result["source_manifest"]["projection"][
                "inspectable_depth_infers_valence"
            ]
        )

    def test_high_reciprocal_engagement_can_coexist_with_mixed_valence(self):
        result = self.evaluate(
            [
                self.evidence(
                    "reciprocal-mixed",
                    state_valence="MIXED",
                    metadata={
                        "reciprocal_engagement": "HIGH",
                        "corrective_intensity": "HIGH",
                    },
                )
            ]
        )
        self.assertEqual(result["state_valence"], "MIXED")
        self.assertFalse(
            result["source_manifest"]["projection"][
                "reciprocal_engagement_infers_positive_valence"
            ]
        )

    def test_selection_does_not_generate_positive_valence(self):
        result = self.evaluate(
            [
                self.evidence(
                    "selection-only",
                    metadata={
                        "selection": 1,
                        "formal_selection": False,
                    },
                )
            ]
        )
        self.assertIsNone(result["state_valence"])
        projection = result["source_manifest"]["projection"]
        self.assertFalse(projection["selection_infers_positive_valence"])
        self.assertFalse(
            projection["formal_selection_infers_positive_valence"]
        )

    def test_enactment_does_not_generate_positive_valence(self):
        result = self.evaluate(
            [
                self.evidence(
                    "enactment-only",
                    metadata={"enactment": "observed"},
                )
            ]
        )
        self.assertIsNone(result["state_valence"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "enactment_infers_positive_valence"
            ]
        )

    def test_consent_does_not_generate_positive_valence(self):
        result = self.evaluate(
            [
                self.evidence(
                    "consent-only",
                    metadata={"consent": "OPEN"},
                )
            ]
        )
        self.assertIsNone(result["state_valence"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "consent_infers_positive_valence"
            ]
        )

    def test_frontier_height_does_not_generate_positive_valence(self):
        result = self.evaluate(
            [
                self.evidence(
                    "frontier-only",
                    metadata={"frontier": "R9"},
                )
            ],
            domain="R",
        )
        self.assertIsNone(result["state_valence"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "frontier_height_infers_positive_valence"
            ]
        )

    def test_vapor_density_does_not_generate_positive_valence(self):
        result = self.evaluate(
            [
                self.evidence(
                    "vapor-only",
                    metadata={"vapor_density": "SATURATED_DIAGNOSTIC"},
                )
            ]
        )
        self.assertIsNone(result["state_valence"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "vapor_density_infers_positive_valence"
            ]
        )

    def test_contradictory_explicit_valence_is_preserved(self):
        evidence = [
            self.evidence(
                "earlier-positive",
                state_valence="POSITIVE",
                observed_at="2026-09-17T10:00:00-05:00",
            ),
            self.evidence(
                "later-mixed",
                state_valence="MIXED",
                observed_at="2026-09-17T16:18:00-05:00",
            ),
        ]
        result = self.evaluate(evidence)

        self.assertTrue(result["contradiction_present"])
        self.assertEqual(
            result["explicit_valence_values"],
            ["POSITIVE", "MIXED"],
        )
        self.assertEqual(result["state_valence"], "MIXED")
        self.assertFalse(
            result["source_manifest"]["projection"][
                "contradictions_collapsed"
            ]
        )

    def test_source_native_structured_valence_is_preserved_exactly(self):
        valence = {
            "overall": "MIXED",
            "positive": "weak",
            "constraint": "high",
            "feasibility": "negative",
        }
        result = self.evaluate(
            [
                self.evidence(
                    "structured",
                    state_valence=valence,
                )
            ]
        )
        self.assertEqual(result["state_valence"], valence)
        self.assertFalse(
            result["metadata"][
                "universal_numeric_valence_scale_invented_here"
            ]
        )

    def test_current_and_historical_valence_are_separate(self):
        evidence = [
            self.evidence(
                "historical",
                horizon="historical",
                state_valence="POSITIVE",
                observed_at="2025-10-20T17:02:00-05:00",
            ),
            self.evidence(
                "current",
                horizon="current",
                state_valence="MIXED",
                observed_at="2026-09-17T16:18:00-05:00",
            ),
        ]
        current = self.evaluate(evidence, horizon="current")
        historical = self.evaluate(evidence, horizon="historical")

        self.assertEqual(current["state_valence"], "MIXED")
        self.assertEqual(historical["state_valence"], "POSITIVE")
        self.assertFalse(
            current["source_manifest"]["projection"][
                "historical_valence_promoted_to_current"
            ]
        )

    def test_empty_evidence_is_unknown(self):
        result = self.evaluate([])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_VALENCE_EVIDENCE",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(result["state_valence"])

    def test_matching_evidence_without_explicit_valence_is_unknown_not_neutral(self):
        result = self.evaluate(
            [
                self.evidence(
                    "no-valence",
                    metadata={"telemetry_present": True},
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_EXPLICIT_STATE_VALENCE",
        )
        self.assertFalse(
            result["source_manifest"]["projection"][
                "missing_valence_interpreted_as_neutral"
            ]
        )

    def test_cross_domain_evidence_does_not_enter_target_valence(self):
        evidence = [
            self.evidence("gi", domain="GI", state_valence="MIXED"),
            self.evidence("ch", domain="CH", state_valence="NEGATIVE"),
        ]
        gi = self.evaluate(evidence, domain="GI")
        ch = self.evaluate(evidence, domain="CH")

        self.assertEqual(gi["state_valence"], "MIXED")
        self.assertEqual(ch["state_valence"], "NEGATIVE")
        self.assertEqual(gi["target_evidence_count"], 1)
        self.assertEqual(ch["target_evidence_count"], 1)

    def test_exact_duplicate_evidence_id_deduplicates(self):
        item = self.evidence("dup", state_valence="MIXED")
        result = self.evaluate([item, dict(item)])

        self.assertEqual(len(result["valence_evidence"]), 1)
        self.assertEqual(result["target_evidence_count"], 1)

    def test_conflicting_duplicate_evidence_id_rejects(self):
        first = self.evidence("dup-conflict", state_valence="MIXED")
        second = dict(first)
        second["state_valence"] = "POSITIVE"
        with self.assertRaisesRegex(ValueError, "conflicting duplicate evidence_id"):
            self.evaluate([first, second])

    def test_reordered_request_deduplicates_deterministically(self):
        early = self.evidence(
            "a",
            state_valence="NEGATIVE",
            observed_at="2026-09-17T10:00:00-05:00",
        )
        later = self.evidence(
            "b",
            state_valence="MIXED",
            observed_at="2026-09-17T16:18:00-05:00",
        )
        first = self.evaluate([later, early])
        second = self.evaluate([early, later])

        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["selected_evidence_id"], "b")

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        evidence = [
            self.evidence(
                "tamper",
                state_valence="MIXED",
            )
        ]
        kwargs = {
            "relation_id": self.relation_id,
            "domain_key": "GI",
            "horizon_kind": "current",
            "valence_evidence": evidence,
        }
        first = self.engine.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE state_valence_orthogonality_evaluations
                SET state_valence_json='"POSITIVE"'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("state_valence_mismatch", verification["errors"])
        with self.assertRaisesRegex(RuntimeError, "readback verification failed"):
            self.engine.evaluate(**kwargs)

    def test_later_explicit_valence_creates_new_receipt_preserving_prior(self):
        early = self.evidence(
            "early",
            state_valence="NEGATIVE",
            observed_at="2026-09-17T10:00:00-05:00",
        )
        first = self.evaluate([early])
        later = self.evidence(
            "later",
            state_valence="MIXED",
            observed_at="2026-09-17T16:18:00-05:00",
        )
        second = self.evaluate([early, later])

        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["state_valence"], "NEGATIVE")
        self.assertEqual(second["state_valence"], "MIXED")
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.engine.verify_evaluation(second["evaluation_id"])["ok"]
        )

    def test_authority_and_native_error_identity_are_stable(self):
        self.assertEqual(PRIMARY_AUTHORITY_LAW, "AUTH-006")
        self.assertIn("AUTH-009", AUTHORITY_LAWS)
        self.assertIn("AUTH-024", AUTHORITY_LAWS)
        self.assertIn("AUTH-025", AUTHORITY_LAWS)
        result = self.evaluate(
            [
                self.evidence(
                    "authority",
                    state_valence="MIXED",
                )
            ]
        )
        self.assertTrue(
            result["metadata"][
                "inspectable_depth_orthogonal_to_state_valence"
            ]
        )
        self.assertFalse(
            result["metadata"]["evaluation_mutates_selection"]
        )
        self.assertFalse(
            result["metadata"]["evaluation_mutates_enactment"]
        )
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                domain_key="",
                horizon_kind="current",
                valence_evidence=[],
            )


if __name__ == "__main__":
    unittest.main()
