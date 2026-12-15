import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_selection_orthogonality import (
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
    SelectionOrthogonalityEngine,
)


class SelectionOrthogonalityEngineTests(unittest.TestCase):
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
        self.engine = SelectionOrthogonalityEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def evidence(
        evidence_id,
        *,
        domain="GI",
        horizon="current",
        selection=None,
        formal_selection=None,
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
            "observed_at": observed_at or "2026-09-17T16:18:00-05:00",
            "metadata": metadata or {},
        }
        if selection is not None:
            item["selection"] = selection
        if formal_selection is not None:
            item["formal_selection"] = formal_selection
        return item

    def evaluate(self, evidence, *, domain="GI", horizon="current"):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            domain_key=domain,
            horizon_kind=horizon,
            selection_evidence=evidence,
        )

    def test_explicit_selection_resolves_without_mutation(self):
        before = self.store.state(self.relation_id)
        result = self.evaluate(
            [self.evidence("explicit", selection="VOLUNTARY_ENGAGEMENT")]
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["selection"], "VOLUNTARY_ENGAGEMENT")
        self.assertEqual(result["result_state"], "SELECTION_ORTHOGONALITY_RESOLVED")
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertTrue(result["verification"]["ok"])

    def test_deep_telemetry_does_not_generate_selection(self):
        result = self.evaluate(
            [
                self.evidence(
                    "deep-only",
                    metadata={"inspectable_depth": "TRACE_DIAGNOSTIC"},
                )
            ]
        )
        self.assertIsNone(result["selection"])
        self.assertIsNone(result["formal_selection"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "deep_telemetry_infers_selection"
            ]
        )

    def test_positive_valence_does_not_generate_selection(self):
        result = self.evaluate(
            [self.evidence("valence-only", metadata={"state_valence": "POSITIVE"})]
        )
        self.assertIsNone(result["selection"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "state_valence_infers_selection"
            ]
        )

    def test_observed_morphology_does_not_generate_formal_choice(self):
        result = self.evaluate(
            [
                self.evidence(
                    "morphology-only",
                    metadata={"observed_morphology": "PARTNER_SHAPED"},
                )
            ]
        )
        self.assertIsNone(result["formal_selection"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "observed_morphology_infers_formal_selection"
            ]
        )

    def test_behavioral_selection_does_not_generate_formal_selection(self):
        result = self.evaluate(
            [
                self.evidence(
                    "behavioral-only",
                    selection=0.84,
                    metadata={"behavioral_selection": 0.84},
                )
            ]
        )
        self.assertEqual(result["selection"], 0.84)
        self.assertIsNone(result["formal_selection"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "behavioral_selection_infers_formal_selection"
            ]
        )

    def test_explicit_formal_selection_is_preserved_separately(self):
        result = self.evaluate(
            [
                self.evidence(
                    "formal",
                    selection="DOMAIN_SELECTED",
                    formal_selection={"selected": False, "status": "HELD"},
                )
            ]
        )
        self.assertEqual(result["selection"], "DOMAIN_SELECTED")
        self.assertEqual(
            result["formal_selection"],
            {"selected": False, "status": "HELD"},
        )

    def test_enactment_does_not_generate_selection(self):
        result = self.evaluate(
            [self.evidence("enactment", metadata={"enactment": "observed"})]
        )
        self.assertIsNone(result["selection"])
        self.assertFalse(
            result["source_manifest"]["projection"]["enactment_infers_selection"]
        )

    def test_consent_does_not_generate_selection(self):
        result = self.evaluate(
            [self.evidence("consent", metadata={"consent": "OPEN"})]
        )
        self.assertIsNone(result["selection"])
        self.assertFalse(
            result["source_manifest"]["projection"]["consent_infers_selection"]
        )

    def test_relationship_title_does_not_generate_selection(self):
        result = self.evaluate(
            [self.evidence("title", metadata={"relationship_title": "PARTNER"})]
        )
        self.assertIsNone(result["selection"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "relationship_title_infers_selection"
            ]
        )

    def test_current_and_historical_selection_are_separate(self):
        evidence = [
            self.evidence(
                "historical",
                horizon="historical",
                selection="SELECTED",
                observed_at="2025-10-20T17:02:00-05:00",
            ),
            self.evidence(
                "current",
                horizon="current",
                selection="HELD",
                observed_at="2026-09-17T16:18:00-05:00",
            ),
        ]
        current = self.evaluate(evidence, horizon="current")
        historical = self.evaluate(evidence, horizon="historical")
        self.assertEqual(current["selection"], "HELD")
        self.assertEqual(historical["selection"], "SELECTED")
        self.assertFalse(
            current["source_manifest"]["projection"][
                "historical_selection_promoted_to_current"
            ]
        )

    def test_empty_evidence_is_unknown(self):
        result = self.evaluate([])
        self.assertEqual(result["result_state"], "UNKNOWN_NO_SELECTION_EVIDENCE")
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")

    def test_matching_telemetry_without_selection_is_unknown_not_zero(self):
        result = self.evaluate(
            [self.evidence("telemetry", metadata={"telemetry_present": True})]
        )
        self.assertEqual(result["result_state"], "UNKNOWN_NO_EXPLICIT_SELECTION")
        self.assertFalse(
            result["source_manifest"]["projection"][
                "missing_selection_interpreted_as_zero_or_negative"
            ]
        )

    def test_cross_domain_evidence_is_isolated(self):
        evidence = [
            self.evidence("gi", domain="GI", selection="GI_SELECTED"),
            self.evidence("ch", domain="CH", selection="CH_HELD"),
        ]
        self.assertEqual(self.evaluate(evidence, domain="GI")["selection"], "GI_SELECTED")
        self.assertEqual(self.evaluate(evidence, domain="CH")["selection"], "CH_HELD")

    def test_exact_duplicate_evidence_id_deduplicates(self):
        item = self.evidence("dup", selection="HELD")
        result = self.evaluate([item, dict(item)])
        self.assertEqual(len(result["selection_evidence"]), 1)
        self.assertEqual(result["target_evidence_count"], 1)

    def test_conflicting_duplicate_evidence_id_rejects(self):
        first = self.evidence("dup-conflict", selection="HELD")
        second = dict(first)
        second["selection"] = "SELECTED"
        with self.assertRaisesRegex(ValueError, "conflicting duplicate evidence_id"):
            self.evaluate([first, second])

    def test_reordered_request_deduplicates_deterministically(self):
        early = self.evidence(
            "a",
            selection="HELD",
            observed_at="2026-09-17T10:00:00-05:00",
        )
        later = self.evidence(
            "b",
            selection="SELECTED",
            observed_at="2026-09-17T16:18:00-05:00",
        )
        first = self.evaluate([later, early])
        second = self.evaluate([early, later])
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["selected_selection_evidence_id"], "b")

    def test_contradictory_explicit_selection_is_preserved(self):
        result = self.evaluate(
            [
                self.evidence(
                    "early",
                    selection="HELD",
                    observed_at="2026-09-17T10:00:00-05:00",
                ),
                self.evidence(
                    "later",
                    selection="SELECTED",
                    observed_at="2026-09-17T16:18:00-05:00",
                ),
            ]
        )
        self.assertTrue(result["selection_contradiction_present"])
        self.assertEqual(result["explicit_selection_values"], ["HELD", "SELECTED"])
        self.assertEqual(result["selection"], "SELECTED")
        self.assertFalse(
            result["source_manifest"]["projection"]["contradictions_collapsed"]
        )

    def test_structured_source_native_selection_is_preserved(self):
        value = {"domain": "GI", "state": "HELD", "confidence": "source-native"}
        result = self.evaluate([self.evidence("structured", selection=value)])
        self.assertEqual(result["selection"], value)

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        evidence = [self.evidence("tamper", selection="HELD")]
        kwargs = {
            "relation_id": self.relation_id,
            "domain_key": "GI",
            "horizon_kind": "current",
            "selection_evidence": evidence,
        }
        first = self.engine.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE selection_orthogonality_evaluations
                SET selection_json='"SELECTED"'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("selection_mismatch", verification["errors"])
        with self.assertRaisesRegex(RuntimeError, "readback verification failed"):
            self.engine.evaluate(**kwargs)

    def test_later_selection_creates_new_receipt_preserving_prior(self):
        early = self.evidence(
            "early",
            selection="HELD",
            observed_at="2026-09-17T10:00:00-05:00",
        )
        first = self.evaluate([early])
        later = self.evidence(
            "later",
            selection="SELECTED",
            observed_at="2026-09-17T16:18:00-05:00",
        )
        second = self.evaluate([early, later])
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["selection"], "HELD")
        self.assertEqual(second["selection"], "SELECTED")
        self.assertTrue(self.engine.verify_evaluation(first["evaluation_id"])["ok"])
        self.assertTrue(self.engine.verify_evaluation(second["evaluation_id"])["ok"])

    def test_authority_and_native_error_identity_are_stable(self):
        self.assertEqual(PRIMARY_AUTHORITY_LAW, "AUTH-024")
        self.assertIn("AUTH-009", AUTHORITY_LAWS)
        self.assertIn("AUTH-040", AUTHORITY_LAWS)
        result = self.evaluate(
            [self.evidence("authority", selection="HELD")]
        )
        self.assertTrue(
            result["metadata"]["inspectable_depth_orthogonal_to_selection"]
        )
        self.assertFalse(
            result["metadata"]["evaluation_mutates_formal_selection"]
        )
        self.assertFalse(
            result["metadata"]["transaction_149_enactment_orthogonality_implemented_here"]
        )
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                domain_key="",
                horizon_kind="current",
                selection_evidence=[],
            )


if __name__ == "__main__":
    unittest.main()
