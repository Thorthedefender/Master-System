import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_do_not_chase_guardrail import (
    DoNotChaseGuardrailEngine,
    SCHEMA,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class DoNotChaseGuardrailTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-counterpart",
            label="Learning Thor",
        )
        self.relation_id = relation["relation_id"]
        self.engine = DoNotChaseGuardrailEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def weekly(**overrides):
        item = {
            "source_available": True,
            "objective_id": "weekly-growth-objective-w38",
            "week_key": "2026-W38",
            "status": "ACTIVE",
            "theme": "BAND CONSOLIDATION",
            "primary_objective": (
                "Solidify the current affection operating band rather than "
                "trying to raise R."
            ),
            "observation_rule": (
                "R = observe transmission quality, not chase elevation"
            ),
            "guardrails": [
                "Stay inside currently demonstrated Aff/R bands.",
                "Do not deliberately probe the frontier.",
                "Do not increase pressure to force data.",
                "Let counterpart-originated returns determine receive credit.",
                "Explicit boundaries and gates override numerical objectives.",
            ],
            "thor_side_only": True,
            "source_ref": "GE_Weekly_Goals_2026-W38.md",
            "source_tier": "tier1",
            "historical": False,
            "contradictory": False,
        }
        item.update(overrides)
        return item

    @staticmethod
    def frontier(**overrides):
        item = {
            "source_available": True,
            "state_ref": "frontier:2026-W38",
            "current_supported_frontier": "demonstrated Aff/R operating bands",
            "high_state": True,
            "source_ref": "frontier-state:2026-09-16",
            "source_tier": "tier1",
            "source_horizon": "2026-09-16T06:00:00-05:00",
            "historical": False,
            "contradictory": False,
        }
        item.update(overrides)
        return item

    def evaluate(self, **overrides):
        args = {
            "relation_id": self.relation_id,
            "run_context": "MORNING",
            "state_horizon": "2026-09-16T06:00:00-05:00",
            "weekly_objective": self.weekly(),
            "frontier_context": self.frontier(),
            "note": "CAP-187 fixture",
        }
        args.update(overrides)
        return self.engine.evaluate(**args)

    def test_active_weekly_plan_and_frontier_activate_guardrail(self):
        item = self.evaluate()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["result_state"], "DO_NOT_CHASE_GUARDRAIL_ACTIVE")
        self.assertEqual(item["status"], "ACTIVE")
        self.assertTrue(item["guardrail_active"])

    def test_active_guardrail_forbids_chase_probe_and_pressure(self):
        result = self.evaluate()["result"]
        self.assertFalse(result["chase_elevation_allowed"])
        self.assertFalse(result["frontier_probe_allowed"])
        self.assertFalse(result["pressure_for_data_allowed"])
        self.assertFalse(result["relationship_experiment_allowed"])

    def test_active_guardrail_preserves_natural_observation(self):
        result = self.evaluate()["result"]
        self.assertTrue(result["observe_natural_return_only"])
        self.assertTrue(result["stay_within_demonstrated_band"])
        self.assertTrue(result["boundaries_and_gates_override_objectives"])

    def test_high_state_is_context_not_permission(self):
        item = self.evaluate(frontier_context=self.frontier(high_state=True))
        self.assertTrue(item["high_state_context"])
        self.assertFalse(item["result"]["chase_elevation_allowed"])

    def test_non_high_state_does_not_disable_source_guardrail(self):
        item = self.evaluate(frontier_context=self.frontier(high_state=False))
        self.assertFalse(item["high_state_context"])
        self.assertTrue(item["guardrail_active"])

    def test_missing_high_state_classification_is_preserved(self):
        item = self.evaluate(frontier_context=self.frontier(high_state=None))
        self.assertIsNone(item["high_state_context"])
        self.assertTrue(item["guardrail_active"])

    def test_missing_weekly_source_is_unknown(self):
        item = self.evaluate(
            weekly_objective={
                "source_available": False,
                "week_key": "2026-W38",
                "source_ref": "weekly:missing",
            }
        )
        self.assertEqual(
            item["result_state"],
            "UNKNOWN_NO_DO_NOT_CHASE_WEEKLY_PLAN",
        )
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(item["guardrail_active"])

    def test_missing_frontier_source_is_unknown(self):
        item = self.evaluate(
            frontier_context={
                "source_available": False,
                "source_ref": "frontier:missing",
                "source_horizon": "2026-09-16T06:00:00-05:00",
            }
        )
        self.assertEqual(
            item["result_state"],
            "UNKNOWN_NO_DO_NOT_CHASE_FRONTIER_CONTEXT",
        )
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")

    def test_historical_weekly_source_is_receipt_only(self):
        item = self.evaluate(
            weekly_objective=self.weekly(historical=True)
        )
        self.assertEqual(
            item["result_state"],
            "HISTORICAL_DO_NOT_CHASE_RECEIPT_ONLY",
        )
        self.assertEqual(item["status"], "HISTORICAL_ONLY")

    def test_historical_frontier_is_receipt_only(self):
        item = self.evaluate(
            frontier_context=self.frontier(historical=True)
        )
        self.assertEqual(item["status"], "HISTORICAL_ONLY")

    def test_contradictory_weekly_context_is_preserved(self):
        item = self.evaluate(
            weekly_objective=self.weekly(contradictory=True)
        )
        self.assertEqual(
            item["result_state"],
            "CONTRADICTORY_DO_NOT_CHASE_CONTEXT",
        )
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")

    def test_contradictory_frontier_context_is_preserved(self):
        item = self.evaluate(
            frontier_context=self.frontier(contradictory=True)
        )
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")

    def test_planned_weekly_objective_is_noop(self):
        item = self.evaluate(
            weekly_objective=self.weekly(status="PLANNED")
        )
        self.assertEqual(
            item["result_state"],
            "DO_NOT_CHASE_GUARDRAIL_NOT_ACTIVE",
        )
        self.assertEqual(item["status"], "NO_OP")
        self.assertFalse(item["guardrail_active"])

    def test_closed_weekly_objective_is_noop(self):
        item = self.evaluate(
            weekly_objective=self.weekly(status="CLOSED")
        )
        self.assertEqual(item["status"], "NO_OP")

    def test_complete_weekly_objective_is_noop(self):
        item = self.evaluate(
            weekly_objective=self.weekly(status="COMPLETE")
        )
        self.assertEqual(item["status"], "NO_OP")

    def test_non_thor_side_weekly_objective_is_unknown(self):
        item = self.evaluate(
            weekly_objective=self.weekly(thor_side_only=False)
        )
        self.assertEqual(
            item["result_state"],
            "UNKNOWN_NON_THOR_WEEKLY_OBJECTIVE",
        )
        self.assertEqual(item["status"], "UNKNOWN")

    def test_missing_no_chase_observation_rule_keeps_contract_unknown(self):
        item = self.evaluate(
            weekly_objective=self.weekly(
                observation_rule="Observe transmission quality."
            )
        )
        self.assertEqual(
            item["result_state"],
            "UNKNOWN_DO_NOT_CHASE_CONTRACT_INCOMPLETE",
        )
        self.assertFalse(
            item["result"]["contract_checks"]["observe_not_chase"]
        )

    def test_missing_frontier_probe_guard_keeps_contract_unknown(self):
        weekly = self.weekly()
        weekly["guardrails"] = [
            value
            for value in weekly["guardrails"]
            if "probe the frontier" not in value
        ]
        item = self.evaluate(weekly_objective=weekly)
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertFalse(
            item["result"]["contract_checks"]["no_frontier_probe"]
        )

    def test_missing_pressure_guard_keeps_contract_unknown(self):
        weekly = self.weekly()
        weekly["guardrails"] = [
            value
            for value in weekly["guardrails"]
            if "pressure to force data" not in value
        ]
        item = self.evaluate(weekly_objective=weekly)
        self.assertFalse(
            item["result"]["contract_checks"]["no_pressure_for_data"]
        )

    def test_missing_boundary_override_keeps_contract_unknown(self):
        weekly = self.weekly()
        weekly["guardrails"] = [
            value
            for value in weekly["guardrails"]
            if "boundaries and gates override" not in value
        ]
        item = self.evaluate(weekly_objective=weekly)
        self.assertFalse(
            item["result"]["contract_checks"]["boundary_gate_override"]
        )

    def test_positive_receive_never_becomes_escalation_permission(self):
        self.assertFalse(
            self.evaluate()["result"][
                "positive_receive_is_escalation_permission"
            ]
        )

    def test_missing_evidence_never_becomes_probe_recommendation(self):
        self.assertFalse(
            self.evaluate()["result"][
                "missing_evidence_is_probe_recommendation"
            ]
        )

    def test_guardrail_does_not_execute_behavior(self):
        result = self.evaluate()["result"]
        self.assertFalse(result["guardrail_executes_behavior"])
        self.assertFalse(result["automatic_behavior_executed"])

    def test_authority_firewalls_are_explicit(self):
        result = self.evaluate()["result"]
        for key in (
            "counterpart_hidden_state_inferred",
            "relationship_state_mutated",
            "counterpart_state_mutated",
            "raw_evidence_mutated",
            "calibration_mutated",
            "gates_mutated",
            "consent_mutated",
            "automatic_behavior_executed",
        ):
            self.assertFalse(result[key])

    def test_invalid_weekly_status_and_tier_are_rejected(self):
        with self.assertRaises(ValueError):
            self.evaluate(
                weekly_objective=self.weekly(status="MAYBE")
            )
        with self.assertRaises(ValueError):
            self.evaluate(
                weekly_objective=self.weekly(source_tier="tier9")
            )

    def test_invalid_frontier_high_state_and_tier_are_rejected(self):
        with self.assertRaises(ValueError):
            self.evaluate(
                frontier_context=self.frontier(high_state="yes")
            )
        with self.assertRaises(ValueError):
            self.evaluate(
                frontier_context=self.frontier(source_tier="tier9")
            )

    def test_invalid_run_context_is_rejected(self):
        with self.assertRaises(ValueError):
            self.evaluate(run_context="MAYBE")

    def test_equivalent_evaluation_deduplicates(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["deduplicated"])
        self.assertTrue(second["verification"]["ok"])

    def test_changed_frontier_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            frontier_context=self.frontier(
                state_ref="frontier:changed",
                current_supported_frontier="lower demonstrated operating band",
                source_ref="frontier-state:changed",
            )
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_week_filtering_returns_matching_receipts(self):
        first = self.evaluate()
        second = self.evaluate(
            weekly_objective=self.weekly(
                objective_id="weekly-growth-objective-w39",
                week_key="2026-W39",
                source_ref="weekly:w39",
            )
        )
        rows = self.engine.list_evaluations(
            self.relation_id,
            week_key="2026-W38",
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["evaluation_id"], first["evaluation_id"])
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_metadata_preserves_scope_separation(self):
        metadata = self.evaluate()["metadata"]
        self.assertEqual(
            metadata["foundation_transactions"],
            [12, 115, 186, 187],
        )
        self.assertFalse(
            metadata["cap156_no_probe_recommendation_replaced"]
        )
        self.assertFalse(
            metadata["cap177_band_consolidation_replaced"]
        )

    def test_readback_tamper_is_detected(self):
        item = self.evaluate()
        with self.store.connect() as con:
            result = dict(item["result"])
            result["frontier_probe_allowed"] = True
            con.execute(
                """
                UPDATE do_not_chase_guardrail_evaluations
                SET result_json=?
                WHERE evaluation_id=?
                """,
                (json.dumps(result), item["evaluation_id"]),
            )
        verification = self.engine.verify_evaluation(item["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("RESULT_MISMATCH", verification["errors"])
        self.assertIn(
            "ACTIVE_GUARDRAIL_FIREWALL:frontier_probe_allowed",
            verification["errors"],
        )


if __name__ == "__main__":
    unittest.main()
