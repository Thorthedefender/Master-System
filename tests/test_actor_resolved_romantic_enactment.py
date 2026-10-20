import tempfile
import unittest
from pathlib import Path

from services.relational.msc_actor_resolved_romantic_enactment import (
    ACTOR_LANES,
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    RESERVED_LATER_CHANNELS,
    SCHEMA,
    ActorResolvedRomanticEnactmentEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class ActorResolvedRomanticEnactmentEngineTests(unittest.TestCase):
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
        self.engine = ActorResolvedRomanticEnactmentEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def evidence(
        evidence_id,
        *,
        horizon="current",
        actor_enactment=None,
        observed_at=None,
        metadata=None,
        domain="R",
    ):
        return {
            "evidence_id": evidence_id,
            "domain_key": domain,
            "horizon_kind": horizon,
            "source_ref": "fixture:" + evidence_id,
            "source_tier": "tier1",
            "source_identity": "source:" + evidence_id,
            "observed_at": observed_at or "2026-09-23T16:18:00-05:00",
            "actor_enactment": actor_enactment or {},
            "metadata": metadata or {},
        }

    def evaluate(self, evidence, *, horizon="current"):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            horizon_kind=horizon,
            actor_evidence=evidence,
        )

    def test_thor_romantic_action_counterpart_unread_keeps_other_lanes_unknown(self):
        before = self.store.state(self.relation_id)
        result = self.evaluate(
            [
                self.evidence(
                    "romantic-sticker",
                    actor_enactment={"E_R_Thor": "PRESENT"},
                    metadata={"counterpart_exposure": "UNREAD"},
                )
            ]
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["e_r_thor"], "PRESENT")
        self.assertIsNone(result["e_r_els"])
        self.assertIsNone(result["e_r_mutual"])
        self.assertEqual(
            result["actor_statuses"]["E_R_Els"],
            "UNKNOWN_NO_EXPLICIT_ACTOR_ENACTMENT",
        )
        self.assertEqual(
            result["actor_statuses"]["E_R_Mutual"],
            "UNKNOWN_NO_EXPLICIT_ACTOR_ENACTMENT",
        )
        projection = result["source_manifest"]["projection"]
        self.assertFalse(projection["counterpart_unread_infers_els"])
        self.assertFalse(projection["counterpart_unread_infers_mutual"])
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertTrue(result["verification"]["ok"])

    def test_els_actor_lane_can_be_explicit_independently(self):
        result = self.evaluate(
            [self.evidence("els", actor_enactment={"E_R_Els": "PRESENT"})]
        )
        self.assertIsNone(result["e_r_thor"])
        self.assertEqual(result["e_r_els"], "PRESENT")
        self.assertIsNone(result["e_r_mutual"])

    def test_thor_and_els_do_not_imply_mutual(self):
        result = self.evaluate(
            [
                self.evidence(
                    "thor",
                    actor_enactment={"E_R_Thor": "PRESENT"},
                    observed_at="2026-09-23T10:00:00-05:00",
                ),
                self.evidence(
                    "els",
                    actor_enactment={"E_R_Els": "PRESENT"},
                    observed_at="2026-09-23T11:00:00-05:00",
                ),
            ]
        )
        self.assertEqual(result["e_r_thor"], "PRESENT")
        self.assertEqual(result["e_r_els"], "PRESENT")
        self.assertIsNone(result["e_r_mutual"])
        self.assertFalse(
            result["source_manifest"]["projection"]["thor_plus_els_infers_mutual"]
        )

    def test_explicit_mutual_lane_is_preserved_without_backfill(self):
        result = self.evaluate(
            [
                self.evidence(
                    "mutual",
                    actor_enactment={"E_R_Mutual": "PRESENT"},
                )
            ]
        )
        self.assertIsNone(result["e_r_thor"])
        self.assertIsNone(result["e_r_els"])
        self.assertEqual(result["e_r_mutual"], "PRESENT")
        self.assertFalse(
            result["source_manifest"]["projection"][
                "mutual_backfills_thor_or_els"
            ]
        )

    def test_generic_enactment_metadata_does_not_create_actor_lane(self):
        result = self.evaluate(
            [
                self.evidence(
                    "generic",
                    metadata={"enactment": "PRESENT"},
                )
            ]
        )
        self.assertTrue(all(v is None for v in result["actor_states"].values()))
        self.assertFalse(
            result["source_manifest"]["projection"][
                "generic_enactment_infers_actor_lane"
            ]
        )

    def test_depth_valence_and_selection_do_not_create_actor_lane(self):
        result = self.evaluate(
            [
                self.evidence(
                    "other-axes",
                    metadata={
                        "inspectable_depth": "TRACE_DIAGNOSTIC",
                        "state_valence": "POSITIVE",
                        "behavioral_selection": 0.9,
                        "formal_selection": "SELECTED",
                    },
                )
            ]
        )
        projection = result["source_manifest"]["projection"]
        self.assertTrue(all(v is None for v in result["actor_states"].values()))
        self.assertFalse(projection["inspectable_depth_infers_actor_lane"])
        self.assertFalse(projection["state_valence_infers_actor_lane"])
        self.assertFalse(projection["selection_infers_actor_lane"])

    def test_consent_action_reciprocity_title_and_morphology_do_not_create_actor_lane(self):
        result = self.evaluate(
            [
                self.evidence(
                    "context",
                    metadata={
                        "consent": "OPEN",
                        "action_rung": "R6",
                        "reciprocity": 5,
                        "relationship_title": "PARTNER",
                        "observed_morphology": "ROMANTIC_SHADOW",
                    },
                )
            ]
        )
        projection = result["source_manifest"]["projection"]
        self.assertTrue(all(v is None for v in result["actor_states"].values()))
        self.assertFalse(projection["consent_infers_actor_lane"])
        self.assertFalse(projection["action_rung_infers_actor_lane"])
        self.assertFalse(projection["reciprocity_infers_actor_lane"])
        self.assertFalse(projection["relationship_title_infers_actor_lane"])
        self.assertFalse(projection["observed_morphology_infers_actor_lane"])

    def test_current_and_historical_actor_lanes_are_separate(self):
        evidence = [
            self.evidence(
                "historical",
                horizon="historical",
                actor_enactment={"E_R_Thor": "HISTORICAL_PRESENT"},
                observed_at="2025-09-23T16:18:00-05:00",
            ),
            self.evidence(
                "current",
                actor_enactment={"E_R_Thor": "CURRENT_PRESENT"},
                observed_at="2026-09-23T16:18:00-05:00",
            ),
        ]
        current = self.evaluate(evidence, horizon="current")
        historical = self.evaluate(evidence, horizon="historical")
        self.assertEqual(current["e_r_thor"], "CURRENT_PRESENT")
        self.assertEqual(historical["e_r_thor"], "HISTORICAL_PRESENT")
        self.assertFalse(
            current["source_manifest"]["projection"][
                "historical_actor_enactment_promoted_to_current"
            ]
        )

    def test_empty_evidence_is_unknown(self):
        result = self.evaluate([])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_ACTOR_ENACTMENT_EVIDENCE",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")

    def test_matching_actor_free_evidence_is_unknown_not_zero(self):
        result = self.evaluate(
            [self.evidence("actor-free", metadata={"romantic_action": True})]
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_EXPLICIT_ACTOR_ENACTMENT",
        )
        self.assertTrue(all(v is None for v in result["actor_states"].values()))
        self.assertFalse(
            result["source_manifest"]["projection"][
                "missing_actor_lane_interpreted_as_zero_or_negative"
            ]
        )

    def test_exact_duplicate_evidence_id_deduplicates(self):
        item = self.evidence(
            "dup",
            actor_enactment={"E_R_Thor": "PRESENT"},
        )
        result = self.evaluate([item, dict(item)])
        self.assertEqual(len(result["actor_evidence"]), 1)
        self.assertEqual(result["target_evidence_count"], 1)

    def test_conflicting_duplicate_evidence_id_rejects(self):
        first = self.evidence(
            "dup-conflict",
            actor_enactment={"E_R_Thor": "PRESENT"},
        )
        second = dict(first)
        second["actor_enactment"] = {"E_R_Thor": "HELD"}
        with self.assertRaisesRegex(
            ValueError,
            "conflicting duplicate evidence_id",
        ):
            self.evaluate([first, second])

    def test_reordered_request_deduplicates_deterministically(self):
        early = self.evidence(
            "a",
            actor_enactment={"E_R_Thor": "HELD"},
            observed_at="2026-09-23T10:00:00-05:00",
        )
        later = self.evidence(
            "b",
            actor_enactment={"E_R_Thor": "PRESENT"},
            observed_at="2026-09-23T16:18:00-05:00",
        )
        first = self.evaluate([later, early])
        second = self.evaluate([early, later])
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(
            first["selected_evidence_ids"]["E_R_Thor"],
            "b",
        )

    def test_contradictory_thor_values_are_preserved(self):
        result = self.evaluate(
            [
                self.evidence(
                    "early",
                    actor_enactment={"E_R_Thor": "HELD"},
                    observed_at="2026-09-23T10:00:00-05:00",
                ),
                self.evidence(
                    "later",
                    actor_enactment={"E_R_Thor": "PRESENT"},
                    observed_at="2026-09-23T16:18:00-05:00",
                ),
            ]
        )
        self.assertTrue(result["contradictions"]["E_R_Thor"])
        self.assertEqual(
            result["explicit_values"]["E_R_Thor"],
            ["HELD", "PRESENT"],
        )
        self.assertEqual(result["e_r_thor"], "PRESENT")
        self.assertFalse(
            result["source_manifest"]["projection"]["contradictions_collapsed"]
        )

    def test_structured_source_native_actor_value_is_preserved(self):
        value = {
            "state": "PRESENT",
            "modality": "sticker",
            "source_native": True,
        }
        result = self.evaluate(
            [
                self.evidence(
                    "structured",
                    actor_enactment={"E_R_Thor": value},
                )
            ]
        )
        self.assertEqual(result["e_r_thor"], value)

    def test_reserved_physical_and_relationship_channels_reject(self):
        for channel in RESERVED_LATER_CHANNELS:
            with self.subTest(channel=channel):
                with self.assertRaisesRegex(
                    ValueError,
                    "unsupported actor enactment channel",
                ):
                    self.evaluate(
                        [
                            self.evidence(
                                "reserved-" + channel,
                                actor_enactment={channel: "PRESENT"},
                            )
                        ]
                    )

    def test_non_romantic_domain_rejects(self):
        with self.assertRaisesRegex(ValueError, "requires domain_key R"):
            self.evaluate(
                [
                    self.evidence(
                        "sexual",
                        domain="S",
                        actor_enactment={"E_R_Thor": "PRESENT"},
                    )
                ]
            )

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        evidence = [
            self.evidence(
                "tamper",
                actor_enactment={"E_R_Thor": "HELD"},
            )
        ]
        kwargs = {
            "relation_id": self.relation_id,
            "horizon_kind": "current",
            "actor_evidence": evidence,
        }
        first = self.engine.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE actor_romantic_enactment_evaluations
                SET actor_states_json='{"E_R_Els":null,"E_R_Mutual":null,"E_R_Thor":"PRESENT"}'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(
            first["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn("actor_states_mismatch", verification["errors"])
        with self.assertRaisesRegex(
            RuntimeError,
            "readback verification failed",
        ):
            self.engine.evaluate(**kwargs)

    def test_later_actor_evidence_creates_new_receipt_preserving_prior(self):
        early = self.evidence(
            "early",
            actor_enactment={"E_R_Thor": "HELD"},
            observed_at="2026-09-23T10:00:00-05:00",
        )
        first = self.evaluate([early])
        later = self.evidence(
            "later",
            actor_enactment={"E_R_Thor": "PRESENT"},
            observed_at="2026-09-23T16:18:00-05:00",
        )
        second = self.evaluate([early, later])
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["e_r_thor"], "HELD")
        self.assertEqual(second["e_r_thor"], "PRESENT")
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.engine.verify_evaluation(second["evaluation_id"])["ok"]
        )

    def test_authority_scope_and_native_error_identity_are_stable(self):
        self.assertEqual(ACTOR_LANES, ("E_R_Thor", "E_R_Els", "E_R_Mutual"))
        self.assertEqual(PRIMARY_AUTHORITY_LAW, "AUTH-025")
        self.assertIn("AUTH-009", AUTHORITY_LAWS)
        self.assertIn("AUTH-024", AUTHORITY_LAWS)
        self.assertIn("AUTH-040", AUTHORITY_LAWS)
        result = self.evaluate(
            [
                self.evidence(
                    "authority",
                    actor_enactment={"E_R_Thor": "PRESENT"},
                )
            ]
        )
        self.assertFalse(
            result["metadata"]["physical_enactment_channel_implemented_here"]
        )
        self.assertFalse(
            result["metadata"][
                "relationship_enactment_channel_implemented_here"
            ]
        )
        self.assertFalse(result["metadata"]["evaluation_mutates_generic_enactment"])
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                horizon_kind="current",
                actor_evidence=[],
            )

    def test_latest_projection_is_independent_per_actor_lane(self):
        result = self.evaluate(
            [
                self.evidence(
                    "thor-early",
                    actor_enactment={"E_R_Thor": "HELD"},
                    observed_at="2026-09-23T10:00:00-05:00",
                ),
                self.evidence(
                    "els",
                    actor_enactment={"E_R_Els": "PRESENT"},
                    observed_at="2026-09-23T11:00:00-05:00",
                ),
                self.evidence(
                    "thor-later",
                    actor_enactment={"E_R_Thor": "PRESENT"},
                    observed_at="2026-09-23T12:00:00-05:00",
                ),
            ]
        )
        self.assertEqual(result["e_r_thor"], "PRESENT")
        self.assertEqual(result["e_r_els"], "PRESENT")
        self.assertIsNone(result["e_r_mutual"])
        self.assertEqual(
            result["selected_evidence_ids"],
            {
                "E_R_Thor": "thor-later",
                "E_R_Els": "els",
                "E_R_Mutual": None,
            },
        )


if __name__ == "__main__":
    unittest.main()
