import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_weekly_band_consolidation import (
    SCHEMA,
    WeeklyBandConsolidationEngine,
)


class WeeklyBandConsolidationTests(unittest.TestCase):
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
        self.engine = WeeklyBandConsolidationEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def weekly(self, **overrides):
        item = {
            "objective_id": "weekly-growth-objective-w38",
            "week_key": "2026-W38",
            "status": "ACTIVE",
            "theme": "BAND CONSOLIDATION",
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
            "guardrails": [
                "Stay inside currently demonstrated Aff/R bands.",
                "Do not deliberately probe the frontier.",
                "Do not increase pressure to force data.",
                "Let counterpart-originated returns determine receive credit.",
                "Explicit boundaries and gates override numerical objectives.",
                "No consent inference from Aff/R wall values.",
                "Do not convert Thor regulation into counterpart state movement.",
            ],
            "thor_side_only": True,
            "source_ref": "GE_Weekly_Goals_2026-W38.md",
            "source_tier": "tier1",
            "historical": False,
            "contradictory": False,
            "source_available": True,
        }
        item.update(overrides)
        return item

    def wall(self, **overrides):
        item = {
            "state_ref": "wall:2026-09-16:morning",
            "status": "CURRENT",
            "aff_band": "source-demonstrated-aff-band",
            "r_band": "source-demonstrated-r-band",
            "source_ref": "live-wall:2026-09-16",
            "source_tier": "tier1",
            "source_horizon": "2026-09-16T06:00:00-05:00",
            "historical": False,
            "contradictory": False,
            "source_available": True,
        }
        item.update(overrides)
        return item

    def thor(self, **overrides):
        item = {
            "state_ref": "thor-growth:2026-09-16:morning",
            "status": "REGULATED_FUNCTIONING",
            "source_ref": "thor-state:2026-09-16",
            "source_tier": "tier1",
            "source_horizon": "2026-09-16T06:00:00-05:00",
            "historical": False,
            "contradictory": False,
            "source_available": True,
        }
        item.update(overrides)
        return item

    def evaluate(self, **overrides):
        args = {
            "relation_id": self.relation["relation_id"],
            "run_context": "MORNING",
            "state_horizon": "2026-09-16T06:00:00-05:00",
            "weekly_objective": self.weekly(),
            "wall_state": self.wall(),
            "thor_state": self.thor(),
            "note": "CAP-177 fixture",
            "actor": "owner-admin",
        }
        args.update(overrides)
        return self.engine.evaluate(**args)

    def test_w38_band_consolidation_mode_is_active(self):
        item = self.evaluate()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(
            item["result_state"],
            "WEEKLY_BAND_CONSOLIDATION_ACTIVE",
        )
        self.assertEqual(item["status"], "ACTIVE")
        self.assertTrue(item["mode_active"])

    def test_target_sequence_is_preserved(self):
        result = self.evaluate()["result"]
        self.assertEqual(
            result["target_sequence"],
            "Aff band stabilize -> densify -> normalize -> reduce variance",
        )

    def test_r_is_observational_not_elevation_target(self):
        result = self.evaluate()["result"]
        self.assertTrue(result["observe_natural_r_only"])
        self.assertFalse(result["raise_r_target"])

    def test_numerical_r_increase_not_required_for_success(self):
        result = self.evaluate()["result"]
        self.assertFalse(
            result["numerical_r_increase_required_for_success"]
        )

    def test_current_wall_bands_are_read_only_context(self):
        result = self.evaluate()["result"]
        self.assertEqual(
            result["current_aff_band"],
            "source-demonstrated-aff-band",
        )
        self.assertEqual(
            result["current_r_band"],
            "source-demonstrated-r-band",
        )
        self.assertFalse(result["aff_center_moved"])
        self.assertFalse(result["r_center_moved"])

    def test_relationship_experiment_is_forbidden(self):
        result = self.evaluate()["result"]
        self.assertFalse(result["relationship_experiment_allowed"])

    def test_frontier_probe_is_forbidden(self):
        self.assertFalse(self.evaluate()["result"]["frontier_probe_allowed"])

    def test_pressure_for_data_is_forbidden(self):
        self.assertFalse(
            self.evaluate()["result"]["pressure_for_data_allowed"]
        )

    def test_counterpart_origin_controls_receive_credit(self):
        self.assertTrue(
            self.evaluate()["result"][
                "counterpart_origin_required_for_receive_credit"
            ]
        )

    def test_boundaries_and_gates_override_objectives(self):
        self.assertTrue(
            self.evaluate()["result"][
                "boundaries_and_gates_override_objectives"
            ]
        )

    def test_wall_values_do_not_imply_consent(self):
        self.assertFalse(
            self.evaluate()["result"]["wall_values_imply_consent"]
        )

    def test_thor_regulation_does_not_move_counterpart_state(self):
        self.assertFalse(
            self.evaluate()["result"][
                "thor_regulation_moves_counterpart_state"
            ]
        )

    def test_cap178_metric_is_not_computed(self):
        self.assertFalse(
            self.evaluate()["result"]["eta_r_given_aff_computed"]
        )

    def test_planned_objective_is_no_op(self):
        item = self.evaluate(
            weekly_objective=self.weekly(status="PLANNED")
        )
        self.assertEqual(item["status"], "NO_OP")
        self.assertFalse(item["mode_active"])

    def test_closed_objective_is_no_op(self):
        item = self.evaluate(
            weekly_objective=self.weekly(status="CLOSED")
        )
        self.assertEqual(item["status"], "NO_OP")
        self.assertFalse(item["mode_active"])

    def test_complete_objective_is_no_op(self):
        item = self.evaluate(
            weekly_objective=self.weekly(status="COMPLETE")
        )
        self.assertEqual(item["status"], "NO_OP")
        self.assertFalse(item["mode_active"])

    def test_non_band_theme_is_no_op(self):
        item = self.evaluate(
            weekly_objective=self.weekly(theme="SKILL AUTOMATICITY")
        )
        self.assertEqual(
            item["result_state"],
            "WEEKLY_BAND_CONSOLIDATION_NOT_SELECTED",
        )
        self.assertEqual(item["status"], "NO_OP")

    def test_missing_weekly_objective_is_unknown_no_data(self):
        item = self.evaluate(weekly_objective=None)
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(item["mode_active"])

    def test_explicit_unavailable_weekly_objective_is_unknown_no_data(self):
        item = self.evaluate(
            weekly_objective={
                "source_available": False,
                "week_key": "2026-W38",
                "source_ref": "weekly-head:missing",
                "historical": False,
                "contradictory": False,
            }
        )
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")

    def test_missing_wall_state_is_unknown_no_data(self):
        item = self.evaluate(wall_state=None)
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")

    def test_missing_thor_state_is_unknown_no_data(self):
        item = self.evaluate(thor_state=None)
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")

    def test_historical_weekly_objective_is_receipt_only(self):
        item = self.evaluate(
            weekly_objective=self.weekly(historical=True)
        )
        self.assertEqual(item["status"], "HISTORICAL_ONLY")
        self.assertIsNone(item["mode_active"])

    def test_historical_wall_context_cannot_activate_mode(self):
        item = self.evaluate(wall_state=self.wall(historical=True))
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertIsNone(item["mode_active"])

    def test_historical_thor_context_cannot_activate_mode(self):
        item = self.evaluate(thor_state=self.thor(historical=True))
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertIsNone(item["mode_active"])

    def test_weekly_objective_contradiction_is_preserved(self):
        item = self.evaluate(
            weekly_objective=self.weekly(contradictory=True)
        )
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")
        self.assertIsNone(item["mode_active"])

    def test_non_thor_side_objective_is_contradiction(self):
        item = self.evaluate(
            weekly_objective=self.weekly(thor_side_only=False)
        )
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")

    def test_wall_contradiction_is_preserved(self):
        item = self.evaluate(wall_state=self.wall(contradictory=True))
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")

    def test_thor_contradiction_is_preserved(self):
        item = self.evaluate(thor_state=self.thor(contradictory=True))
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")

    def test_week_start_context_is_supported(self):
        item = self.evaluate(run_context="WEEK_START")
        self.assertEqual(item["run_context"], "WEEK_START")

    def test_review_context_is_supported(self):
        item = self.evaluate(run_context="REVIEW")
        self.assertEqual(item["run_context"], "REVIEW")

    def test_unsupported_run_context_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "run_context"):
            self.evaluate(run_context="EOD")

    def test_invalid_weekly_status_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "status"):
            self.evaluate(
                weekly_objective=self.weekly(status="RUNNING")
            )

    def test_invalid_weekly_source_tier_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(
                weekly_objective=self.weekly(source_tier="tier9")
            )

    def test_invalid_wall_source_tier_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(wall_state=self.wall(source_tier="tier9"))

    def test_invalid_thor_source_tier_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(thor_state=self.thor(source_tier="tier9"))

    def test_invalid_guardrails_shape_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "guardrails"):
            self.evaluate(
                weekly_objective=self.weekly(guardrails="no")
            )

    def test_identical_request_deduplicates(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_horizon_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            state_horizon="2026-09-16T07:00:00-05:00"
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_latest_evaluation_reads_current_mode(self):
        item = self.evaluate()
        latest = self.engine.latest_evaluation(
            self.relation["relation_id"],
            week_key="2026-W38",
        )
        self.assertEqual(latest["evaluation_id"], item["evaluation_id"])

    def test_list_can_filter_week(self):
        self.evaluate()
        items = self.engine.list_evaluations(
            self.relation["relation_id"],
            week_key="2026-W38",
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["week_key"], "2026-W38")

    def test_authority_and_mutation_firewalls(self):
        item = self.evaluate()
        self.assertFalse(item["source_evidence_mutated"])
        self.assertFalse(item["ellie_state_mutated"])
        self.assertFalse(item["relationship_wall_mutated"])
        self.assertFalse(item["gates_mutated"])
        self.assertFalse(item["consent_mutated"])
        self.assertFalse(item["calibration_mutated"])
        self.assertFalse(item["mode_executed_behavior"])

    def test_result_creates_no_selection_enactment_or_consent(self):
        result = self.evaluate()["result"]
        self.assertFalse(result["selection_created"])
        self.assertFalse(result["enactment_created"])
        self.assertFalse(result["consent_inferred"])
        self.assertFalse(result["relationship_state_moved"])

    def test_relation_identity_is_part_of_fingerprint(self):
        other = self.store.create_relation(
            person_a_id="person-thor-2",
            person_b_id="person-ellie-2",
            label="Learning Thor two",
            actor="owner-admin",
        )
        first = self.evaluate()
        second = self.evaluate(relation_id=other["relation_id"])
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_readback_verification_passes(self):
        item = self.evaluate()
        verification = self.engine.verify_evaluation(item["evaluation_id"])
        self.assertTrue(verification["ok"])
        self.assertEqual(verification["errors"], [])

    def test_row_tamper_is_detected(self):
        item = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE weekly_band_consolidation_evaluations
                SET status='NO_OP'
                WHERE evaluation_id=?
                """,
                (item["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(item["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("status_mismatch", verification["errors"])

    def test_result_payload_tamper_is_detected(self):
        item = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT result_json
                FROM weekly_band_consolidation_evaluations
                WHERE evaluation_id=?
                """,
                (item["evaluation_id"],),
            ).fetchone()
            payload = json.loads(row["result_json"])
            payload["raise_r_target"] = True
            con.execute(
                """
                UPDATE weekly_band_consolidation_evaluations
                SET result_json=?
                WHERE evaluation_id=?
                """,
                (
                    json.dumps(
                        payload,
                        sort_keys=True,
                        separators=(",", ":"),
                    ),
                    item["evaluation_id"],
                ),
            )
        verification = self.engine.verify_evaluation(item["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertTrue(
            any(
                "raise_r_target" in error
                or "source_manifest_sha256" in error
                for error in verification["errors"]
            )
        )

    def test_metadata_locks_cap178_separation(self):
        metadata = self.evaluate()["metadata"]
        self.assertEqual(metadata["source_capability"], "CAP-177")
        self.assertEqual(
            metadata["weekly_objective_owner"],
            "CAP-176 / transaction 186",
        )
        self.assertEqual(
            metadata["transmission_metric_owner"],
            "CAP-178 / transaction 188",
        )
        self.assertFalse(metadata["transmission_metric_implemented_here"])


if __name__ == "__main__":
    unittest.main()
