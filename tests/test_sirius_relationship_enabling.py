import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_sirius_relationship_enabling import (
    SCHEMA,
    SiriusRelationshipEnablingEngine,
)


class SiriusRelationshipEnablingTests(unittest.TestCase):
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
        self.engine = SiriusRelationshipEnablingEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def candidate(self, **overrides):
        item = {
            "candidate_id": "growth-candidate-hold",
            "title": "Hold operating point / measure -> match-hold -> measure",
            "candidate_status": "INTEGRATION",
            "action_description": (
                "Maintain the current operating point and measure before "
                "changing behavior."
            ),
            "relationship_enabling": True,
            "relationship_probe_required": False,
            "manufactured_relationship_experiment": False,
            "counterpart_outcome_dependency": False,
            "relationship_enabling_basis": (
                "Source supports ordinary Thor-side behavior that can help the "
                "relationship without probing or manufacturing interaction."
            ),
            "source_quote_or_summary": (
                "Candidate objectives filtered for independent Thor benefit / "
                "no relationship probing."
            ),
            "source_ref": "lt:c10:sirius:relationship-enabling",
            "source_tier": "tier2",
            "source_horizon": "2026-09-13T09:00:00-05:00",
            "observed_at": "2026-09-13T09:00:00-05:00",
            "historical": False,
            "contradictory": False,
        }
        item.update(overrides)
        return item

    def evaluate(self, candidate=None, **overrides):
        args = {
            "relation_id": self.relation["relation_id"],
            "run_context": "MORNING",
            "state_horizon": "2026-09-13T09:00:00-05:00",
            "candidate": candidate or self.candidate(),
            "note": "CAP-173 fixture",
            "actor": "owner-admin",
        }
        args.update(overrides)
        return self.engine.evaluate(**args)

    def test_source_backed_relationship_enabling_passes(self):
        item = self.evaluate()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["status"], "PASS")
        self.assertEqual(
            item["result_state"],
            "SIRIUS_RELATIONSHIP_ENABLING_PASS",
        )
        self.assertTrue(item["passed"])
        self.assertTrue(
            item["result"]["live_sirius_relationship_enabling_eligible"]
        )

    def test_explicit_not_relationship_enabling_fails(self):
        item = self.evaluate(
            self.candidate(
                relationship_enabling=False,
                relationship_enabling_basis=(
                    "Source explicitly classifies the candidate as not "
                    "relationship-enabling."
                ),
            )
        )
        self.assertEqual(item["status"], "FAIL")
        self.assertFalse(item["passed"])

    def test_probe_required_without_positive_flag_fails(self):
        item = self.evaluate(
            self.candidate(
                relationship_enabling=None,
                relationship_probe_required=True,
                relationship_enabling_basis=(
                    "Candidate requires probing the relationship."
                ),
            )
        )
        self.assertEqual(item["status"], "FAIL")
        self.assertFalse(item["passed"])

    def test_positive_plus_probe_requirement_is_contradiction(self):
        item = self.evaluate(
            self.candidate(
                relationship_enabling=True,
                relationship_probe_required=True,
                relationship_enabling_basis=(
                    "Conflicting source classifications are preserved."
                ),
            )
        )
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")
        self.assertIsNone(item["passed"])

    def test_manufactured_relationship_experiment_fails(self):
        item = self.evaluate(
            self.candidate(
                relationship_enabling=None,
                manufactured_relationship_experiment=True,
                relationship_enabling_basis=(
                    "Candidate requires manufactured relationship data."
                ),
            )
        )
        self.assertEqual(item["status"], "FAIL")
        self.assertFalse(item["passed"])

    def test_counterpart_outcome_dependency_fails(self):
        item = self.evaluate(
            self.candidate(
                relationship_enabling=None,
                counterpart_outcome_dependency=True,
                relationship_enabling_basis=(
                    "Candidate requires a counterpart outcome."
                ),
            )
        )
        self.assertEqual(item["status"], "FAIL")
        self.assertFalse(item["passed"])

    def test_positive_plus_counterpart_dependency_is_contradiction(self):
        item = self.evaluate(
            self.candidate(
                relationship_enabling=True,
                counterpart_outcome_dependency=True,
                relationship_enabling_basis=(
                    "Conflicting source classifications are preserved."
                ),
            )
        )
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")
        self.assertIsNone(item["passed"])

    def test_positive_with_missing_guardrail_stays_unknown(self):
        item = self.evaluate(
            self.candidate(
                relationship_probe_required=None,
            )
        )
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertIsNone(item["passed"])

    def test_no_source_classification_stays_unknown(self):
        item = self.evaluate(
            self.candidate(
                relationship_enabling=None,
                relationship_probe_required=None,
                manufactured_relationship_experiment=None,
                counterpart_outcome_dependency=None,
                relationship_enabling_basis=None,
            )
        )
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertIsNone(item["passed"])

    def test_explicit_contradiction_stays_unresolved(self):
        item = self.evaluate(
            self.candidate(contradictory=True)
        )
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")
        self.assertIsNone(item["passed"])

    def test_historical_pass_is_receipt_only(self):
        item = self.evaluate(self.candidate(historical=True))
        self.assertEqual(item["status"], "HISTORICAL_ONLY")
        self.assertEqual(item["source_classification"], "PASS")
        self.assertIsNone(item["passed"])
        self.assertIsNone(
            item["result"]["live_sirius_relationship_enabling_eligible"]
        )

    def test_historical_fail_is_receipt_only(self):
        item = self.evaluate(
            self.candidate(
                historical=True,
                relationship_enabling=False,
                relationship_enabling_basis="Historical source says no.",
            )
        )
        self.assertEqual(item["status"], "HISTORICAL_ONLY")
        self.assertEqual(item["source_classification"], "FAIL")
        self.assertIsNone(item["passed"])

    def test_does_not_create_aggregate_sirius_pass(self):
        item = self.evaluate()
        self.assertIsNone(item["overall_sirius_eligible"])
        self.assertIsNone(item["result"]["overall_sirius_eligible"])
        self.assertFalse(item["result"]["aggregate_sirius_pass_created"])

    def test_other_sirius_subtests_are_not_run(self):
        item = self.evaluate()
        self.assertFalse(
            item["result"]["independent_benefit_test_performed"]
        )
        self.assertFalse(item["result"]["compatibility_test_performed"])
        self.assertFalse(item["result"]["self_erasure_test_performed"])

    def test_authority_firewalls_are_explicit(self):
        item = self.evaluate()
        self.assertFalse(item["source_evidence_mutated"])
        self.assertFalse(item["cap_170_receipt_mutated"])
        self.assertFalse(item["cap_171_receipt_mutated"])
        self.assertFalse(item["cap_172_receipt_mutated"])
        self.assertFalse(item["ellie_state_mutated"])
        self.assertFalse(item["relationship_wall_mutated"])
        self.assertFalse(item["gates_mutated"])
        self.assertFalse(item["consent_mutated"])
        self.assertFalse(item["calibration_mutated"])
        self.assertFalse(item["candidate_executed"])

    def test_relationship_enabling_does_not_move_relationship_state(self):
        result = self.evaluate()["result"]
        self.assertFalse(result["ellie_state_inferred"])
        self.assertFalse(result["relationship_wall_motion_performed"])
        self.assertFalse(result["relationship_selection_performed"])
        self.assertFalse(result["enactment_performed"])
        self.assertFalse(result["gate_motion_performed"])
        self.assertFalse(result["consent_change_performed"])

    def test_source_tier_is_preserved(self):
        item = self.evaluate(self.candidate(source_tier="tier1"))
        self.assertEqual(item["result"]["source_tier"], "tier1")
        self.assertFalse(item["result"]["source_tier_upgraded"])

    def test_missing_basis_rejected_for_source_classification(self):
        with self.assertRaisesRegex(
            ValueError,
            "relationship_enabling_basis",
        ):
            self.evaluate(
                self.candidate(
                    relationship_enabling=True,
                    relationship_enabling_basis=None,
                )
            )

    def test_invalid_source_tier_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(self.candidate(source_tier="tier9"))

    def test_invalid_optional_boolean_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "must be boolean"):
            self.evaluate(
                self.candidate(relationship_probe_required="no")
            )

    def test_run_context_is_bounded(self):
        with self.assertRaisesRegex(ValueError, "run_context"):
            self.evaluate(run_context="EOD")

    def test_review_context_is_supported(self):
        item = self.evaluate(run_context="REVIEW")
        self.assertEqual(item["run_context"], "REVIEW")

    def test_identical_request_deduplicates(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_candidate_produces_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            self.candidate(
                candidate_id="growth-candidate-localize",
                title="Localize new negatives",
                relationship_enabling_basis=(
                    "Local containment can support healthier ordinary "
                    "relationship behavior without probing."
                ),
            )
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_horizon_produces_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            state_horizon="2026-09-13T10:00:00-05:00"
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_list_can_filter_candidate(self):
        self.evaluate()
        self.evaluate(
            self.candidate(
                candidate_id="growth-candidate-localize",
                title="Localize new negatives",
                relationship_enabling_basis="Source-backed enabling basis.",
            )
        )
        items = self.engine.list_evaluations(
            self.relation["relation_id"],
            candidate_id="growth-candidate-hold",
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["candidate_id"], "growth-candidate-hold")

    def test_readback_verification_passes(self):
        item = self.evaluate()
        verification = self.engine.verify_evaluation(
            item["evaluation_id"]
        )
        self.assertTrue(verification["ok"])
        self.assertEqual(verification["errors"], [])

    def test_row_tamper_is_detected(self):
        item = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE sirius_relationship_enabling_evaluations
                SET status='FAIL'
                WHERE evaluation_id=?
                """,
                (item["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(
            item["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn("status_mismatch", verification["errors"])

    def test_candidate_payload_tamper_is_detected(self):
        item = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT candidate_json
                FROM sirius_relationship_enabling_evaluations
                WHERE evaluation_id=?
                """,
                (item["evaluation_id"],),
            ).fetchone()
            payload = json.loads(row["candidate_json"])
            payload["title"] = "tampered"
            con.execute(
                """
                UPDATE sirius_relationship_enabling_evaluations
                SET candidate_json=?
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
        verification = self.engine.verify_evaluation(
            item["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertTrue(
            any(
                error
                in {
                    "candidate_payload_mismatch",
                    "candidate_title_mismatch",
                }
                for error in verification["errors"]
            )
        )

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

    def test_metadata_locks_transaction_boundaries(self):
        metadata = self.evaluate()["metadata"]
        self.assertEqual(metadata["source_capability"], "CAP-173")
        self.assertEqual(
            metadata["independent_benefit_owner"],
            "CAP-172 / transaction 182",
        )
        self.assertEqual(
            metadata["compatibility_owner"],
            "CAP-174 / transaction 184",
        )
        self.assertEqual(
            metadata["self_erasure_owner"],
            "CAP-175 / transaction 185",
        )
        self.assertFalse(
            metadata["aggregate_sirius_pass_created_here"]
        )


if __name__ == "__main__":
    unittest.main()
