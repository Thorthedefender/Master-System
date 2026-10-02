import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relationship_enactment_channel import (
    AUTHORITY_LAWS,
    CHANNEL,
    ERROR,
    FORMAL_CONTEXT_KEYS,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
    RelationshipEnactmentChannelEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class RelationshipEnactmentChannelEngineTests(unittest.TestCase):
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
        self.engine = RelationshipEnactmentChannelEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def evidence(
        evidence_id,
        *,
        relationship_enactment=None,
        formal_context=None,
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
            "formal_context": formal_context or {},
            "metadata": metadata or {},
        }
        if relationship_enactment is not None:
            item["relationship_enactment"] = relationship_enactment
        return item

    def evaluate(self, evidence, *, horizon="current"):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            horizon_kind=horizon,
            relationship_evidence=evidence,
        )

    def test_partner_behavior_can_resolve_while_formal_selection_unestablished(self):
        before = self.store.state(self.relation_id)
        result = self.evaluate(
            [
                self.evidence(
                    "partner-behavior",
                    relationship_enactment="PRESENT",
                    formal_context={
                        "relationship_system": "CONTINUING",
                        "formal_selection": "UNESTABLISHED",
                        "relationship_title": "UNESTABLISHED",
                    },
                )
            ]
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["channel"], CHANNEL)
        self.assertEqual(result["relationship_enactment"], "PRESENT")
        self.assertEqual(
            result["formal_context"]["formal_selection"],
            "UNESTABLISHED",
        )
        self.assertEqual(
            result["result_state"],
            "RELATIONSHIP_ENACTMENT_CHANNEL_RESOLVED",
        )
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertTrue(result["verification"]["ok"])

    def test_relationship_enactment_does_not_generate_formal_selection(self):
        result = self.evaluate(
            [
                self.evidence(
                    "enactment-only",
                    relationship_enactment="PRESENT",
                    formal_context={"formal_selection": "UNESTABLISHED"},
                )
            ]
        )
        self.assertEqual(result["relationship_enactment"], "PRESENT")
        self.assertFalse(
            result["source_manifest"]["projection"][
                "relationship_enactment_infers_formal_selection"
            ]
        )
        self.assertFalse(result["formal_selection_mutated"])

    def test_formal_selection_does_not_generate_relationship_enactment(self):
        result = self.evaluate(
            [
                self.evidence(
                    "formal-only",
                    formal_context={"formal_selection": "SELECTED"},
                )
            ]
        )
        self.assertIsNone(result["relationship_enactment"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "formal_selection_infers_relationship_enactment"
            ]
        )

    def test_relationship_title_does_not_generate_relationship_enactment(self):
        result = self.evaluate(
            [
                self.evidence(
                    "title-only",
                    formal_context={"relationship_title": "PARTNER"},
                )
            ]
        )
        self.assertIsNone(result["relationship_enactment"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "relationship_title_infers_relationship_enactment"
            ]
        )

    def test_relationship_enactment_does_not_generate_relationship_title(self):
        result = self.evaluate(
            [
                self.evidence(
                    "enactment-no-title",
                    relationship_enactment="PRESENT",
                    formal_context={"relationship_title": "UNESTABLISHED"},
                )
            ]
        )
        self.assertFalse(
            result["source_manifest"]["projection"][
                "relationship_enactment_infers_relationship_title"
            ]
        )
        self.assertFalse(result["relationship_title_mutated"])

    def test_relationship_system_does_not_generate_relationship_enactment(self):
        result = self.evaluate(
            [
                self.evidence(
                    "system-only",
                    formal_context={"relationship_system": "CONTINUING"},
                )
            ]
        )
        self.assertIsNone(result["relationship_enactment"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "relationship_system_infers_relationship_enactment"
            ]
        )

    def test_relationship_enactment_does_not_redefine_relationship_system(self):
        result = self.evaluate(
            [
                self.evidence(
                    "system-boundary",
                    relationship_enactment="PRESENT",
                    formal_context={"relationship_system": "CONTINUING"},
                )
            ]
        )
        self.assertFalse(
            result["source_manifest"]["projection"][
                "relationship_enactment_redefines_relationship_system"
            ]
        )
        self.assertFalse(result["relationship_system_mutated"])

    def test_behavioral_selection_and_rich_behavior_do_not_create_formal_selection(self):
        result = self.evaluate(
            [
                self.evidence(
                    "rich-behavior",
                    relationship_enactment="PRESENT",
                    formal_context={"formal_selection": "UNESTABLISHED"},
                    metadata={
                        "behavioral_selection": 0.91,
                        "ordinary_life_integration": "HIGH",
                        "partner_shaped_behavior": True,
                    },
                )
            ]
        )
        projection = result["source_manifest"]["projection"]
        self.assertFalse(
            projection["behavioral_selection_infers_relationship_enactment"]
        )
        self.assertFalse(projection["rich_relational_behavior_infers_formal_selection"])

    def test_observed_shadow_state_does_not_generate_relationship_enactment(self):
        result = self.evaluate(
            [
                self.evidence(
                    "shadow",
                    metadata={
                        "REL_process_observed": True,
                        "REL_shadow": True,
                        "LOVE_observed": True,
                    },
                )
            ]
        )
        self.assertIsNone(result["relationship_enactment"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "observed_or_shadow_state_infers_relationship_enactment"
            ]
        )

    def test_actor_romantic_and_physical_enactment_do_not_generate_e_rel(self):
        result = self.evaluate(
            [
                self.evidence(
                    "other-enactment",
                    metadata={
                        "E_R_Thor": "PRESENT",
                        "E_R_Els": "PRESENT",
                        "E_R_Mutual": "PRESENT",
                        "E_R_phys": "PRESENT",
                    },
                )
            ]
        )
        projection = result["source_manifest"]["projection"]
        self.assertIsNone(result["relationship_enactment"])
        self.assertFalse(
            projection["actor_romantic_enactment_infers_relationship_enactment"]
        )
        self.assertFalse(
            projection["physical_enactment_infers_relationship_enactment"]
        )

    def test_consent_does_not_generate_e_rel_and_e_rel_does_not_generate_consent(self):
        result = self.evaluate(
            [
                self.evidence(
                    "consent",
                    relationship_enactment="PRESENT",
                    metadata={"consent": "OPEN"},
                )
            ]
        )
        projection = result["source_manifest"]["projection"]
        self.assertFalse(
            projection["consent_infers_relationship_enactment"]
        )
        self.assertFalse(projection["relationship_enactment_infers_consent"])
        self.assertFalse(result["consent_mutated"])

    def test_current_and_historical_relationship_channels_are_separate(self):
        evidence = [
            self.evidence(
                "historical",
                relationship_enactment="HISTORICAL_PRESENT",
                formal_context={"formal_selection": "UNESTABLISHED"},
                horizon="historical",
                observed_at="2025-09-23T16:18:00-05:00",
            ),
            self.evidence(
                "current",
                relationship_enactment="CURRENT_PRESENT",
                formal_context={"formal_selection": "UNESTABLISHED"},
                observed_at="2026-09-23T16:18:00-05:00",
            ),
        ]
        current = self.evaluate(evidence, horizon="current")
        historical = self.evaluate(evidence, horizon="historical")
        self.assertEqual(
            current["relationship_enactment"],
            "CURRENT_PRESENT",
        )
        self.assertEqual(
            historical["relationship_enactment"],
            "HISTORICAL_PRESENT",
        )
        self.assertFalse(
            current["source_manifest"]["projection"][
                "historical_relationship_enactment_promoted_to_current"
            ]
        )

    def test_empty_evidence_is_unknown(self):
        result = self.evaluate([])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_RELATIONSHIP_ENACTMENT_EVIDENCE",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(result["formal_context"], {})

    def test_formal_context_only_is_unknown_not_zero(self):
        result = self.evaluate(
            [
                self.evidence(
                    "context-only",
                    formal_context={
                        "relationship_system": "CONTINUING",
                        "formal_selection": "UNESTABLISHED",
                    },
                )
            ]
        )
        self.assertIsNone(result["relationship_enactment"])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_EXPLICIT_RELATIONSHIP_ENACTMENT",
        )
        self.assertFalse(
            result["source_manifest"]["projection"][
                "missing_relationship_enactment_interpreted_as_zero_or_negative"
            ]
        )

    def test_exact_duplicate_evidence_id_deduplicates(self):
        item = self.evidence(
            "dup",
            relationship_enactment="PRESENT",
            formal_context={"formal_selection": "UNESTABLISHED"},
        )
        result = self.evaluate([item, dict(item)])
        self.assertEqual(len(result["relationship_evidence"]), 1)
        self.assertEqual(result["target_evidence_count"], 1)

    def test_conflicting_duplicate_evidence_id_rejects(self):
        first = self.evidence(
            "dup-conflict",
            relationship_enactment="HELD",
        )
        second = dict(first)
        second["relationship_enactment"] = "PRESENT"
        with self.assertRaisesRegex(
            ValueError,
            "conflicting duplicate evidence_id",
        ):
            self.evaluate([first, second])

    def test_reordered_request_deduplicates_deterministically(self):
        early = self.evidence(
            "a",
            relationship_enactment="HELD",
            formal_context={"formal_selection": "UNESTABLISHED"},
            observed_at="2026-09-23T10:00:00-05:00",
        )
        later = self.evidence(
            "b",
            relationship_enactment="PRESENT",
            formal_context={"formal_selection": "UNESTABLISHED"},
            observed_at="2026-09-23T16:18:00-05:00",
        )
        first = self.evaluate([later, early])
        second = self.evaluate([early, later])
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["selected_evidence_id"], "b")

    def test_contradictory_relationship_values_are_preserved(self):
        result = self.evaluate(
            [
                self.evidence(
                    "early",
                    relationship_enactment="HELD",
                    observed_at="2026-09-23T10:00:00-05:00",
                ),
                self.evidence(
                    "later",
                    relationship_enactment="PRESENT",
                    observed_at="2026-09-23T16:18:00-05:00",
                ),
            ]
        )
        self.assertTrue(result["relationship_contradiction_present"])
        self.assertEqual(
            result["explicit_relationship_values"],
            ["HELD", "PRESENT"],
        )
        self.assertEqual(result["relationship_enactment"], "PRESENT")
        self.assertFalse(
            result["source_manifest"]["projection"]["contradictions_collapsed"]
        )

    def test_structured_source_native_e_rel_is_preserved(self):
        value = {
            "state": "PRESENT",
            "class": "partner_behavior",
            "source_native": True,
        }
        result = self.evaluate(
            [
                self.evidence(
                    "structured",
                    relationship_enactment=value,
                    formal_context={"formal_selection": "UNESTABLISHED"},
                )
            ]
        )
        self.assertEqual(result["relationship_enactment"], value)

    def test_unsupported_formal_context_key_rejects(self):
        with self.assertRaisesRegex(ValueError, "unsupported formal_context key"):
            self.evaluate(
                [
                    self.evidence(
                        "unsupported",
                        relationship_enactment="PRESENT",
                        formal_context={"invented_partner_status": "YES"},
                    )
                ]
            )

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        evidence = [
            self.evidence(
                "tamper",
                relationship_enactment="HELD",
                formal_context={"formal_selection": "UNESTABLISHED"},
            )
        ]
        kwargs = {
            "relation_id": self.relation_id,
            "horizon_kind": "current",
            "relationship_evidence": evidence,
        }
        first = self.engine.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relationship_enactment_channel_evaluations
                SET relationship_enactment_json='"PRESENT"'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("relationship_enactment_mismatch", verification["errors"])
        with self.assertRaisesRegex(
            RuntimeError,
            "readback verification failed",
        ):
            self.engine.evaluate(**kwargs)

    def test_later_relationship_evidence_creates_new_receipt_preserving_prior(self):
        early = self.evidence(
            "early-receipt",
            relationship_enactment="HELD",
            formal_context={"formal_selection": "UNESTABLISHED"},
            observed_at="2026-09-23T10:00:00-05:00",
        )
        first = self.evaluate([early])
        later = self.evidence(
            "later-receipt",
            relationship_enactment="PRESENT",
            formal_context={"formal_selection": "UNESTABLISHED"},
            observed_at="2026-09-23T16:18:00-05:00",
        )
        second = self.evaluate([early, later])
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["relationship_enactment"], "HELD")
        self.assertEqual(second["relationship_enactment"], "PRESENT")
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.engine.verify_evaluation(second["evaluation_id"])["ok"]
        )

    def test_authority_scope_and_native_error_identity_are_stable(self):
        self.assertEqual(CHANNEL, "E_REL")
        self.assertEqual(
            FORMAL_CONTEXT_KEYS,
            ("relationship_system", "formal_selection", "relationship_title"),
        )
        self.assertEqual(PRIMARY_AUTHORITY_LAW, "AUTH-025")
        self.assertIn("AUTH-009", AUTHORITY_LAWS)
        self.assertIn("AUTH-040", AUTHORITY_LAWS)
        result = self.evaluate(
            [
                self.evidence(
                    "authority",
                    relationship_enactment="PRESENT",
                    formal_context={"formal_selection": "UNESTABLISHED"},
                )
            ]
        )
        self.assertEqual(
            result["metadata"]["formal_selection_authority_law"],
            "AUTH-040",
        )
        self.assertFalse(result["metadata"]["evaluation_mutates_formal_selection"])
        self.assertFalse(result["metadata"]["evaluation_mutates_physical_enactment"])
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                horizon_kind="current",
                relationship_evidence=[],
            )


if __name__ == "__main__":
    unittest.main()
