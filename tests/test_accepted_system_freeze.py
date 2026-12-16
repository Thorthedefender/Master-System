import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_accepted_system_freeze import (
    ACCEPTANCE_THRESHOLD,
    AcceptedSystemFreezeEngine,
    SCHEMA,
)
from services.relational.msc_growth_acceptance_feedback import (
    GrowthAcceptanceFeedbackEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class AcceptedSystemFreezeTests(unittest.TestCase):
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
        self.feedback = GrowthAcceptanceFeedbackEngine(self.store)
        self.engine = AcceptedSystemFreezeEngine(
            self.store,
            acceptance_feedback=self.feedback,
        )

    def tearDown(self):
        self.temp.cleanup()

    @property
    def relation_id(self):
        return self.relation["relation_id"]

    def record_feedback(
        self,
        *,
        local_date="2026-09-18",
        rating=9.9,
        subject_key="growth-engine-v2",
        subject_version="v2",
        concrete_defects=None,
        source_ref="conversation:C02:sept18-acceptance",
    ):
        return self.feedback.evaluate(
            relation_id=self.relation_id,
            local_date=local_date,
            run_context="ACCEPTANCE_REVIEW",
            state_horizon=local_date + "T20:00:00-05:00",
            subject_key=subject_key,
            subject_version=subject_version,
            rating=rating,
            concrete_defects=concrete_defects or [],
            source_ref=source_ref,
            source_tier="tier1",
            actor="owner-admin",
        )

    def defect_register(self, items=None, *, available=True):
        if not available:
            return {
                "source_available": False,
                "source_ref": "fixture:defects-unavailable",
                "source_horizon": "2026-09-18T20:05:00-05:00",
            }
        return {
            "source_available": True,
            "items": items or [],
            "source_ref": "fixture:defect-register",
            "source_tier": "tier1",
            "source_horizon": "2026-09-18T20:05:00-05:00",
        }

    def evolution(self, requested=False, *, available=True):
        if not available:
            return {
                "source_available": False,
                "source_ref": "fixture:evolution-unavailable",
                "source_horizon": "2026-09-18T20:05:00-05:00",
            }
        return {
            "source_available": True,
            "requested": requested,
            "request_id": "evolution-1" if requested else None,
            "detail": "Owner explicitly requests next-version work." if requested else None,
            "source_ref": "fixture:evolution-state",
            "source_tier": "tier1",
            "source_horizon": "2026-09-18T20:05:00-05:00",
        }

    def evaluate(self, **overrides):
        args = {
            "relation_id": self.relation_id,
            "local_date": "2026-09-18",
            "run_context": "STABILITY_REVIEW",
            "state_horizon": "2026-09-18T20:05:00-05:00",
            "subject_key": "growth-engine-v2",
            "defect_register": self.defect_register(),
            "evolution_request": self.evolution(False),
            "note": "CAP-183 fixture",
            "actor": "owner-admin",
        }
        args.update(overrides)
        return self.engine.evaluate(**args)

    def test_accepted_system_freezes_at_source_threshold_without_defect(self):
        self.record_feedback(rating=9.9)
        item = self.evaluate()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(ACCEPTANCE_THRESHOLD, 9.9)
        self.assertEqual(item["status"], "FROZEN")
        self.assertEqual(
            item["result_state"],
            "ACCEPTED_SYSTEM_FREEZE_ACTIVE",
        )
        self.assertTrue(item["freeze_active"])
        self.assertFalse(item["repair_allowed"])

    def test_pat070_no_defect_after_99_keeps_repair_cycle_closed(self):
        self.record_feedback(rating=9.9)
        item = self.evaluate(
            run_context="REPAIR_CHECK",
            defect_register=self.defect_register([]),
            evolution_request=self.evolution(False),
        )
        self.assertTrue(item["result"]["accepted_without_defect_stays_frozen"])
        self.assertEqual(item["result"]["unresolved_defect_count"], 0)
        self.assertFalse(item["result"]["repair_allowed"])

    def test_below_threshold_remains_open_for_repair(self):
        self.record_feedback(rating=9.5)
        item = self.evaluate()
        self.assertEqual(item["status"], "OPEN_REPAIR")
        self.assertEqual(
            item["result_state"],
            "ACCEPTED_SYSTEM_NOT_AT_FREEZE_THRESHOLD",
        )
        self.assertFalse(item["freeze_active"])
        self.assertTrue(item["repair_allowed"])

    def test_open_defect_reopens_accepted_system(self):
        self.record_feedback(rating=9.9)
        item = self.evaluate(
            defect_register=self.defect_register(
                [
                    {
                        "defect_id": "writeback-readback",
                        "summary": "Writeback receipt fails readback.",
                        "component": "writeback",
                        "status": "OPEN",
                    }
                ]
            )
        )
        self.assertEqual(item["status"], "OPEN_REPAIR")
        self.assertEqual(
            item["result_state"],
            "ACCEPTED_SYSTEM_REPAIR_REOPENED_FOR_CONCRETE_DEFECT",
        )
        self.assertEqual(item["unresolved_defect_count"], 1)
        self.assertTrue(item["repair_allowed"])

    def test_resolved_defect_does_not_keep_repair_open(self):
        self.record_feedback(
            rating=9.9,
            concrete_defects=[
                {
                    "defect_id": "dashboard-missing",
                    "summary": "Dashboard section missing.",
                }
            ],
        )
        item = self.evaluate(
            defect_register=self.defect_register(
                [
                    {
                        "defect_id": "dashboard-missing",
                        "summary": "Dashboard section missing.",
                        "status": "RESOLVED",
                    }
                ]
            )
        )
        self.assertEqual(item["status"], "FROZEN")
        self.assertEqual(item["unresolved_defect_count"], 0)

    def test_acceptance_defect_not_resolved_in_register_blocks_freeze(self):
        self.record_feedback(
            rating=9.9,
            concrete_defects=[
                {
                    "defect_id": "runtime-head",
                    "summary": "Runtime head is stale.",
                }
            ],
        )
        item = self.evaluate(defect_register=self.defect_register([]))
        self.assertEqual(item["status"], "OPEN_REPAIR")
        self.assertEqual(item["unresolved_defect_count"], 1)
        self.assertEqual(
            item["result"]["unresolved_defects"][0]["reason"],
            "ACCEPTANCE_DEFECT_NOT_RESOLVED_IN_REGISTER",
        )

    def test_explicit_evolution_request_reopens_without_defect(self):
        self.record_feedback(rating=9.9)
        item = self.evaluate(
            run_context="EVOLUTION_REVIEW",
            evolution_request=self.evolution(True),
        )
        self.assertEqual(item["status"], "OPEN_EVOLUTION")
        self.assertEqual(
            item["result_state"],
            "ACCEPTED_SYSTEM_REOPENED_FOR_EXPLICIT_EVOLUTION",
        )
        self.assertTrue(item["repair_allowed"])
        self.assertFalse(item["freeze_active"])

    def test_defect_and_evolution_both_reopen(self):
        self.record_feedback(rating=9.9)
        item = self.evaluate(
            defect_register=self.defect_register(
                [
                    {
                        "defect_id": "bug-1",
                        "summary": "Concrete regression.",
                        "status": "OPEN",
                    }
                ]
            ),
            evolution_request=self.evolution(True),
        )
        self.assertEqual(
            item["result_state"],
            "ACCEPTED_SYSTEM_OPEN_FOR_DEFECT_AND_EVOLUTION",
        )
        self.assertEqual(item["status"], "OPEN_REPAIR")

    def test_missing_defect_register_does_not_mean_no_defect(self):
        self.record_feedback(rating=9.9)
        item = self.evaluate(
            defect_register=self.defect_register(available=False)
        )
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(
            item["result_state"],
            "UNKNOWN_NO_DEFECT_REGISTER",
        )
        self.assertIsNone(item["freeze_active"])
        self.assertIsNone(item["repair_allowed"])
        self.assertFalse(
            item["result"]["missing_defect_register_treated_as_empty"]
        )

    def test_missing_evolution_state_does_not_mean_no_request(self):
        self.record_feedback(rating=9.9)
        item = self.evaluate(
            evolution_request=self.evolution(available=False)
        )
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(
            item["result_state"],
            "UNKNOWN_NO_EVOLUTION_REQUEST_STATE",
        )
        self.assertIsNone(item["repair_allowed"])
        self.assertFalse(
            item["result"]["missing_evolution_state_treated_as_false"]
        )

    def test_missing_acceptance_history_is_unknown(self):
        item = self.evaluate()
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(
            item["result_state"],
            "UNKNOWN_NO_ACCEPTANCE_HISTORY",
        )
        self.assertIsNone(item["acceptance_rating"])

    def test_latest_acceptance_at_or_before_date_prevents_future_leakage(self):
        self.record_feedback(
            local_date="2026-09-17",
            rating=9.5,
            source_ref="fixture:older-rating",
        )
        self.record_feedback(
            local_date="2026-09-19",
            rating=9.9,
            source_ref="fixture:future-rating",
        )
        item = self.evaluate(local_date="2026-09-18")
        self.assertEqual(item["acceptance_rating"], 9.5)
        self.assertEqual(item["status"], "OPEN_REPAIR")

    def test_subject_scoping_prevents_cross_subsystem_acceptance(self):
        self.record_feedback(
            subject_key="growth-engine-v2",
            rating=9.9,
        )
        item = self.evaluate(subject_key="morning-operating-brief")
        self.assertEqual(
            item["result_state"],
            "UNKNOWN_NO_ACCEPTANCE_HISTORY",
        )

    def test_freeze_never_executes_repair_or_mutates_authority(self):
        self.record_feedback(rating=9.9)
        item = self.evaluate()
        for key in (
            "automatic_repair_executed",
            "relationship_state_mutated",
            "counterpart_state_mutated",
            "raw_evidence_mutated",
            "calibration_mutated",
            "gates_mutated",
            "consent_mutated",
            "automatic_behavior_executed",
        ):
            self.assertFalse(item["result"][key])

    def test_invalid_defect_register_is_rejected(self):
        self.record_feedback(rating=9.9)
        with self.assertRaises(ValueError):
            self.evaluate(
                defect_register=self.defect_register(
                    [
                        {
                            "defect_id": "bad",
                            "summary": "Bad status.",
                            "status": "MAYBE",
                        }
                    ]
                )
            )
        with self.assertRaises(ValueError):
            self.evaluate(
                defect_register=self.defect_register(
                    [
                        {
                            "defect_id": "same",
                            "summary": "One.",
                            "status": "OPEN",
                        },
                        {
                            "defect_id": "same",
                            "summary": "Two.",
                            "status": "OPEN",
                        },
                    ]
                )
            )

    def test_invalid_evolution_request_is_rejected(self):
        self.record_feedback(rating=9.9)
        bad = self.evolution(True)
        bad["request_id"] = None
        with self.assertRaises(ValueError):
            self.evaluate(evolution_request=bad)

    def test_invalid_context_and_date_are_rejected(self):
        self.record_feedback(rating=9.9)
        with self.assertRaises(ValueError):
            self.evaluate(run_context="MORNING")
        with self.assertRaises(ValueError):
            self.evaluate(local_date="09/18/2026")

    def test_equivalent_evaluation_deduplicates(self):
        self.record_feedback(rating=9.9)
        first = self.evaluate()
        second = self.evaluate()
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["deduplicated"])
        self.assertTrue(second["verification"]["ok"])

    def test_changed_defect_or_evolution_creates_new_receipt(self):
        self.record_feedback(rating=9.9)
        first = self.evaluate()
        second = self.evaluate(
            defect_register=self.defect_register(
                [
                    {
                        "defect_id": "bug",
                        "summary": "A concrete defect.",
                        "status": "OPEN",
                    }
                ]
            )
        )
        third = self.evaluate(
            evolution_request=self.evolution(True),
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertNotEqual(first["evaluation_id"], third["evaluation_id"])

    def test_subject_and_date_filters_return_latest_policy_receipt(self):
        self.record_feedback(
            local_date="2026-09-17",
            rating=9.9,
            source_ref="fixture:17",
        )
        first = self.evaluate(local_date="2026-09-17")
        self.record_feedback(
            local_date="2026-09-18",
            rating=9.9,
            source_ref="fixture:18",
        )
        second = self.evaluate(local_date="2026-09-18")
        filtered = self.engine.list_evaluations(
            self.relation_id,
            subject_key="growth-engine-v2",
            local_date="2026-09-18",
        )
        self.assertEqual(len(filtered), 1)
        self.assertEqual(filtered[0]["evaluation_id"], second["evaluation_id"])
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_readback_tamper_is_detected(self):
        self.record_feedback(rating=9.9)
        item = self.evaluate()
        with self.store.connect() as con:
            result = dict(item["result"])
            result["repair_allowed"] = True
            con.execute(
                """
                UPDATE accepted_system_freeze_evaluations
                SET result_json=?
                WHERE evaluation_id=?
                """,
                (json.dumps(result), item["evaluation_id"]),
            )
        verification = self.engine.verify_evaluation(item["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("RESULT_MISMATCH", verification["errors"])


if __name__ == "__main__":
    unittest.main()
