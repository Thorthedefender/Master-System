import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_growth_acceptance_feedback import (
    GrowthAcceptanceFeedbackEngine,
    SCHEMA,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class GrowthAcceptanceFeedbackTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.store = RelationalCalibrationStore(root / "relational.sqlite3")
        self.relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-counterpart",
            label="Learning Thor",
            actor="owner-admin",
        )
        self.engine = GrowthAcceptanceFeedbackEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @property
    def relation_id(self):
        return self.relation["relation_id"]

    def evaluate(self, **overrides):
        args = {
            "relation_id": self.relation_id,
            "local_date": "2026-09-18",
            "run_context": "OWNER_REVIEW",
            "state_horizon": "2026-09-18T20:00:00-05:00",
            "subject_key": "growth-engine-v2",
            "subject_version": "v2",
            "rating": 9.5,
            "concrete_defects": [],
            "source_ref": "conversation:C02:acceptance-review",
            "source_tier": "tier1",
            "note": "CAP-182 fixture",
            "actor": "owner-admin",
        }
        args.update(overrides)
        return self.engine.evaluate(**args)

    def test_score_only_feedback_preserves_zero_to_ten_scale(self):
        item = self.evaluate(rating=9.5)
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["status"], "SCORE_RECORDED")
        self.assertEqual(
            item["result_state"],
            "GROWTH_ACCEPTANCE_SCORE_FEEDBACK_RECORDED",
        )
        self.assertEqual(item["rating"], 9.5)
        self.assertEqual(item["result"]["rating_scale"], "0-10")
        self.assertFalse(
            item["result"]["relational_score_normalization_performed"]
        )
        self.assertEqual(item["defect_count"], 0)

    def test_concrete_defects_create_repair_feedback_without_auto_repair(self):
        item = self.evaluate(
            rating=8,
            concrete_defects=[
                {
                    "defect_id": "dashboard-missing",
                    "component": "dashboard",
                    "summary": "Required dashboard section is missing",
                    "detail": "Morning brief omitted a required section.",
                }
            ],
        )
        self.assertEqual(item["status"], "REPAIR_FEEDBACK")
        self.assertEqual(
            item["result_state"],
            "GROWTH_ACCEPTANCE_REPAIR_FEEDBACK_RECORDED",
        )
        self.assertEqual(item["defect_count"], 1)
        self.assertTrue(item["result"]["repair_review_signal"])
        self.assertFalse(item["result"]["automatic_repair_executed"])
        self.assertEqual(
            item["concrete_defects"][0]["defect_id"],
            "dashboard-missing",
        )

    def test_string_defect_is_preserved_as_explicit_source_defect(self):
        item = self.evaluate(
            concrete_defects=["Writeback receipt failed readback."],
        )
        self.assertEqual(item["defect_count"], 1)
        self.assertEqual(
            item["concrete_defects"][0]["detail"],
            "Writeback receipt failed readback.",
        )
        self.assertFalse(item["result"]["defects_invented"])

    def test_source_acceptance_progression_is_preserved(self):
        ratings = [4, 7, 8, 9, 9.5, 9.9]
        dates = [
            "2026-09-10",
            "2026-09-11",
            "2026-09-12",
            "2026-09-13",
            "2026-09-14",
            "2026-09-15",
        ]
        states = []
        for index, (date, rating) in enumerate(zip(dates, ratings)):
            item = self.evaluate(
                local_date=date,
                rating=rating,
                source_ref=f"conversation:C02:acceptance-{index}",
            )
            states.append(item["progression_state"])

        self.assertEqual(states[0], "FIRST_RATING")
        self.assertEqual(states[1:], ["IMPROVED"] * 5)
        report = self.engine.progression(
            self.relation_id,
            subject_key="growth-engine-v2",
        )
        self.assertEqual(
            [row["rating"] for row in report["ratings"]],
            [4.0, 7.0, 8.0, 9.0, 9.5, 9.9],
        )
        self.assertFalse(report["relational_state_movement"])

    def test_regression_and_unchanged_are_recorded_not_reinterpreted(self):
        first = self.evaluate(
            local_date="2026-09-17",
            rating=9,
            source_ref="conversation:C02:rating-9",
        )
        second = self.evaluate(
            local_date="2026-09-18",
            rating=8,
            source_ref="conversation:C02:rating-8",
        )
        third = self.evaluate(
            local_date="2026-09-19",
            rating=8,
            source_ref="conversation:C02:rating-8-repeat",
        )
        self.assertEqual(first["progression_state"], "FIRST_RATING")
        self.assertEqual(second["progression_state"], "REGRESSED")
        self.assertEqual(second["rating_delta"], -1.0)
        self.assertEqual(third["progression_state"], "UNCHANGED")

    def test_out_of_order_historical_rating_does_not_use_future_rating(self):
        self.evaluate(
            local_date="2026-09-18",
            rating=9,
            source_ref="conversation:C02:later",
        )
        older = self.evaluate(
            local_date="2026-09-17",
            rating=7,
            source_ref="conversation:C02:older",
        )
        self.assertEqual(older["progression_state"], "FIRST_RATING")
        self.assertIsNone(older["previous_rating"])

    def test_subjects_have_independent_progression(self):
        self.evaluate(
            rating=8,
            subject_key="growth-engine-v2",
            source_ref="conversation:C02:growth-engine",
        )
        other = self.evaluate(
            rating=6,
            subject_key="morning-operating-brief",
            source_ref="conversation:C02:brief",
        )
        self.assertEqual(other["progression_state"], "FIRST_RATING")
        self.assertIsNone(other["previous_rating"])

    def test_high_acceptance_does_not_apply_transaction_193_freeze(self):
        item = self.evaluate(
            rating=9.9,
            concrete_defects=[],
            source_ref="conversation:C02:9.9",
        )
        self.assertFalse(item["result"]["accepted_system_freeze_applied"])
        self.assertEqual(
            item["metadata"]["accepted_system_freeze_owner"],
            "CAP-183 / transaction 193",
        )

    def test_high_acceptance_with_concrete_defect_still_records_defect(self):
        item = self.evaluate(
            rating=9.9,
            concrete_defects=["Concrete regression remains."],
            source_ref="conversation:C03:9.9-with-defect",
        )
        self.assertEqual(item["status"], "REPAIR_FEEDBACK")
        self.assertEqual(item["defect_count"], 1)
        self.assertFalse(item["result"]["accepted_system_freeze_applied"])

    def test_feedback_cannot_move_relational_or_counterpart_state(self):
        item = self.evaluate()
        for key in (
            "relational_state_movement",
            "relationship_state_mutated",
            "counterpart_state_mutated",
            "raw_evidence_mutated",
            "calibration_mutated",
            "gates_mutated",
            "consent_mutated",
            "automatic_behavior_executed",
        ):
            self.assertFalse(item["result"][key])

    def test_rating_range_and_type_are_validated(self):
        for bad in (-0.1, 10.1, True, "not-a-number"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    self.evaluate(
                        rating=bad,
                        source_ref=f"fixture:bad:{bad}",
                    )

    def test_defect_shape_and_identity_are_validated(self):
        with self.assertRaises(ValueError):
            self.evaluate(concrete_defects=[{}])
        with self.assertRaises(ValueError):
            self.evaluate(
                concrete_defects=[
                    {"defect_id": "same", "summary": "one"},
                    {"defect_id": "same", "summary": "two"},
                ]
            )

    def test_run_context_source_tier_and_date_are_validated(self):
        with self.assertRaises(ValueError):
            self.evaluate(run_context="MORNING")
        with self.assertRaises(ValueError):
            self.evaluate(source_tier="tier9")
        with self.assertRaises(ValueError):
            self.evaluate(local_date="09/18/2026")

    def test_equivalent_request_deduplicates(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["deduplicated"])
        self.assertTrue(second["verification"]["ok"])

    def test_changed_rating_or_defect_creates_new_receipt(self):
        first = self.evaluate(
            rating=8,
            source_ref="conversation:C02:review",
        )
        second = self.evaluate(
            rating=9,
            source_ref="conversation:C02:review",
        )
        third = self.evaluate(
            rating=9,
            concrete_defects=["One concrete defect."],
            source_ref="conversation:C02:review",
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertNotEqual(second["evaluation_id"], third["evaluation_id"])

    def test_filters_and_latest_are_subject_and_date_scoped(self):
        self.evaluate(
            local_date="2026-09-17",
            rating=8,
            source_ref="fixture:17",
        )
        latest = self.evaluate(
            local_date="2026-09-18",
            rating=9,
            source_ref="fixture:18",
        )
        other = self.evaluate(
            local_date="2026-09-18",
            subject_key="dashboard",
            rating=7,
            source_ref="fixture:dashboard",
        )
        filtered = self.engine.list_evaluations(
            self.relation_id,
            subject_key="growth-engine-v2",
            local_date="2026-09-18",
        )
        self.assertEqual(len(filtered), 1)
        self.assertEqual(filtered[0]["evaluation_id"], latest["evaluation_id"])
        self.assertNotEqual(latest["evaluation_id"], other["evaluation_id"])

    def test_readback_tamper_is_detected(self):
        item = self.evaluate()
        with self.store.connect() as con:
            result = dict(item["result"])
            result["relational_state_movement"] = True
            con.execute(
                """
                UPDATE growth_acceptance_feedback_evaluations
                SET result_json=?
                WHERE evaluation_id=?
                """,
                (json.dumps(result), item["evaluation_id"]),
            )
        verification = self.engine.verify_evaluation(item["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("RESULT_MISMATCH", verification["errors"])
        self.assertIn("RELATIONAL_STATE_FIREWALL", verification["errors"])


if __name__ == "__main__":
    unittest.main()
