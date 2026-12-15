import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_growth_candidate_competition import (
    ERROR,
    SCHEMA,
    GrowthCandidateCompetitionEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class GrowthCandidateCompetitionEngineTests(unittest.TestCase):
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
        self.engine = GrowthCandidateCompetitionEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def candidate(
        *,
        candidate_id="candidate-1",
        title="Hold operating point / measure -> match-hold -> measure",
        status="INTEGRATION",
        source_score=19,
        components=None,
        sirius=True,
        sirius_refs=None,
        sirius_summary=(
            "Filtered for independent Thor benefit and no relationship probing."
        ),
        selection_basis=(
            "Explicit waking carry-forward with strong independent Thor value."
        ),
        action=(
            "Maintain operating point, observe, match/hold, and measure."
        ),
        source_ref="C02/C03:sept13-candidate-competition",
        source_tier="tier1",
        source_horizon="2026-09-13T08:00:00-05:00",
        observed_at="2026-09-13T07:55:00-05:00",
        historical=False,
        contradictory=False,
        summary="Candidate entered explicit objective comparison.",
    ):
        return {
            "candidate_id": candidate_id,
            "title": title,
            "candidate_status": status,
            "action_description": action,
            "selection_basis": selection_basis,
            "source_score": source_score,
            "score_components": components,
            "sirius_eligible": sirius,
            "sirius_result_refs": sirius_refs or ["C02/C03:sirius-sustainability"],
            "sirius_summary": sirius_summary,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
            "source_quote_or_summary": summary,
            "observed_at": observed_at,
            "historical": historical,
            "contradictory": contradictory,
        }

    @classmethod
    def sept13_candidates(cls):
        return [
            cls.candidate(
                candidate_id="hold-operating-point",
                source_score=19,
                components={
                    "current_relevance": 5,
                    "independent_thor_value": 5,
                    "evidence_strength": 5,
                    "actionability": 5,
                    "relationship_probing_risk": 1,
                },
            ),
            cls.candidate(
                candidate_id="epistemic-bias-lockout",
                title=(
                    "Epistemic bias lockout / keep desire separate from evidence"
                ),
                status="MAINTENANCE_INTEGRATION",
                source_score=17,
                components=None,
                selection_basis=(
                    "Preserve desired outcome as separate from observed evidence."
                ),
                source_ref="C02/C03:sept13-epistemic",
                observed_at="2026-09-13T07:56:00-05:00",
            ),
            cls.candidate(
                candidate_id="localize-negatives",
                title="Localize new negatives instead of globalizing the system",
                status="WATCH_INTEGRATION",
                source_score=15,
                components=None,
                selection_basis=(
                    "Route local negatives locally instead of whole-system collapse."
                ),
                source_ref="C02/C03:sept13-localize",
                observed_at="2026-09-13T07:57:00-05:00",
            ),
        ]

    def evaluate(
        self,
        *,
        candidates=None,
        run_context="MORNING",
        horizon="2026-09-13T08:00:00-05:00",
    ):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            run_context=run_context,
            state_horizon=horizon,
            candidates=(
                self.sept13_candidates()
                if candidates is None
                else candidates
            ),
        )

    def test_schema_and_owner_are_explicit(self):
        result = self.evaluate()
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["owner"],
            "Decision Engine/Objective Selector",
        )

    def test_sept13_fixture_selects_hold_operating_point(self):
        result = self.evaluate()
        self.assertEqual(
            result["result_state"],
            "CANDIDATE_OBJECTIVE_SELECTED",
        )
        self.assertEqual(result["status"], "SELECTED")
        self.assertEqual(
            result["selected_candidate_id"],
            "hold-operating-point",
        )
        self.assertEqual(result["selected_score"], 19)
        self.assertTrue(result["verification"]["ok"])

    def test_sept13_ranking_is_19_17_15(self):
        result = self.evaluate()
        self.assertEqual(
            [item["score"] for item in result["ranking"]],
            [19, 17, 15],
        )

    def test_sept13_statuses_are_preserved(self):
        result = self.evaluate()
        ranking = result["ranking"]
        self.assertEqual(ranking[0]["candidate_status"], "INTEGRATION")
        self.assertEqual(
            ranking[1]["candidate_status"],
            "MAINTENANCE_INTEGRATION",
        )
        self.assertEqual(
            ranking[2]["candidate_status"],
            "WATCH_INTEGRATION",
        )

    def test_sept13_winner_title_is_preserved(self):
        result = self.evaluate()
        self.assertEqual(
            result["selected_candidate_title"],
            "Hold operating point / measure -> match-hold -> measure",
        )

    def test_sept13_winner_basis_is_preserved(self):
        result = self.evaluate()
        self.assertIn(
            "waking carry-forward",
            result["result"]["selected_selection_basis"],
        )

    def test_canonical_formula_validates_19(self):
        result = self.evaluate(
            candidates=[
                self.candidate(
                    components={
                        "current_relevance": 5,
                        "independent_thor_value": 5,
                        "evidence_strength": 5,
                        "actionability": 5,
                        "relationship_probing_risk": 1,
                    },
                    source_score=19,
                )
            ]
        )
        candidate = result["candidates"][0]
        self.assertEqual(candidate["computed_score"], 19)
        self.assertTrue(candidate["score_matches_components"])
        self.assertFalse(candidate["score_conflict"])

    def test_formula_uses_relationship_probing_risk_as_subtraction(self):
        result = self.evaluate(
            candidates=[
                self.candidate(
                    components={
                        "current_relevance": 4,
                        "independent_thor_value": 4,
                        "evidence_strength": 4,
                        "actionability": 4,
                        "relationship_probing_risk": 3,
                    },
                    source_score=13,
                )
            ]
        )
        self.assertEqual(result["candidates"][0]["computed_score"], 13)

    def test_source_score_without_components_is_replayable(self):
        result = self.evaluate(
            candidates=[
                self.candidate(
                    source_score=17,
                    components=None,
                )
            ]
        )
        candidate = result["candidates"][0]
        self.assertEqual(candidate["source_score"], 17)
        self.assertIsNone(candidate["computed_score"])
        self.assertIsNone(candidate["score_matches_components"])
        self.assertEqual(
            result["result_state"],
            "CANDIDATE_OBJECTIVE_SELECTED",
        )

    def test_missing_components_are_not_invented(self):
        result = self.evaluate(
            candidates=[self.candidate(components=None)]
        )
        self.assertFalse(
            result["metadata"]["missing_components_are_invented"]
        )
        self.assertIsNone(
            result["candidates"][0]["score_components"]
        )

    def test_component_score_mismatch_is_contradiction(self):
        result = self.evaluate(
            candidates=[
                self.candidate(
                    source_score=18,
                    components={
                        "current_relevance": 5,
                        "independent_thor_value": 5,
                        "evidence_strength": 5,
                        "actionability": 5,
                        "relationship_probing_risk": 1,
                    },
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "CONTRADICTORY_CANDIDATE_COMPETITION",
        )
        self.assertEqual(
            result["status"],
            "CONTRADICTION_PRESERVED",
        )
        self.assertEqual(result["contradictory_candidate_count"], 1)
        self.assertIsNone(result["selected_candidate_id"])

    def test_explicit_candidate_contradiction_blocks_selection(self):
        result = self.evaluate(
            candidates=[self.candidate(contradictory=True)]
        )
        self.assertEqual(
            result["result_state"],
            "CONTRADICTORY_CANDIDATE_COMPETITION",
        )
        self.assertIsNone(result["selected_candidate_id"])

    def test_no_candidates_is_explicit_no_data(self):
        result = self.evaluate(candidates=[])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_CANDIDATE_COMPETITION_DATA",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(result["selected_candidate_id"])

    def test_historical_only_candidates_do_not_select_live_winner(self):
        result = self.evaluate(
            candidates=[self.candidate(historical=True)]
        )
        self.assertEqual(
            result["result_state"],
            "HISTORICAL_CANDIDATE_COMPETITION_RECEIPT_ONLY",
        )
        self.assertEqual(result["status"], "HISTORICAL_ONLY")
        self.assertIsNone(result["selected_candidate_id"])

    def test_historical_high_score_does_not_beat_live_candidate(self):
        result = self.evaluate(
            candidates=[
                self.candidate(
                    candidate_id="historical",
                    source_score=20,
                    historical=True,
                    observed_at="2026-09-12T20:00:00-05:00",
                ),
                self.candidate(
                    candidate_id="live",
                    source_score=10,
                    source_ref="C02/C03:live",
                ),
            ]
        )
        self.assertEqual(result["selected_candidate_id"], "live")
        self.assertEqual(result["selected_score"], 10)

    def test_unknown_sirius_state_keeps_competition_unresolved(self):
        result = self.evaluate(
            candidates=[self.candidate(sirius=None)]
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_CANDIDATE_COMPETITION",
        )
        self.assertEqual(result["status"], "UNKNOWN_PARTIAL_DATA")
        self.assertEqual(result["unresolved_candidate_count"], 1)
        self.assertIsNone(result["selected_candidate_id"])

    def test_missing_score_for_sirius_eligible_candidate_is_unresolved(self):
        result = self.evaluate(
            candidates=[self.candidate(source_score=None, sirius=True)]
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_CANDIDATE_COMPETITION",
        )
        self.assertEqual(result["unresolved_candidate_count"], 1)

    def test_sirius_failed_candidate_is_excluded(self):
        result = self.evaluate(
            candidates=[
                self.candidate(
                    candidate_id="failed",
                    source_score=20,
                    sirius=False,
                ),
                self.candidate(
                    candidate_id="eligible",
                    source_score=10,
                    source_ref="C02/C03:eligible",
                ),
            ]
        )
        self.assertEqual(result["selected_candidate_id"], "eligible")
        self.assertEqual(result["eligible_candidate_count"], 1)

    def test_sirius_failed_candidate_does_not_require_score(self):
        result = self.evaluate(
            candidates=[
                self.candidate(
                    candidate_id="failed",
                    source_score=None,
                    sirius=False,
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "NO_SIRIUS_ELIGIBLE_CANDIDATE",
        )
        self.assertEqual(result["unresolved_candidate_count"], 0)

    def test_all_sirius_failed_yields_no_eligible_candidate(self):
        result = self.evaluate(
            candidates=[
                self.candidate(
                    candidate_id="a",
                    sirius=False,
                ),
                self.candidate(
                    candidate_id="b",
                    sirius=False,
                    source_ref="C02/C03:b",
                ),
            ]
        )
        self.assertEqual(
            result["result_state"],
            "NO_SIRIUS_ELIGIBLE_CANDIDATE",
        )
        self.assertEqual(result["status"], "NO_OP")
        self.assertIsNone(result["selected_candidate_id"])

    def test_sirius_is_consumed_not_adjudicated(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"]["sirius_tests_adjudicated_here"]
        )
        self.assertFalse(result["result"]["sirius_tests_adjudicated"])

    def test_sirius_owner_transactions_are_frozen(self):
        self.assertEqual(
            self.evaluate()["metadata"]["sirius_owner_transactions"],
            [182, 183, 184, 185],
        )

    def test_unknown_sirius_is_not_assumed_pass(self):
        self.assertFalse(
            self.evaluate()["metadata"][
                "unknown_sirius_state_is_assumed_pass"
            ]
        )

    def test_equal_top_scores_do_not_invent_tie_breaker(self):
        result = self.evaluate(
            candidates=[
                self.candidate(
                    candidate_id="a",
                    source_score=19,
                ),
                self.candidate(
                    candidate_id="b",
                    source_score=19,
                    source_ref="C02/C03:b",
                ),
            ]
        )
        self.assertEqual(
            result["result_state"],
            "AMBIGUOUS_TOP_CANDIDATE_TIE",
        )
        self.assertEqual(result["status"], "OWNER_REVIEW_REQUIRED")
        self.assertEqual(
            result["result"]["top_tied_candidate_ids"],
            ["a", "b"],
        )
        self.assertIsNone(result["selected_candidate_id"])
        self.assertTrue(result["result"]["owner_review_required"])

    def test_lower_score_tie_does_not_block_unique_top_winner(self):
        result = self.evaluate(
            candidates=[
                self.candidate(
                    candidate_id="top",
                    source_score=19,
                ),
                self.candidate(
                    candidate_id="b",
                    source_score=17,
                    source_ref="C02/C03:b",
                ),
                self.candidate(
                    candidate_id="c",
                    source_score=17,
                    source_ref="C02/C03:c",
                ),
            ]
        )
        self.assertEqual(result["selected_candidate_id"], "top")

    def test_ranking_uses_score_not_candidate_status(self):
        result = self.evaluate(
            candidates=[
                self.candidate(
                    candidate_id="watch-high",
                    status="WATCH_INTEGRATION",
                    source_score=19,
                ),
                self.candidate(
                    candidate_id="integration-low",
                    status="INTEGRATION",
                    source_score=18,
                    source_ref="C02/C03:integration-low",
                ),
            ]
        )
        self.assertEqual(
            result["ranking"][0]["candidate_id"],
            "watch-high",
        )

    def test_candidate_status_is_qualitative_not_numeric(self):
        result = self.evaluate(
            candidates=[
                self.candidate(
                    status="SOURCE_DEFINED_STATUS",
                    source_score=10,
                )
            ]
        )
        self.assertEqual(
            result["ranking"][0]["candidate_status"],
            "SOURCE_DEFINED_STATUS",
        )

    def test_selected_objective_requires_owner_review(self):
        result = self.evaluate()
        self.assertTrue(result["result"]["owner_review_required"])
        self.assertTrue(result["metadata"]["owner_review_required"])

    def test_selected_objective_never_executes_automatically(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["automatic_execution"])
        self.assertFalse(
            result["metadata"][
                "selected_objective_executes_automatically"
            ]
        )

    def test_candidate_generation_is_not_implemented_here(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["candidate_generation_performed"])
        self.assertFalse(
            result["metadata"]["candidate_generation_implemented_here"]
        )
        self.assertIn(
            "CAP-170",
            result["metadata"]["candidate_generation_owner"],
        )

    def test_selected_source_tier_is_preserved(self):
        result = self.evaluate(
            candidates=[
                self.candidate(
                    source_tier="tier2",
                    source_score=19,
                )
            ]
        )
        self.assertEqual(
            result["result"]["selected_source_tier"],
            "tier2",
        )

    def test_derived_output_does_not_upgrade_source_tier(self):
        result = self.evaluate()
        self.assertFalse(result["metadata"]["source_tier_upgraded"])
        self.assertFalse(result["result"]["source_tier_upgraded"])

    def test_raw_evidence_is_not_rewritten(self):
        result = self.evaluate()
        self.assertFalse(result["metadata"]["raw_evidence_rewritten"])
        self.assertFalse(result["result"]["raw_evidence_rewritten"])
        self.assertFalse(result["source_evidence_mutated"])

    def test_sirius_result_refs_are_deduplicated_and_sorted(self):
        result = self.evaluate(
            candidates=[
                self.candidate(
                    sirius_refs=["z-ref", "a-ref", "z-ref"],
                )
            ]
        )
        self.assertEqual(
            result["candidates"][0]["sirius_result_refs"],
            ["a-ref", "z-ref"],
        )

    def test_sirius_summary_is_preserved(self):
        value = "Independent benefit PASS; no relationship probing required."
        result = self.evaluate(
            candidates=[self.candidate(sirius_summary=value)]
        )
        self.assertEqual(
            result["candidates"][0]["sirius_summary"],
            value,
        )

    def test_action_description_is_preserved(self):
        value = "Hold, observe, and measure before changing behavior."
        result = self.evaluate(
            candidates=[self.candidate(action=value)]
        )
        self.assertEqual(
            result["candidates"][0]["action_description"],
            value,
        )

    def test_source_summary_is_preserved(self):
        value = "Exact candidate comparison source summary."
        result = self.evaluate(
            candidates=[self.candidate(summary=value)]
        )
        self.assertEqual(
            result["candidates"][0]["source_quote_or_summary"],
            value,
        )

    def test_morning_run_context_is_supported(self):
        result = self.evaluate(run_context="MORNING")
        self.assertEqual(result["run_context"], "MORNING")

    def test_review_run_context_is_supported(self):
        result = self.evaluate(run_context="REVIEW")
        self.assertEqual(result["run_context"], "REVIEW")

    def test_invalid_run_context_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "run_context"):
            self.evaluate(run_context="EOD")

    def test_source_score_lower_bound_is_supported(self):
        result = self.evaluate(
            candidates=[self.candidate(source_score=-5)]
        )
        self.assertEqual(result["selected_score"], -5)

    def test_source_score_upper_bound_is_supported(self):
        result = self.evaluate(
            candidates=[self.candidate(source_score=20)]
        )
        self.assertEqual(result["selected_score"], 20)

    def test_source_score_below_range_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "between -5 and 20"):
            self.evaluate(
                candidates=[self.candidate(source_score=-6)]
            )

    def test_source_score_above_range_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "between -5 and 20"):
            self.evaluate(
                candidates=[self.candidate(source_score=21)]
            )

    def test_source_score_boolean_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "must be numeric"):
            self.evaluate(
                candidates=[self.candidate(source_score=True)]
            )

    def test_component_must_be_0_to_5(self):
        bad = {
            "current_relevance": 6,
            "independent_thor_value": 5,
            "evidence_strength": 5,
            "actionability": 5,
            "relationship_probing_risk": 1,
        }
        with self.assertRaisesRegex(ValueError, "between 0 and 5"):
            self.evaluate(
                candidates=[self.candidate(components=bad)]
            )

    def test_component_boolean_fails_closed(self):
        bad = {
            "current_relevance": True,
            "independent_thor_value": 5,
            "evidence_strength": 5,
            "actionability": 5,
            "relationship_probing_risk": 1,
        }
        with self.assertRaisesRegex(ValueError, "must be numeric"):
            self.evaluate(
                candidates=[self.candidate(components=bad)]
            )

    def test_component_object_requires_exact_keys(self):
        bad = {
            "current_relevance": 5,
            "independent_thor_value": 5,
            "evidence_strength": 5,
            "actionability": 5,
        }
        with self.assertRaisesRegex(ValueError, "must contain exactly"):
            self.evaluate(
                candidates=[self.candidate(components=bad)]
            )

    def test_extra_component_key_fails_closed(self):
        bad = {
            "current_relevance": 5,
            "independent_thor_value": 5,
            "evidence_strength": 5,
            "actionability": 5,
            "relationship_probing_risk": 1,
            "invented_bonus": 5,
        }
        with self.assertRaisesRegex(ValueError, "must contain exactly"):
            self.evaluate(
                candidates=[self.candidate(components=bad)]
            )

    def test_invalid_sirius_eligible_type_fails_closed(self):
        bad = self.candidate()
        bad["sirius_eligible"] = "PASS"
        with self.assertRaisesRegex(ValueError, "boolean or null"):
            self.evaluate(candidates=[bad])

    def test_invalid_sirius_refs_type_fails_closed(self):
        bad = self.candidate()
        bad["sirius_result_refs"] = "ref"
        with self.assertRaisesRegex(ValueError, "must be a list"):
            self.evaluate(candidates=[bad])

    def test_invalid_source_tier_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(
                candidates=[self.candidate(source_tier="tier9")]
            )

    def test_historical_must_be_boolean(self):
        bad = self.candidate()
        bad["historical"] = "yes"
        with self.assertRaisesRegex(ValueError, "historical must be boolean"):
            self.evaluate(candidates=[bad])

    def test_contradictory_must_be_boolean(self):
        bad = self.candidate()
        bad["contradictory"] = "yes"
        with self.assertRaisesRegex(ValueError, "contradictory must be boolean"):
            self.evaluate(candidates=[bad])

    def test_required_candidate_id_fails_closed(self):
        bad = self.candidate()
        bad["candidate_id"] = ""
        with self.assertRaisesRegex(ValueError, "identity/provenance"):
            self.evaluate(candidates=[bad])

    def test_required_title_fails_closed(self):
        bad = self.candidate()
        bad["title"] = ""
        with self.assertRaisesRegex(ValueError, "identity/provenance"):
            self.evaluate(candidates=[bad])

    def test_required_source_ref_fails_closed(self):
        bad = self.candidate()
        bad["source_ref"] = ""
        with self.assertRaisesRegex(ValueError, "identity/provenance"):
            self.evaluate(candidates=[bad])

    def test_required_source_horizon_fails_closed(self):
        bad = self.candidate()
        bad["source_horizon"] = ""
        with self.assertRaisesRegex(ValueError, "identity/provenance"):
            self.evaluate(candidates=[bad])

    def test_required_observed_at_fails_closed(self):
        bad = self.candidate()
        bad["observed_at"] = ""
        with self.assertRaisesRegex(ValueError, "identity/provenance"):
            self.evaluate(candidates=[bad])

    def test_conflicting_duplicate_candidate_id_fails_closed(self):
        first = self.candidate(candidate_id="same")
        second = self.candidate(
            candidate_id="same",
            source_score=18,
        )
        with self.assertRaisesRegex(ValueError, "conflicting duplicate"):
            self.evaluate(candidates=[first, second])

    def test_equivalent_duplicate_candidate_deduplicates_within_receipt(self):
        candidate = self.candidate()
        result = self.evaluate(
            candidates=[candidate, dict(candidate)]
        )
        self.assertEqual(len(result["candidates"]), 1)
        self.assertEqual(result["live_candidate_count"], 1)

    def test_equivalent_request_deduplicates_after_verification(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_candidate_score_creates_new_receipt(self):
        first = self.evaluate()
        candidates = self.sept13_candidates()
        candidates[1]["source_score"] = 16
        second = self.evaluate(candidates=candidates)
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_horizon_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            horizon="2026-09-13T09:00:00-05:00"
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_run_context_creates_new_receipt(self):
        first = self.evaluate(run_context="MORNING")
        second = self.evaluate(run_context="REVIEW")
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_identical_evidence_in_different_relation_does_not_collide(self):
        first = self.evaluate()
        relation = self.store.create_relation(
            person_a_id="person-thor-2",
            person_b_id="person-els-2",
            label="Second relation",
        )
        second = self.engine.evaluate(
            relation_id=relation["relation_id"],
            run_context="MORNING",
            state_horizon="2026-09-13T08:00:00-05:00",
            candidates=self.sept13_candidates(),
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertNotEqual(
            first["evaluation_fingerprint"],
            second["evaluation_fingerprint"],
        )

    def test_row_selected_candidate_tamper_is_detected(self):
        first = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE candidate_competition_evaluations
                SET selected_candidate_id='tampered'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(
            first["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "selected_candidate_id_mismatch",
            verification["errors"],
        )

    def test_row_result_state_tamper_blocks_dedupe(self):
        first = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE candidate_competition_evaluations
                SET result_state='TAMPERED'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(
            first["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        with self.assertRaisesRegex(
            RuntimeError,
            "readback verification failed",
        ):
            self.evaluate()

    def test_manifest_candidate_tamper_is_detected(self):
        first = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT source_manifest_json
                FROM candidate_competition_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            manifest = json.loads(row["source_manifest_json"])
            manifest["candidates"][0]["source_score"] = 1
            con.execute(
                """
                UPDATE candidate_competition_evaluations
                SET source_manifest_json=?
                WHERE evaluation_id=?
                """,
                (json.dumps(manifest), first["evaluation_id"]),
            )
        verification = self.engine.verify_evaluation(
            first["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "candidates_payload_mismatch",
            verification["errors"],
        )
        self.assertIn(
            "source_manifest_sha256_mismatch",
            verification["errors"],
        )

    def test_manifest_relation_tamper_is_detected(self):
        first = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT source_manifest_json
                FROM candidate_competition_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            manifest = json.loads(row["source_manifest_json"])
            manifest["relation_id"] = "tampered-relation"
            con.execute(
                """
                UPDATE candidate_competition_evaluations
                SET source_manifest_json=?
                WHERE evaluation_id=?
                """,
                (json.dumps(manifest), first["evaluation_id"]),
            )
        verification = self.engine.verify_evaluation(
            first["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn("relation_id_mismatch", verification["errors"])

    def test_ranking_tamper_is_detected(self):
        first = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE candidate_competition_evaluations
                SET ranking_json='[]'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(
            first["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn("ranking_mismatch", verification["errors"])

    def test_result_ranking_tamper_is_detected(self):
        first = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT result_json
                FROM candidate_competition_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            result = json.loads(row["result_json"])
            result["ranking"] = []
            con.execute(
                """
                UPDATE candidate_competition_evaluations
                SET result_json=?
                WHERE evaluation_id=?
                """,
                (json.dumps(result), first["evaluation_id"]),
            )
        verification = self.engine.verify_evaluation(
            first["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "result_payload_ranking_mismatch",
            verification["errors"],
        )

    def test_list_returns_persisted_receipt(self):
        item = self.evaluate()
        items = self.engine.list_evaluations(self.relation_id)
        self.assertIn(
            item["evaluation_id"],
            [value["evaluation_id"] for value in items],
        )

    def test_relation_must_exist(self):
        with self.assertRaises(KeyError):
            self.engine.evaluate(
                relation_id="missing-relation",
                run_context="MORNING",
                state_horizon="2026-09-13",
                candidates=self.sept13_candidates(),
            )

    def test_required_relation_id_fails_closed(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                run_context="MORNING",
                state_horizon="2026-09-13",
                candidates=self.sept13_candidates(),
            )

    def test_required_run_context_fails_closed(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id=self.relation_id,
                run_context="",
                state_horizon="2026-09-13",
                candidates=self.sept13_candidates(),
            )

    def test_required_state_horizon_fails_closed(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id=self.relation_id,
                run_context="MORNING",
                state_horizon="",
                candidates=self.sept13_candidates(),
            )

    def test_candidate_selection_does_not_infer_ellie_state(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["ellie_state_inferred"])
        self.assertFalse(result["ellie_state_mutated"])

    def test_candidate_selection_does_not_move_relationship_wall(self):
        result = self.evaluate()
        self.assertFalse(
            result["result"]["relationship_wall_motion_performed"]
        )
        self.assertFalse(result["relationship_wall_mutated"])

    def test_candidate_selection_does_not_create_relationship_selection(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"]["selection_implies_relationship_selection"]
        )
        self.assertFalse(
            result["result"]["relationship_selection_performed"]
        )

    def test_candidate_selection_does_not_imply_counterpart_desire(self):
        self.assertFalse(
            self.evaluate()["metadata"][
                "candidate_implies_counterpart_desire"
            ]
        )

    def test_candidate_selection_does_not_enact(self):
        result = self.evaluate()
        self.assertFalse(result["metadata"]["selection_implies_enactment"])
        self.assertFalse(result["result"]["enactment_performed"])

    def test_candidate_selection_does_not_change_consent(self):
        result = self.evaluate()
        self.assertFalse(result["metadata"]["selection_implies_consent"])
        self.assertFalse(result["result"]["consent_change_performed"])
        self.assertFalse(result["consent_mutated"])

    def test_candidate_selection_does_not_move_gates(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["gate_motion_performed"])
        self.assertFalse(result["gates_mutated"])

    def test_candidate_selection_does_not_mutate_calibration(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["calibration_change_performed"])
        self.assertFalse(result["calibration_mutated"])

    def test_candidate_selection_does_not_mutate_cap_170_receipt(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"]["evaluation_mutates_cap_170_receipt"]
        )
        self.assertFalse(result["cap_170_receipt_mutated"])

    def test_adjacent_sirius_capabilities_remain_separate(self):
        metadata = self.evaluate()["metadata"]
        for key in (
            "cap_172_sirius_independent_benefit_implemented_here",
            "cap_173_sirius_relationship_enabling_implemented_here",
            "cap_174_sirius_compatibility_implemented_here",
            "cap_175_sirius_self_erasure_implemented_here",
        ):
            self.assertFalse(metadata[key])

    def test_weekly_objective_remains_separate(self):
        self.assertFalse(
            self.evaluate()["metadata"][
                "cap_176_weekly_objective_implemented_here"
            ]
        )

    def test_authority_and_source_contract_are_explicit(self):
        result = self.evaluate()
        self.assertEqual(
            result["metadata"]["authority"],
            "DECISION_ENGINE_OWNED_DERIVED_STATE",
        )
        self.assertEqual(
            result["metadata"]["owner"],
            "Decision Engine/Objective Selector",
        )
        contract = result["source_manifest"]["source_contract"]
        self.assertTrue(contract["candidate_generation_precedes_competition"])
        self.assertTrue(contract["candidate_scores_and_sirius_are_inputs"])
        self.assertTrue(
            contract["missing_score_components_are_not_invented"]
        )
        self.assertTrue(
            contract["top_score_tie_is_not_broken_by_invented_rule"]
        )
        self.assertTrue(contract["derived_output_cannot_upgrade_source_tier"])
        self.assertTrue(contract["raw_evidence_is_immutable"])


if __name__ == "__main__":
    unittest.main()
