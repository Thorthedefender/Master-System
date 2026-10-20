import tempfile
import unittest
from pathlib import Path

from services.relational.msc_readiness_competency_check import (
    ERROR,
    SCHEMA,
    ReadinessCompetencyCheckEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class ReadinessCompetencyCheckEngineTests(unittest.TestCase):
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
        self.engine = ReadinessCompetencyCheckEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def check(
        *,
        check_id="check-1",
        competency_id="self-regulation",
        competency_name="Self regulation under load",
        check_kind="COMPETENCY",
        assessment="PASS",
        evidence_summary="Thor demonstrated the competency in source context.",
        remediation_hint=None,
        source_ref="Growth_Repair_Conversation_Supplement_2026-09-27",
        source_tier="tier1",
        source_horizon="2026-09-27T09:00:00-05:00",
        observed_at="2026-09-27T08:45:00-05:00",
        historical=False,
        contradictory=False,
    ):
        return {
            "check_id": check_id,
            "competency_id": competency_id,
            "competency_name": competency_name,
            "check_kind": check_kind,
            "assessment": assessment,
            "evidence_summary": evidence_summary,
            "remediation_hint": remediation_hint,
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
        checks=None,
        readiness_id="readiness-general",
        readiness_name="General readiness",
        horizon="2026-09-27T09:00:00-05:00",
    ):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            readiness_id=readiness_id,
            readiness_name=readiness_name,
            state_horizon=horizon,
            checks=[self.check()] if checks is None else checks,
        )

    def test_passed_competency_check_is_ready(self):
        item = self.evaluate()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(
            item["result_state"],
            "READINESS_COMPETENCY_CHECKS_PASSED",
        )
        self.assertEqual(item["status"], "READY")
        self.assertEqual(item["readiness_state"], "READY")
        self.assertEqual(item["pass_count"], 1)

    def test_failed_check_routes_to_competency_work(self):
        item = self.evaluate(
            checks=[
                self.check(
                    assessment="FAIL",
                    remediation_hint="Practice under ordinary load.",
                )
            ]
        )
        self.assertEqual(
            item["result_state"],
            "READINESS_COMPETENCY_WORK_REQUIRED",
        )
        self.assertEqual(item["status"], "NEEDS_WORK")
        self.assertEqual(
            item["readiness_state"],
            "NEEDS_COMPETENCY_WORK",
        )
        work = item["result"]["competency_work"][0]
        self.assertEqual(work["work_route"], "SKILL_OR_REGULATION_WORK")
        self.assertEqual(work["assessment"], "FAIL")
        self.assertEqual(
            work["remediation_hint"],
            "Practice under ordinary load.",
        )

    def test_partial_check_routes_to_competency_work(self):
        item = self.evaluate(
            checks=[self.check(assessment="PARTIAL")]
        )
        self.assertEqual(item["status"], "NEEDS_WORK")
        self.assertEqual(item["partial_count"], 1)
        self.assertEqual(
            item["result"]["competency_work"][0]["work_route"],
            "SKILL_OR_REGULATION_WORK",
        )

    def test_failure_is_not_blanket_prohibition(self):
        item = self.evaluate(
            checks=[self.check(assessment="FAIL")]
        )
        self.assertFalse(item["blanket_prohibition_created"])
        self.assertFalse(
            item["result"]["blanket_prohibition_created"]
        )
        self.assertFalse(
            item["result"]["permanent_disallowance_created"]
        )
        self.assertFalse(
            item["result"]["permanent_inability_concluded"]
        )

    def test_failure_does_not_revoke_relationship_permission(self):
        item = self.evaluate(
            checks=[self.check(assessment="FAIL")]
        )
        self.assertFalse(
            item["result"]["readiness_fail_revokes_relationship_permission"]
        )
        self.assertFalse(
            item["result"]["readiness_fail_changes_consent"]
        )

    def test_pass_does_not_grant_relationship_permission(self):
        item = self.evaluate()
        self.assertFalse(
            item["result"]["readiness_pass_grants_relationship_permission"]
        )
        self.assertFalse(
            item["result"]["readiness_pass_overrides_consent"]
        )

    def test_no_data_is_explicit_unknown(self):
        item = self.evaluate(checks=[])
        self.assertEqual(
            item["result_state"],
            "UNKNOWN_NO_READINESS_DATA",
        )
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(item["readiness_state"], "UNKNOWN")

    def test_unknown_check_is_partial_unknown(self):
        item = self.evaluate(
            checks=[self.check(assessment="UNKNOWN")]
        )
        self.assertEqual(
            item["result_state"],
            "UNKNOWN_READINESS_COMPETENCY_STATE",
        )
        self.assertEqual(item["status"], "UNKNOWN_PARTIAL_DATA")
        self.assertEqual(item["readiness_state"], "UNKNOWN")
        self.assertEqual(item["unknown_count"], 1)

    def test_historical_only_does_not_self_promote_live(self):
        item = self.evaluate(
            checks=[self.check(historical=True)]
        )
        self.assertEqual(
            item["result_state"],
            "HISTORICAL_READINESS_RECEIPT_ONLY",
        )
        self.assertEqual(item["status"], "HISTORICAL_ONLY")
        self.assertEqual(item["readiness_state"], "UNKNOWN")

    def test_explicit_contradiction_is_preserved(self):
        item = self.evaluate(
            checks=[self.check(contradictory=True)]
        )
        self.assertEqual(
            item["result_state"],
            "CONTRADICTORY_READINESS_CHECKS",
        )
        self.assertEqual(
            item["status"],
            "CONTRADICTION_PRESERVED",
        )
        self.assertEqual(item["readiness_state"], "UNKNOWN")

    def test_same_horizon_conflicting_assessments_are_preserved(self):
        item = self.evaluate(
            checks=[
                self.check(
                    check_id="pass-check",
                    assessment="PASS",
                ),
                self.check(
                    check_id="fail-check",
                    assessment="FAIL",
                ),
            ]
        )
        self.assertEqual(
            item["status"],
            "CONTRADICTION_PRESERVED",
        )
        self.assertEqual(
            item["result"][
                "same_horizon_conflict_competency_ids"
            ],
            ["self-regulation"],
        )

    def test_later_check_supersedes_earlier_same_competency(self):
        item = self.evaluate(
            checks=[
                self.check(
                    check_id="earlier-fail",
                    assessment="FAIL",
                    observed_at="2026-09-27T08:00:00-05:00",
                ),
                self.check(
                    check_id="later-pass",
                    assessment="PASS",
                    observed_at="2026-09-27T08:45:00-05:00",
                ),
            ]
        )
        self.assertEqual(item["status"], "READY")
        self.assertEqual(item["pass_count"], 1)
        self.assertEqual(item["fail_count"], 0)

    def test_multiple_competencies_aggregate(self):
        item = self.evaluate(
            checks=[
                self.check(),
                self.check(
                    check_id="check-2",
                    competency_id="follow-through",
                    competency_name="Follow-through",
                    assessment="PARTIAL",
                ),
            ]
        )
        self.assertEqual(item["status"], "NEEDS_WORK")
        self.assertEqual(item["pass_count"], 1)
        self.assertEqual(item["partial_count"], 1)
        self.assertEqual(
            len(item["result"]["competency_work"]),
            1,
        )

    def test_safety_check_kind_is_supported_without_prohibition(self):
        item = self.evaluate(
            checks=[
                self.check(
                    check_kind="SAFETY",
                    assessment="FAIL",
                )
            ]
        )
        self.assertEqual(item["status"], "NEEDS_WORK")
        self.assertFalse(
            item["result"]["blanket_prohibition_created"]
        )
        self.assertFalse(item["independent_gates_mutated"])

    def test_thor_state_does_not_move_counterpart_or_wall(self):
        item = self.evaluate(
            checks=[self.check(assessment="FAIL")]
        )
        self.assertFalse(item["counterpart_state_mutated"])
        self.assertFalse(item["relationship_wall_mutated"])
        self.assertFalse(
            item["result"]["readiness_result_moves_counterpart_state"]
        )
        self.assertFalse(
            item["result"]["readiness_result_moves_relationship_wall"]
        )

    def test_independent_gates_consent_calibration_are_untouched(self):
        item = self.evaluate(
            checks=[self.check(assessment="FAIL")]
        )
        self.assertFalse(item["independent_gates_mutated"])
        self.assertFalse(item["consent_mutated"])
        self.assertFalse(item["calibration_mutated"])
        self.assertFalse(
            item["result"]["readiness_result_mutates_independent_gates"]
        )
        self.assertFalse(
            item["result"]["readiness_result_mutates_calibration"]
        )

    def test_source_tier_and_provenance_are_preserved(self):
        item = self.evaluate(
            checks=[
                self.check(
                    source_ref="fixture:readiness-source",
                    source_tier="tier2",
                )
            ]
        )
        check = item["checks"][0]
        self.assertEqual(
            check["source_ref"],
            "fixture:readiness-source",
        )
        self.assertEqual(check["source_tier"], "tier2")

    def test_equivalent_request_deduplicates(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(
            first["evaluation_id"],
            second["evaluation_id"],
        )

    def test_changed_assessment_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            checks=[self.check(assessment="PARTIAL")]
        )
        self.assertNotEqual(
            first["evaluation_id"],
            second["evaluation_id"],
        )

    def test_latest_and_list_filter_by_readiness_id(self):
        first = self.evaluate()
        second = self.evaluate(
            readiness_id="readiness-specific",
            readiness_name="Specific readiness",
            checks=[
                self.check(
                    check_id="specific-check",
                    competency_id="specific-competency",
                    competency_name="Specific competency",
                )
            ],
        )
        latest = self.engine.latest_evaluation(
            self.relation_id,
            readiness_id="readiness-specific",
        )
        self.assertEqual(
            latest["evaluation_id"],
            second["evaluation_id"],
        )
        items = self.engine.list_evaluations(
            self.relation_id,
            readiness_id="readiness-general",
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(
            items[0]["evaluation_id"],
            first["evaluation_id"],
        )

    def test_duplicate_equal_check_id_collapses(self):
        check = self.check()
        item = self.evaluate(checks=[check, dict(check)])
        self.assertEqual(item["live_check_count"], 1)

    def test_conflicting_duplicate_check_id_is_rejected(self):
        one = self.check()
        two = dict(one)
        two["assessment"] = "FAIL"
        with self.assertRaisesRegex(
            ValueError,
            "conflicting duplicate check_id",
        ):
            self.evaluate(checks=[one, two])

    def test_invalid_assessment_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "assessment"):
            self.evaluate(
                checks=[self.check(assessment="PROHIBITED")]
            )

    def test_invalid_check_kind_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "check_kind"):
            self.evaluate(
                checks=[self.check(check_kind="RELATIONSHIP_GATE")]
            )

    def test_invalid_source_tier_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(
                checks=[self.check(source_tier="tier9")]
            )

    def test_missing_required_identity_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "required"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                readiness_id="",
                readiness_name="General readiness",
                state_horizon="2026-09-27T09:00:00-05:00",
                checks=[],
            )

    def test_readback_verification_detects_tamper(self):
        item = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE readiness_competency_evaluations
                SET readiness_state='NEEDS_COMPETENCY_WORK'
                WHERE evaluation_id=?
                """,
                (item["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(
            item["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "readiness_state_mismatch",
            verification["errors"],
        )

    def test_metadata_keeps_scope_separation(self):
        item = self.evaluate()
        metadata = item["metadata"]
        self.assertFalse(
            metadata["cap_168_skill_state_recomputed_here"]
        )
        self.assertFalse(
            metadata["cap_169_automaticity_recomputed_here"]
        )
        self.assertFalse(
            metadata["cap_252_growth_loop_implemented_here"]
        )
        self.assertFalse(
            metadata["automatic_feature_registry_entry_required"]
        )


if __name__ == "__main__":
    unittest.main()
