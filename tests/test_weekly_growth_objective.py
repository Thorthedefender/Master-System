import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_weekly_growth_objective import (
    SCHEMA,
    WeeklyGrowthObjectiveEngine,
)


class WeeklyGrowthObjectiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.store = RelationalCalibrationStore(root / "relational.sqlite3")
        self.relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-ellie",
            label="Learning Thor",
            actor="owner-admin",
        )
        self.engine = WeeklyGrowthObjectiveEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def weekly_plan(self, **overrides):
        item = {
            "week_key": "2026-W38",
            "window_start": "2026-09-15",
            "window_end": "2026-09-21",
            "status": "ACTIVE",
            "theme": "BAND CONSOLIDATION",
            "thor_side_only": True,
            "primary_objective": (
                "Solidify the current affection operating band rather than "
                "trying to raise R."
            ),
            "target_sequence": (
                "Aff band stabilize -> densify -> normalize -> reduce variance"
            ),
            "observation_rule": (
                "R = observe transmission quality, not chase elevation"
            ),
            "success_definition": (
                "Aff consolidation plus improved or more stable transmission "
                "characteristics when R occurs naturally; no numerical R "
                "increase is required."
            ),
            "measures": [
                "strong positive AffReceive",
                "AffReciprocity",
                "voluntary Sustain across fresh turns",
                "independent low-cost ReInitiation / Extension",
                "AffLocalEscalation inside Aff/ordinary-life lane",
                "consistency across days and contexts",
            ],
            "guardrails": [
                "Stay inside currently demonstrated Aff/R bands.",
                "Do not deliberately probe the frontier.",
                "Do not increase pressure to force data.",
                "Let counterpart-originated returns determine receive credit.",
                "Explicit boundaries and gates override numerical objectives.",
                "No consent inference from Aff/R wall values.",
                "Do not convert Thor regulation into counterpart state movement.",
            ],
            "source_ref": "GE_Weekly_Goals_2026-W38.md",
            "source_tier": "tier1",
            "observed_at": "2026-09-15T06:00:00-05:00",
            "historical": False,
            "contradictory": False,
        }
        item.update(overrides)
        return item

    def growth_state(self, **overrides):
        item = {
            "state_ref": "thor-growth:2026-09-15:opening",
            "status": "ACTIVE",
            "source_horizon": "2026-09-15T06:00:00-05:00",
            "historical": False,
            "contradictory": False,
            "summary": "Thor-side weekly operating context.",
        }
        item.update(overrides)
        return item

    def evaluate(self, **overrides):
        args = {
            "relation_id": self.relation["relation_id"],
            "run_context": "WEEK_START",
            "state_horizon": "2026-09-15T06:00:00-05:00",
            "weekly_plan": self.weekly_plan(),
            "growth_state": self.growth_state(),
            "prior_weekly_result": None,
            "note": "CAP-176 W38 fixture",
            "actor": "owner-admin",
        }
        args.update(overrides)
        return self.engine.evaluate(**args)

    def test_w38_source_fixture_installs_weekly_objective(self):
        item = self.evaluate()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["status"], "ACTIVE")
        self.assertEqual(
            item["result_state"],
            "WEEKLY_GROWTH_OBJECTIVE_INSTALLED",
        )
        self.assertTrue(item["live_active"])
        self.assertFalse(item["carried_forward"])
        self.assertEqual(item["week_key"], "2026-W38")
        self.assertEqual(
            item["result"]["theme"],
            "BAND CONSOLIDATION",
        )
        self.assertEqual(
            item["result"]["target_sequence"],
            "Aff band stabilize -> densify -> normalize -> reduce variance",
        )
        self.assertEqual(
            item["result"]["observation_rule"],
            "R = observe transmission quality, not chase elevation",
        )

    def test_same_week_next_morning_carries_same_objective(self):
        first = self.evaluate()
        second = self.evaluate(
            run_context="MORNING",
            state_horizon="2026-09-16T06:00:00-05:00",
            growth_state=self.growth_state(
                state_ref="thor-growth:2026-09-16:opening",
                source_horizon="2026-09-16T06:00:00-05:00",
            ),
        )
        self.assertEqual(
            second["result_state"],
            "WEEKLY_GROWTH_OBJECTIVE_CARRIED_FORWARD",
        )
        self.assertTrue(second["carried_forward"])
        self.assertTrue(second["live_active"])
        self.assertEqual(first["objective_id"], second["objective_id"])

    def test_same_week_review_keeps_objective_active(self):
        first = self.evaluate()
        reviewed = self.evaluate(
            run_context="REVIEW",
            state_horizon="2026-09-17T18:00:00-05:00",
            growth_state=self.growth_state(
                state_ref="thor-growth:2026-09-17:review",
                source_horizon="2026-09-17T18:00:00-05:00",
            ),
            prior_weekly_result={
                "week_key": "2026-W38",
                "objective_id": first["objective_id"],
                "primary_objective": (
                    "Solidify the current affection operating band rather "
                    "than trying to raise R."
                ),
                "status": "ACTIVE",
                "source_ref": "weekly-review:2026-09-16",
                "result_summary": "Supportive; continue.",
            },
        )
        self.assertEqual(
            reviewed["result_state"],
            "WEEKLY_GROWTH_OBJECTIVE_REVIEWED_ACTIVE",
        )
        self.assertEqual(first["objective_id"], reviewed["objective_id"])
        self.assertTrue(reviewed["carried_forward"])

    def test_exact_request_deduplicates(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["objective_id"], second["objective_id"])

    def test_current_objective_returns_persisted_state(self):
        item = self.evaluate()
        current = self.engine.current_objective(
            self.relation["relation_id"],
            week_key="2026-W38",
        )
        self.assertIsNotNone(current)
        self.assertEqual(current["objective_id"], item["objective_id"])
        self.assertEqual(current["plan"]["theme"], "BAND CONSOLIDATION")

    def test_week_end_date_remains_active(self):
        self.evaluate()
        item = self.evaluate(
            run_context="MORNING",
            state_horizon="2026-09-21T08:00:00-05:00",
            growth_state=self.growth_state(
                state_ref="thor-growth:2026-09-21",
                source_horizon="2026-09-21T08:00:00-05:00",
            ),
        )
        self.assertEqual(item["status"], "ACTIVE")
        self.assertTrue(item["live_active"])

    def test_before_window_is_planned_and_does_not_install(self):
        item = self.evaluate(
            state_horizon="2026-09-14T08:00:00-05:00",
        )
        self.assertEqual(
            item["result_state"],
            "WEEKLY_GROWTH_OBJECTIVE_NOT_STARTED",
        )
        self.assertEqual(item["status"], "PLANNED")
        self.assertFalse(item["live_active"])
        self.assertIsNone(item["objective_id"])
        self.assertIsNone(
            self.engine.current_objective(
                self.relation["relation_id"],
                week_key="2026-W38",
            )
        )

    def test_after_window_is_closed_without_new_install(self):
        item = self.evaluate(
            state_horizon="2026-09-22T08:00:00-05:00",
        )
        self.assertEqual(
            item["result_state"],
            "WEEKLY_GROWTH_OBJECTIVE_WINDOW_CLOSED",
        )
        self.assertEqual(item["status"], "CLOSED")
        self.assertFalse(item["live_active"])
        self.assertIsNone(item["objective_id"])

    def test_closed_plan_inside_window_is_closed(self):
        item = self.evaluate(
            weekly_plan=self.weekly_plan(status="CLOSED"),
        )
        self.assertEqual(item["status"], "CLOSED")
        self.assertFalse(item["live_active"])

    def test_nonactive_planned_plan_inside_window_is_unknown(self):
        item = self.evaluate(
            weekly_plan=self.weekly_plan(status="PLANNED"),
        )
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertIsNone(item["live_active"])

    def test_historical_plan_is_receipt_only(self):
        item = self.evaluate(
            weekly_plan=self.weekly_plan(historical=True),
        )
        self.assertEqual(item["status"], "HISTORICAL_ONLY")
        self.assertIsNone(item["live_active"])
        self.assertIsNone(item["objective_id"])
        self.assertIsNone(
            self.engine.current_objective(
                self.relation["relation_id"],
                week_key="2026-W38",
            )
        )

    def test_plan_contradiction_is_preserved(self):
        item = self.evaluate(
            weekly_plan=self.weekly_plan(contradictory=True),
        )
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")
        self.assertIsNone(item["live_active"])

    def test_growth_state_contradiction_is_preserved(self):
        item = self.evaluate(
            growth_state=self.growth_state(contradictory=True),
        )
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")

    def test_non_thor_side_plan_is_contradiction(self):
        item = self.evaluate(
            weekly_plan=self.weekly_plan(thor_side_only=False),
        )
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")
        self.assertIsNone(item["live_active"])

    def test_same_week_changed_objective_is_contradiction(self):
        first = self.evaluate()
        item = self.evaluate(
            run_context="REVIEW",
            state_horizon="2026-09-16T18:00:00-05:00",
            weekly_plan=self.weekly_plan(
                primary_objective="Raise R as high as possible this week."
            ),
            growth_state=self.growth_state(
                state_ref="thor-growth:changed-plan",
                source_horizon="2026-09-16T18:00:00-05:00",
            ),
        )
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")
        self.assertEqual(item["objective_id"], first["objective_id"])
        self.assertIsNone(item["live_active"])
        self.assertFalse(item["carried_forward"])
        self.assertTrue(item["verification"]["ok"])
        self.assertTrue(self.engine.verify_evaluation(first["evaluation_id"])["ok"])
        self.assertEqual(item["weekly_objective"]["plan"], first["weekly_objective"]["plan"])
        self.assertNotEqual(item["weekly_plan"]["primary_objective"],
                            item["weekly_objective"]["plan"]["primary_objective"])

    def test_same_week_prior_result_objective_mismatch_is_contradiction(self):
        self.evaluate()
        item = self.evaluate(
            run_context="REVIEW",
            state_horizon="2026-09-16T18:00:00-05:00",
            growth_state=self.growth_state(
                state_ref="thor-growth:review",
                source_horizon="2026-09-16T18:00:00-05:00",
            ),
            prior_weekly_result={
                "week_key": "2026-W38",
                "objective_id": "old-objective",
                "primary_objective": "Different objective",
                "status": "ACTIVE",
            },
        )
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")

    def test_prior_result_from_other_week_does_not_replace_current_plan(self):
        item = self.evaluate(
            prior_weekly_result={
                "week_key": "2026-W37",
                "objective_id": "weekly-growth-objective-old",
                "primary_objective": "Prior-week objective",
                "status": "CLOSED",
            },
        )
        self.assertEqual(item["status"], "ACTIVE")
        self.assertEqual(item["week_key"], "2026-W38")

    def test_cap177_band_mode_is_not_applied_here(self):
        result = self.evaluate()["result"]
        self.assertFalse(result["band_consolidation_mode_applied"])

    def test_cap178_transmission_metric_is_not_computed_here(self):
        result = self.evaluate()["result"]
        self.assertFalse(result["transmission_metric_computed"])

    def test_weekly_objective_is_thor_side_only(self):
        item = self.evaluate()
        self.assertTrue(item["result"]["thor_side_only"])
        self.assertFalse(item["result"]["ellie_state_inferred"])
        self.assertFalse(item["relationship_wall_mutated"])

    def test_objective_never_executes_automatically(self):
        item = self.evaluate()
        self.assertFalse(item["objective_executed"])
        self.assertFalse(item["result"]["objective_executed"])

    def test_authority_firewalls_are_explicit(self):
        item = self.evaluate()
        self.assertFalse(item["source_evidence_mutated"])
        self.assertFalse(item["ellie_state_mutated"])
        self.assertFalse(item["relationship_wall_mutated"])
        self.assertFalse(item["gates_mutated"])
        self.assertFalse(item["consent_mutated"])
        self.assertFalse(item["calibration_mutated"])
        self.assertFalse(
            item["result"]["relationship_selection_performed"]
        )
        self.assertFalse(item["result"]["enactment_performed"])

    def test_source_tier_is_preserved(self):
        item = self.evaluate(
            weekly_plan=self.weekly_plan(source_tier="tier2"),
        )
        self.assertEqual(item["result"]["source_tier"], "tier2")
        self.assertFalse(item["result"]["source_tier_upgraded"])

    def test_invalid_source_tier_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(
                weekly_plan=self.weekly_plan(source_tier="tier9"),
            )

    def test_invalid_week_key_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "week_key"):
            self.evaluate(
                weekly_plan=self.weekly_plan(week_key="W38"),
            )

    def test_invalid_window_date_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "window dates"):
            self.evaluate(
                weekly_plan=self.weekly_plan(window_start="Sept 15"),
            )

    def test_reverse_window_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "precedes"):
            self.evaluate(
                weekly_plan=self.weekly_plan(
                    window_start="2026-09-21",
                    window_end="2026-09-15",
                ),
            )

    def test_invalid_plan_status_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "status"):
            self.evaluate(
                weekly_plan=self.weekly_plan(status="RUNNING"),
            )

    def test_invalid_guardrails_shape_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "guardrails"):
            self.evaluate(
                weekly_plan=self.weekly_plan(guardrails="no"),
            )

    def test_invalid_measures_shape_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "measures"):
            self.evaluate(
                weekly_plan=self.weekly_plan(measures="no"),
            )

    def test_missing_weekly_plan_field_is_rejected(self):
        plan = self.weekly_plan()
        plan["primary_objective"] = ""
        with self.assertRaisesRegex(ValueError, "fields are required"):
            self.evaluate(weekly_plan=plan)

    def test_invalid_growth_state_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "growth_state"):
            self.evaluate(growth_state={"status": "ACTIVE"})

    def test_invalid_growth_state_boolean_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "boolean"):
            self.evaluate(
                growth_state=self.growth_state(historical="no"),
            )

    def test_invalid_prior_shape_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "prior_weekly_result"):
            self.evaluate(prior_weekly_result="bad")

    def test_invalid_prior_week_key_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "week_key/status"):
            self.evaluate(
                prior_weekly_result={
                    "week_key": "bad",
                    "status": "ACTIVE",
                },
            )

    def test_invalid_run_context_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "run_context"):
            self.evaluate(run_context="EOD")

    def test_invalid_state_horizon_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "state_horizon"):
            self.evaluate(state_horizon="tomorrow")

    def test_changed_horizon_creates_new_receipt_but_same_objective(self):
        first = self.evaluate()
        second = self.evaluate(
            run_context="MORNING",
            state_horizon="2026-09-16T06:00:00-05:00",
            growth_state=self.growth_state(
                state_ref="thor-growth:next-day",
                source_horizon="2026-09-16T06:00:00-05:00",
            ),
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["objective_id"], second["objective_id"])

    def test_list_can_filter_week_key(self):
        self.evaluate()
        items = self.engine.list_evaluations(
            self.relation["relation_id"],
            week_key="2026-W38",
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["week_key"], "2026-W38")

    def test_readback_verification_passes(self):
        item = self.evaluate()
        verification = self.engine.verify_evaluation(item["evaluation_id"])
        self.assertTrue(verification["ok"])
        self.assertEqual(verification["errors"], [])

    def test_evaluation_row_tamper_is_detected(self):
        item = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE weekly_growth_objective_evaluations
                SET status='CLOSED'
                WHERE evaluation_id=?
                """,
                (item["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(item["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("status_mismatch", verification["errors"])

    def test_stored_objective_plan_tamper_is_detected(self):
        item = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT plan_json FROM weekly_growth_objectives
                WHERE objective_id=?
                """,
                (item["objective_id"],),
            ).fetchone()
            plan = json.loads(row["plan_json"])
            plan["primary_objective"] = "tampered"
            con.execute(
                """
                UPDATE weekly_growth_objectives
                SET plan_json=?
                WHERE objective_id=?
                """,
                (
                    json.dumps(
                        plan,
                        sort_keys=True,
                        separators=(",", ":"),
                    ),
                    item["objective_id"],
                ),
            )
        verification = self.engine.verify_evaluation(item["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("stored_objective_plan_mismatch", verification["errors"])

    def test_stored_objective_hash_tamper_is_detected(self):
        item = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE weekly_growth_objectives
                SET source_manifest_sha256='tampered'
                WHERE objective_id=?
                """,
                (item["objective_id"],),
            )
        verification = self.engine.verify_evaluation(item["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("stored_objective_hash_mismatch", verification["errors"])

    def test_relation_identity_isolated(self):
        other = self.store.create_relation(
            person_a_id="person-thor-2",
            person_b_id="person-ellie-2",
            label="Learning Thor two",
            actor="owner-admin",
        )
        first = self.evaluate()
        second = self.evaluate(relation_id=other["relation_id"])
        self.assertNotEqual(first["objective_id"], second["objective_id"])
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_missing_weekly_source_is_explicit_unknown_no_data(self):
        plan = self.weekly_plan()
        plan.update(
            {
                "source_available": False,
                "window_start": "",
                "window_end": "",
                "status": "",
                "theme": "",
                "thor_side_only": None,
                "primary_objective": "",
                "target_sequence": "",
                "observation_rule": "",
                "success_definition": "",
                "measures": [],
                "guardrails": [],
            }
        )
        item = self.evaluate(weekly_plan=plan)
        self.assertEqual(
            item["result_state"],
            "UNKNOWN_NO_WEEKLY_GROWTH_OBJECTIVE_SOURCE",
        )
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(item["live_active"])
        self.assertIsNone(item["objective_id"])
        self.assertIsNone(
            self.engine.current_objective(
                self.relation["relation_id"],
                week_key="2026-W38",
            )
        )

    def test_historical_growth_context_cannot_activate_live_objective(self):
        item = self.evaluate(
            growth_state=self.growth_state(historical=True),
        )
        self.assertEqual(
            item["result_state"],
            "UNKNOWN_HISTORICAL_GROWTH_CONTEXT",
        )
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertIsNone(item["live_active"])
        self.assertIsNone(item["objective_id"])

    def test_invalid_source_available_flag_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "source_available"):
            self.evaluate(
                weekly_plan=self.weekly_plan(source_available="no"),
            )

    def test_metadata_locks_transaction_boundaries(self):
        metadata = self.evaluate()["metadata"]
        self.assertEqual(metadata["source_capability"], "CAP-176")
        self.assertTrue(
            metadata["same_week_next_morning_objective_persists"]
        )
        self.assertEqual(
            metadata["band_consolidation_owner"],
            "CAP-177 / transaction 187",
        )
        self.assertEqual(
            metadata["transmission_metric_owner"],
            "CAP-178 / transaction 188",
        )
        self.assertFalse(metadata["band_consolidation_mode_implemented_here"])
        self.assertFalse(metadata["transmission_metric_implemented_here"])


if __name__ == "__main__":
    unittest.main()
