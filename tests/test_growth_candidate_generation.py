import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_growth_candidate_generation import (
    CANDIDATE_TEMPLATES,
    ERROR,
    SCHEMA,
    GrowthCandidateGenerationEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class GrowthCandidateGenerationEngineTests(unittest.TestCase):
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
        self.engine = GrowthCandidateGenerationEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def context(
        *,
        context_id="context-1",
        context_kind="THOR_STATE",
        opportunity_kind="HOLD_OPERATING_POINT",
        active=True,
        candidate_status="INTEGRATION",
        relationship_probe_required=False,
        state_summary="Waking carry-forward remains active.",
        weekly_objective=None,
        candidate_title=None,
        action_description=None,
        source_ref="C02/C03:sept13-candidate",
        source_tier="tier1",
        source_horizon="2026-09-13T08:00:00-05:00",
        observed_at="2026-09-13T07:30:00-05:00",
        historical=False,
        contradictory=False,
        summary="Source-backed growth opportunity.",
    ):
        return {
            "context_id": context_id,
            "context_kind": context_kind,
            "opportunity_kind": opportunity_kind,
            "active": active,
            "candidate_status": candidate_status,
            "relationship_probe_required": relationship_probe_required,
            "state_summary": state_summary,
            "weekly_objective": weekly_objective,
            "candidate_title": candidate_title,
            "action_description": action_description,
            "source_quote_or_summary": summary,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
            "observed_at": observed_at,
            "historical": historical,
            "contradictory": contradictory,
        }

    def evaluate(
        self,
        *,
        contexts=None,
        run_context="MORNING",
        horizon="2026-09-13T08:00:00-05:00",
    ):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            run_context=run_context,
            state_horizon=horizon,
            contexts=[self.context()] if contexts is None else contexts,
        )

    def test_schema_and_owner_are_explicit(self):
        result = self.evaluate()
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["owner"],
            "Growth Learning/Candidate Generator",
        )

    def test_morning_run_context_is_supported(self):
        result = self.evaluate(run_context="MORNING")
        self.assertEqual(result["run_context"], "MORNING")

    def test_review_run_context_is_supported(self):
        result = self.evaluate(run_context="REVIEW")
        self.assertEqual(result["run_context"], "REVIEW")

    def test_hold_operating_point_candidate_is_generated(self):
        result = self.evaluate()
        self.assertEqual(
            result["result_state"],
            "GROWTH_CANDIDATES_GENERATED",
        )
        self.assertEqual(result["candidate_count"], 1)
        self.assertEqual(
            result["candidates"][0]["title"],
            "Hold operating point / measure -> match-hold -> measure",
        )

    def test_epistemic_bias_candidate_is_generated(self):
        result = self.evaluate(
            contexts=[
                self.context(
                    opportunity_kind="EPISTEMIC_BIAS_LOCKOUT"
                )
            ]
        )
        self.assertEqual(
            result["candidates"][0]["title"],
            "Epistemic bias lockout / keep desire separate from evidence",
        )

    def test_localize_negatives_candidate_is_generated(self):
        result = self.evaluate(
            contexts=[
                self.context(opportunity_kind="LOCALIZE_NEGATIVES")
            ]
        )
        self.assertEqual(
            result["candidates"][0]["title"],
            "Localize new negatives instead of globalizing the system",
        )

    def test_ordinary_life_candidate_is_generated(self):
        result = self.evaluate(
            contexts=[
                self.context(
                    opportunity_kind="ORDINARY_LIFE_CONTINUITY"
                )
            ]
        )
        self.assertEqual(
            result["candidates"][0]["title"],
            "Ordinary-life autonomy / work-day continuity",
        )

    def test_weekly_band_candidate_is_generated(self):
        result = self.evaluate(
            contexts=[
                self.context(
                    context_kind="WEEKLY_CONTEXT",
                    opportunity_kind=(
                        "WEEKLY_BAND_CONSOLIDATION_OBSERVATION"
                    ),
                    weekly_objective="W38 band consolidation",
                )
            ]
        )
        self.assertEqual(
            result["candidates"][0]["title"],
            "Observe weekly band consolidation without intervention",
        )

    def test_self_state_candidate_is_generated(self):
        result = self.evaluate(
            contexts=[
                self.context(opportunity_kind="SELF_STATE_TELEMETRY")
            ]
        )
        self.assertEqual(
            result["candidates"][0]["title"],
            "Morning self-state telemetry if naturally available",
        )

    def test_skill_practice_candidate_is_generated(self):
        result = self.evaluate(
            contexts=[
                self.context(opportunity_kind="SKILL_PRACTICE")
            ]
        )
        self.assertEqual(
            result["candidates"][0]["title"],
            "Practice an active Thor growth skill",
        )

    def test_recovery_integration_candidate_is_generated(self):
        result = self.evaluate(
            contexts=[
                self.context(opportunity_kind="RECOVERY_INTEGRATION")
            ]
        )
        self.assertEqual(
            result["candidates"][0]["title"],
            "Integrate recovery through ordinary functioning",
        )

    def test_sept13_three_source_candidates_are_generated_before_selection(self):
        contexts = [
            self.context(
                context_id="hold",
                opportunity_kind="HOLD_OPERATING_POINT",
                candidate_status="INTEGRATION",
            ),
            self.context(
                context_id="bias",
                opportunity_kind="EPISTEMIC_BIAS_LOCKOUT",
                candidate_status="MAINTENANCE_INTEGRATION",
                source_ref="C02/C03:sept13-bias",
            ),
            self.context(
                context_id="localize",
                opportunity_kind="LOCALIZE_NEGATIVES",
                candidate_status="WATCH_INTEGRATION",
                source_ref="C02/C03:sept13-localize",
            ),
        ]
        result = self.evaluate(contexts=contexts)
        self.assertEqual(result["candidate_count"], 3)
        titles = {item["title"] for item in result["candidates"]}
        self.assertEqual(
            titles,
            {
                "Hold operating point / measure -> match-hold -> measure",
                "Epistemic bias lockout / keep desire separate from evidence",
                "Localize new negatives instead of globalizing the system",
            },
        )
        self.assertFalse(result["result"]["winner_selected"])

    def test_sept16_no_fresh_relationship_source_fixture_generates_three(self):
        contexts = [
            self.context(
                context_id="ordinary",
                opportunity_kind="ORDINARY_LIFE_CONTINUITY",
                source_ref="C02/C03:sept16-ordinary",
                state_summary="Work-day continuity remains available.",
            ),
            self.context(
                context_id="weekly",
                context_kind="WEEKLY_CONTEXT",
                opportunity_kind=(
                    "WEEKLY_BAND_CONSOLIDATION_OBSERVATION"
                ),
                weekly_objective="W38 weekly goal carried forward",
                source_ref="C02/C03:sept16-weekly",
            ),
            self.context(
                context_id="telemetry",
                opportunity_kind="SELF_STATE_TELEMETRY",
                source_ref="C02/C03:sept16-self-state",
                state_summary="Fresh Thor telemetry is not yet available.",
            ),
        ]
        result = self.evaluate(
            contexts=contexts,
            horizon="2026-09-16T08:00:00-05:00",
        )
        self.assertEqual(result["candidate_count"], 3)
        self.assertTrue(
            result["metadata"][
                "candidate_generation_runs_without_fresh_relationship_source"
            ]
        )

    def test_generation_does_not_require_fresh_relationship_data(self):
        result = self.evaluate(
            contexts=[
                self.context(
                    opportunity_kind="ORDINARY_LIFE_CONTINUITY",
                    state_summary="No fresh relationship packet exists.",
                )
            ]
        )
        self.assertEqual(result["candidate_count"], 1)

    def test_missing_thor_telemetry_is_not_fabricated(self):
        result = self.evaluate(
            contexts=[
                self.context(
                    opportunity_kind="SELF_STATE_TELEMETRY",
                    active=None,
                    state_summary="Thor self-state unavailable.",
                )
            ]
        )
        self.assertEqual(result["candidate_count"], 0)
        self.assertFalse(
            result["metadata"]["missing_thor_telemetry_is_fabricated"]
        )

    def test_unknown_active_context_does_not_generate_candidate(self):
        result = self.evaluate(
            contexts=[self.context(active=None)]
        )
        self.assertEqual(
            result["result_state"],
            "NO_ACTIVE_GROWTH_CANDIDATES",
        )
        self.assertEqual(result["unresolved_context_count"], 1)

    def test_inactive_context_does_not_generate_candidate(self):
        result = self.evaluate(
            contexts=[self.context(active=False)]
        )
        self.assertEqual(result["candidate_count"], 0)
        self.assertEqual(result["active_context_count"], 0)

    def test_no_context_is_explicit_unknown_no_data(self):
        result = self.evaluate(contexts=[])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_GROWTH_CANDIDATE_CONTEXT",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")

    def test_historical_only_context_does_not_generate_live_candidate(self):
        result = self.evaluate(
            contexts=[self.context(historical=True)]
        )
        self.assertEqual(
            result["result_state"],
            "HISTORICAL_GROWTH_CANDIDATE_CONTEXT_ONLY",
        )
        self.assertEqual(result["status"], "HISTORICAL_ONLY")
        self.assertEqual(result["candidate_count"], 0)

    def test_historical_active_context_cannot_mix_into_live_candidate(self):
        result = self.evaluate(
            contexts=[
                self.context(
                    context_id="historical",
                    historical=True,
                    opportunity_kind="ORDINARY_LIFE_CONTINUITY",
                ),
                self.context(
                    context_id="live",
                    active=False,
                    opportunity_kind="SELF_STATE_TELEMETRY",
                    source_ref="C02/C03:live-inactive",
                ),
            ]
        )
        self.assertEqual(result["candidate_count"], 0)

    def test_live_contradictory_context_generates_flagged_candidate(self):
        result = self.evaluate(
            contexts=[self.context(contradictory=True)]
        )
        self.assertEqual(
            result["result_state"],
            "GROWTH_CANDIDATES_GENERATED_WITH_CONTRADICTIONS",
        )
        self.assertTrue(
            result["candidates"][0]["contradictory_source"]
        )
        self.assertEqual(result["contradictory_context_count"], 1)

    def test_inactive_contradictory_context_surfaces_contradiction(self):
        result = self.evaluate(
            contexts=[
                self.context(
                    active=False,
                    contradictory=True,
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "CONTRADICTORY_GROWTH_CANDIDATE_CONTEXT",
        )
        self.assertEqual(
            result["status"],
            "CONTRADICTION_PRESERVED",
        )
        self.assertEqual(result["candidate_count"], 0)

    def test_unresolved_contradictory_context_surfaces_contradiction(self):
        result = self.evaluate(
            contexts=[
                self.context(
                    active=None,
                    contradictory=True,
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "CONTRADICTORY_GROWTH_CANDIDATE_CONTEXT",
        )
        self.assertEqual(result["unresolved_context_count"], 1)

    def test_contradiction_is_preserved_without_scoring(self):
        result = self.evaluate(
            contexts=[self.context(contradictory=True)]
        )
        self.assertFalse(result["result"]["scoring_performed"])
        self.assertFalse(result["result"]["ranking_performed"])

    def test_candidate_generation_performs_no_scoring(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["scoring_performed"])
        self.assertNotIn("score", result["candidates"][0])

    def test_candidate_generation_performs_no_ranking(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["ranking_performed"])
        self.assertNotIn("rank", result["candidates"][0])

    def test_candidate_generation_selects_no_winner(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["winner_selected"])
        self.assertNotIn("winner", result["result"])

    def test_candidate_competition_is_not_adjudicated_here(self):
        result = self.evaluate()
        self.assertFalse(
            result["result"]["candidate_competition_adjudicated"]
        )
        self.assertFalse(
            result["metadata"][
                "cap_171_candidate_competition_implemented_here"
            ]
        )

    def test_sirius_is_not_adjudicated_here(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["sirius_tests_adjudicated"])
        self.assertFalse(result["metadata"]["sirius_tests_adjudicated_here"])

    def test_weekly_objective_is_not_implemented_here(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"]["cap_176_weekly_objective_implemented_here"]
        )

    def test_custom_source_defined_candidate_is_supported(self):
        result = self.evaluate(
            contexts=[
                self.context(
                    opportunity_kind="CUSTOM_SOURCE_DEFINED",
                    candidate_title="Custom source-backed candidate",
                    action_description="Perform a source-backed Thor action.",
                )
            ]
        )
        self.assertEqual(
            result["candidates"][0]["title"],
            "Custom source-backed candidate",
        )
        self.assertEqual(
            result["candidates"][0]["action_description"],
            "Perform a source-backed Thor action.",
        )

    def test_custom_candidate_requires_title(self):
        with self.assertRaisesRegex(ValueError, "title/action"):
            self.evaluate(
                contexts=[
                    self.context(
                        opportunity_kind="CUSTOM_SOURCE_DEFINED",
                        candidate_title=None,
                        action_description="Action",
                    )
                ]
            )

    def test_custom_candidate_requires_action(self):
        with self.assertRaisesRegex(ValueError, "title/action"):
            self.evaluate(
                contexts=[
                    self.context(
                        opportunity_kind="CUSTOM_SOURCE_DEFINED",
                        candidate_title="Title",
                        action_description=None,
                    )
                ]
            )

    def test_template_candidate_rejects_title_override(self):
        with self.assertRaisesRegex(ValueError, "cannot override"):
            self.evaluate(
                contexts=[
                    self.context(candidate_title="Override")
                ]
            )

    def test_template_candidate_rejects_action_override(self):
        with self.assertRaisesRegex(ValueError, "cannot override"):
            self.evaluate(
                contexts=[
                    self.context(action_description="Override")
                ]
            )

    def test_duplicate_equivalent_context_deduplicates_within_receipt(self):
        item = self.context()
        result = self.evaluate(contexts=[item, dict(item)])
        self.assertEqual(len(result["contexts"]), 1)
        self.assertEqual(result["candidate_count"], 1)

    def test_conflicting_duplicate_context_id_fails_closed(self):
        first = self.context()
        second = self.context(active=False)
        with self.assertRaisesRegex(ValueError, "conflicting duplicate"):
            self.evaluate(contexts=[first, second])

    def test_multiple_contexts_for_same_candidate_are_aggregated(self):
        result = self.evaluate(
            contexts=[
                self.context(context_id="one", source_ref="source:one"),
                self.context(
                    context_id="two",
                    source_ref="source:two",
                    source_tier="tier2",
                ),
            ]
        )
        self.assertEqual(result["candidate_count"], 1)
        candidate = result["candidates"][0]
        self.assertEqual(candidate["source_context_ids"], ["one", "two"])
        self.assertEqual(candidate["source_refs"], ["source:one", "source:two"])
        self.assertEqual(candidate["source_tiers"], ["tier1", "tier2"])

    def test_candidate_statuses_are_aggregated_without_ranking(self):
        result = self.evaluate(
            contexts=[
                self.context(
                    context_id="one",
                    candidate_status="INTEGRATION",
                ),
                self.context(
                    context_id="two",
                    candidate_status="WATCH_INTEGRATION",
                    source_ref="source:two",
                ),
            ]
        )
        self.assertEqual(
            result["candidates"][0]["candidate_statuses"],
            ["INTEGRATION", "WATCH_INTEGRATION"],
        )

    def test_candidate_id_is_deterministic_for_same_candidate_basis(self):
        first = self.evaluate()
        first_id = first["candidates"][0]["candidate_id"]
        second = self.evaluate(
            contexts=[
                self.context(
                    context_id="another-context",
                    source_ref="another-source",
                )
            ]
        )
        self.assertEqual(
            first_id,
            second["candidates"][0]["candidate_id"],
        )

    def test_different_candidate_kind_has_different_candidate_id(self):
        first = self.evaluate()
        second = self.evaluate(
            contexts=[
                self.context(
                    opportunity_kind="LOCALIZE_NEGATIVES"
                )
            ]
        )
        self.assertNotEqual(
            first["candidates"][0]["candidate_id"],
            second["candidates"][0]["candidate_id"],
        )

    def test_relationship_probe_flag_is_preserved_not_resolved(self):
        result = self.evaluate(
            contexts=[
                self.context(relationship_probe_required=True)
            ]
        )
        self.assertTrue(
            result["candidates"][0]["relationship_probe_required"]
        )
        self.assertFalse(result["result"]["sirius_tests_adjudicated"])

    def test_candidate_does_not_infer_ellie_state(self):
        result = self.evaluate()
        self.assertFalse(result["metadata"]["thor_state_equals_ellie_state"])
        self.assertFalse(result["result"]["ellie_state_inferred"])
        self.assertFalse(result["ellie_state_mutated"])

    def test_candidate_does_not_move_relationship_wall(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"]["candidate_implies_relationship_movement"]
        )
        self.assertFalse(
            result["result"]["relationship_wall_motion_performed"]
        )
        self.assertFalse(result["relationship_wall_mutated"])

    def test_candidate_does_not_imply_counterpart_desire(self):
        self.assertFalse(
            self.evaluate()["metadata"]["candidate_implies_counterpart_desire"]
        )

    def test_candidate_does_not_imply_selection_enactment_or_consent(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["candidate_implies_selection"])
        self.assertFalse(metadata["candidate_implies_enactment"])
        self.assertFalse(metadata["candidate_implies_consent"])

    def test_candidate_does_not_redefine_gates_or_consent(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["gate_motion_performed"])
        self.assertFalse(result["result"]["consent_change_performed"])
        self.assertFalse(result["gates_mutated"])
        self.assertFalse(result["consent_mutated"])

    def test_candidate_does_not_mutate_calibration(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["calibration_change_performed"])
        self.assertFalse(result["calibration_mutated"])

    def test_source_evidence_is_not_mutated(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"]["evaluation_mutates_source_evidence"]
        )
        self.assertFalse(result["source_evidence_mutated"])

    def test_context_kind_thor_state_is_supported(self):
        result = self.evaluate()
        self.assertEqual(result["contexts"][0]["context_kind"], "THOR_STATE")

    def test_context_kind_weekly_context_is_supported(self):
        result = self.evaluate(
            contexts=[
                self.context(
                    context_kind="WEEKLY_CONTEXT",
                    opportunity_kind=(
                        "WEEKLY_BAND_CONSOLIDATION_OBSERVATION"
                    ),
                )
            ]
        )
        self.assertEqual(
            result["contexts"][0]["context_kind"],
            "WEEKLY_CONTEXT",
        )

    def test_state_summary_is_preserved_verbatim(self):
        value = "Thor state is stable with a local practice opportunity."
        result = self.evaluate(
            contexts=[self.context(state_summary=value)]
        )
        self.assertEqual(result["contexts"][0]["state_summary"], value)

    def test_weekly_objective_is_preserved_verbatim(self):
        value = "Consolidate the active band without intervention."
        result = self.evaluate(
            contexts=[
                self.context(
                    context_kind="WEEKLY_CONTEXT",
                    opportunity_kind=(
                        "WEEKLY_BAND_CONSOLIDATION_OBSERVATION"
                    ),
                    weekly_objective=value,
                )
            ]
        )
        self.assertEqual(result["contexts"][0]["weekly_objective"], value)

    def test_source_summary_and_tier_are_preserved(self):
        result = self.evaluate(
            contexts=[self.context(source_tier="tier2")]
        )
        self.assertEqual(result["contexts"][0]["source_tier"], "tier2")
        self.assertEqual(
            result["contexts"][0]["source_quote_or_summary"],
            "Source-backed growth opportunity.",
        )

    def test_candidate_source_horizon_is_preserved(self):
        result = self.evaluate()
        self.assertEqual(
            result["candidates"][0]["source_horizons"],
            ["2026-09-13T08:00:00-05:00"],
        )

    def test_invalid_run_context_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "run_context"):
            self.evaluate(run_context="EOD")

    def test_invalid_context_kind_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "context_kind"):
            self.evaluate(
                contexts=[self.context(context_kind="RELATIONSHIP_STATE")]
            )

    def test_invalid_opportunity_kind_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "opportunity_kind"):
            self.evaluate(
                contexts=[self.context(opportunity_kind="ROMANCE_PROBE")]
            )

    def test_invalid_source_tier_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(
                contexts=[self.context(source_tier="tier9")]
            )

    def test_active_must_be_boolean_or_null(self):
        bad = self.context()
        bad["active"] = "yes"
        with self.assertRaisesRegex(ValueError, "boolean or null"):
            self.evaluate(contexts=[bad])

    def test_relationship_probe_flag_must_be_boolean_or_null(self):
        bad = self.context()
        bad["relationship_probe_required"] = "yes"
        with self.assertRaisesRegex(ValueError, "boolean or null"):
            self.evaluate(contexts=[bad])

    def test_historical_must_be_boolean(self):
        bad = self.context()
        bad["historical"] = "yes"
        with self.assertRaisesRegex(ValueError, "historical must be boolean"):
            self.evaluate(contexts=[bad])

    def test_contradictory_must_be_boolean(self):
        bad = self.context()
        bad["contradictory"] = "yes"
        with self.assertRaisesRegex(ValueError, "contradictory must be boolean"):
            self.evaluate(contexts=[bad])

    def test_required_context_provenance_fails_closed(self):
        bad = self.context()
        bad["source_ref"] = ""
        with self.assertRaisesRegex(ValueError, "provenance"):
            self.evaluate(contexts=[bad])

    def test_required_context_identity_fails_closed(self):
        bad = self.context()
        bad["context_id"] = ""
        with self.assertRaisesRegex(ValueError, "identity"):
            self.evaluate(contexts=[bad])

    def test_equivalent_request_deduplicates_after_verification(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_context_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            contexts=[
                self.context(
                    opportunity_kind="LOCALIZE_NEGATIVES",
                    source_ref="C02/C03:changed-context",
                )
            ]
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_run_context_creates_new_receipt(self):
        first = self.evaluate(run_context="MORNING")
        second = self.evaluate(run_context="REVIEW")
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_horizon_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            horizon="2026-09-13T12:00:00-05:00"
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_identical_context_in_different_relation_does_not_collide(self):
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
            contexts=[self.context()],
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertNotEqual(
            first["evaluation_fingerprint"],
            second["evaluation_fingerprint"],
        )

    def test_row_tamper_is_detected_and_blocks_dedupe(self):
        first = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE growth_candidate_evaluations
                SET candidate_count=99
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(
            first["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn("candidate_count_mismatch", verification["errors"])
        with self.assertRaisesRegex(
            RuntimeError,
            "readback verification failed",
        ):
            self.evaluate()

    def test_manifest_context_tamper_is_detected(self):
        first = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT source_manifest_json
                FROM growth_candidate_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            manifest = json.loads(row["source_manifest_json"])
            manifest["contexts"][0]["active"] = False
            con.execute(
                """
                UPDATE growth_candidate_evaluations
                SET source_manifest_json=?
                WHERE evaluation_id=?
                """,
                (json.dumps(manifest), first["evaluation_id"]),
            )
        verification = self.engine.verify_evaluation(
            first["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn("contexts_payload_mismatch", verification["errors"])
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
                FROM growth_candidate_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            manifest = json.loads(row["source_manifest_json"])
            manifest["relation_id"] = "tampered"
            con.execute(
                """
                UPDATE growth_candidate_evaluations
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

    def test_candidate_payload_tamper_is_detected(self):
        first = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT candidates_json
                FROM growth_candidate_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            candidates = json.loads(row["candidates_json"])
            candidates[0]["title"] = "tampered"
            con.execute(
                """
                UPDATE growth_candidate_evaluations
                SET candidates_json=?
                WHERE evaluation_id=?
                """,
                (json.dumps(candidates), first["evaluation_id"]),
            )
        verification = self.engine.verify_evaluation(
            first["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn("candidates_payload_mismatch", verification["errors"])

    def test_result_candidate_ids_tamper_is_detected(self):
        first = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT result_json
                FROM growth_candidate_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            result = json.loads(row["result_json"])
            result["candidate_ids"] = ["tampered"]
            con.execute(
                """
                UPDATE growth_candidate_evaluations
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
            "result_payload_candidate_ids_mismatch",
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
                contexts=[self.context()],
            )

    def test_required_evaluation_identity_fails_closed(self):
        base = {
            "relation_id": self.relation_id,
            "run_context": "MORNING",
            "state_horizon": "2026-09-13",
            "contexts": [self.context()],
        }
        for key in ("relation_id", "run_context", "state_horizon"):
            payload = dict(base)
            payload[key] = ""
            with self.assertRaisesRegex(ValueError, ERROR):
                self.engine.evaluate(**payload)

    def test_all_source_templates_have_title_and_action(self):
        for value in CANDIDATE_TEMPLATES.values():
            self.assertTrue(value["title"])
            self.assertTrue(value["action"])

    def test_authority_and_source_contract_are_explicit(self):
        result = self.evaluate()
        self.assertEqual(result["metadata"]["authority"], "THOR_SIDE_ONLY")
        self.assertEqual(
            result["metadata"]["owner"],
            "Growth Learning/Candidate Generator",
        )
        contract = result["source_manifest"]["source_contract"]
        self.assertTrue(
            contract["generation_runs_without_fresh_relationship_source"]
        )
        self.assertTrue(contract["missing_telemetry_stays_unknown"])
        self.assertTrue(contract["candidate_generation_precedes_scoring"])
        self.assertTrue(contract["candidate_generation_precedes_selection"])
        self.assertTrue(contract["cap_171_owns_scoring_and_selection"])
        self.assertTrue(contract["sirius_tests_remain_separate"])
        self.assertTrue(contract["thor_state_is_not_ellie_state"])


if __name__ == "__main__":
    unittest.main()
