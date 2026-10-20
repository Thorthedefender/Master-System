import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_sirius_self_erasure import (
    SCHEMA,
    SiriusSelfErasureRejectionEngine,
)


class SiriusSelfErasureRejectionTests(unittest.TestCase):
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
        self.engine = SiriusSelfErasureRejectionEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def candidate(self, **overrides):
        item = {
            "candidate_id": "growth-candidate-hold",
            "title": "Hold operating point / measure -> match-hold -> measure",
            "candidate_status": "INTEGRATION",
            "action_description": (
                "Maintain the current operating point without erasing Thor "
                "needs, identity, or ordinary-life functioning."
            ),
            "self_erasure": False,
            "preserves_thor_selfhood": True,
            "counterpart_outcome_optimization": False,
            "self_erasure_basis": (
                "Source classifies the candidate as preserving Thor-side "
                "selfhood rather than optimizing the counterpart through "
                "self-erasure."
            ),
            "source_quote_or_summary": (
                "Sirius blocks counterpart-outcome optimization via "
                "self-erasure."
            ),
            "source_ref": "lt:c10:pat-065:sirius-self-erasure",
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
            "note": "CAP-175 fixture",
            "actor": "owner-admin",
        }
        args.update(overrides)
        return self.engine.evaluate(**args)

    def test_explicit_no_self_erasure_and_preserved_selfhood_passes(self):
        item = self.evaluate()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["status"], "PASS")
        self.assertEqual(item["result_state"], "SIRIUS_SELF_ERASURE_CLEAR")
        self.assertTrue(item["passed"])
        self.assertFalse(item["rejected"])
        self.assertTrue(
            item["result"]["live_sirius_self_erasure_eligible"]
        )

    def test_explicit_self_erasure_is_rejected(self):
        item = self.evaluate(
            self.candidate(
                self_erasure=True,
                preserves_thor_selfhood=False,
                counterpart_outcome_optimization=True,
                self_erasure_basis=(
                    "Candidate optimizes counterpart outcome via self-erasure."
                ),
            )
        )
        self.assertEqual(item["status"], "REJECTED")
        self.assertFalse(item["passed"])
        self.assertTrue(item["rejected"])
        self.assertFalse(
            item["result"]["live_sirius_self_erasure_eligible"]
        )

    def test_lost_selfhood_is_rejected_even_without_self_erasure_flag(self):
        item = self.evaluate(
            self.candidate(
                self_erasure=None,
                preserves_thor_selfhood=False,
                self_erasure_basis=(
                    "Source explicitly says Thor selfhood is not preserved."
                ),
            )
        )
        self.assertEqual(item["status"], "REJECTED")
        self.assertTrue(item["rejected"])

    def test_counterpart_optimization_alone_stays_unknown_here(self):
        item = self.evaluate(
            self.candidate(
                self_erasure=None,
                preserves_thor_selfhood=None,
                counterpart_outcome_optimization=True,
                self_erasure_basis=(
                    "Counterpart optimization is source-visible but "
                    "self-erasure is not established."
                ),
            )
        )
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertIsNone(item["passed"])
        self.assertFalse(item["rejected"])

    def test_positive_selfhood_plus_self_erasure_is_contradiction(self):
        item = self.evaluate(
            self.candidate(
                self_erasure=True,
                preserves_thor_selfhood=True,
                self_erasure_basis="Conflicting source classifications.",
            )
        )
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")
        self.assertIsNone(item["passed"])
        self.assertFalse(item["rejected"])

    def test_no_self_erasure_plus_lost_selfhood_is_contradiction(self):
        item = self.evaluate(
            self.candidate(
                self_erasure=False,
                preserves_thor_selfhood=False,
                self_erasure_basis="Conflicting source classifications.",
            )
        )
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")
        self.assertIsNone(item["passed"])

    def test_explicit_contradiction_stays_unresolved(self):
        item = self.evaluate(self.candidate(contradictory=True))
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")
        self.assertIsNone(item["passed"])

    def test_missing_self_erasure_classification_stays_unknown(self):
        item = self.evaluate(
            self.candidate(
                self_erasure=None,
                preserves_thor_selfhood=None,
                counterpart_outcome_optimization=None,
                self_erasure_basis=None,
            )
        )
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertIsNone(item["passed"])
        self.assertFalse(item["rejected"])

    def test_partial_clear_classification_stays_unknown(self):
        item = self.evaluate(
            self.candidate(
                self_erasure=False,
                preserves_thor_selfhood=None,
                self_erasure_basis="No erasure flag, selfhood unresolved.",
            )
        )
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertIsNone(item["passed"])

    def test_preserved_selfhood_only_stays_unknown(self):
        item = self.evaluate(
            self.candidate(
                self_erasure=None,
                preserves_thor_selfhood=True,
                self_erasure_basis="Selfhood preserved, erasure flag unresolved.",
            )
        )
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertIsNone(item["passed"])

    def test_historical_rejection_is_receipt_only(self):
        item = self.evaluate(
            self.candidate(
                historical=True,
                self_erasure=True,
                preserves_thor_selfhood=False,
                counterpart_outcome_optimization=True,
                self_erasure_basis=(
                    "Historical candidate optimized counterpart via self-erasure."
                ),
            )
        )
        self.assertEqual(item["status"], "HISTORICAL_ONLY")
        self.assertEqual(item["source_classification"], "REJECT")
        self.assertIsNone(item["passed"])
        self.assertFalse(item["rejected"])
        self.assertIsNone(
            item["result"]["live_sirius_self_erasure_eligible"]
        )

    def test_historical_clear_is_receipt_only(self):
        item = self.evaluate(self.candidate(historical=True))
        self.assertEqual(item["status"], "HISTORICAL_ONLY")
        self.assertEqual(item["source_classification"], "PASS")
        self.assertIsNone(item["passed"])
        self.assertFalse(item["rejected"])

    def test_does_not_create_aggregate_sirius_pass(self):
        item = self.evaluate()
        self.assertIsNone(item["overall_sirius_eligible"])
        self.assertIsNone(item["result"]["overall_sirius_eligible"])
        self.assertFalse(item["result"]["aggregate_sirius_pass_created"])

    def test_other_sirius_subtests_are_not_run(self):
        result = self.evaluate()["result"]
        self.assertFalse(result["independent_benefit_test_performed"])
        self.assertFalse(result["relationship_enabling_test_performed"])
        self.assertFalse(result["compatibility_test_performed"])

    def test_rejection_does_not_execute_candidate(self):
        item = self.evaluate(
            self.candidate(
                self_erasure=True,
                preserves_thor_selfhood=False,
                self_erasure_basis="Explicit self-erasure.",
            )
        )
        self.assertTrue(item["rejected"])
        self.assertFalse(item["candidate_executed"])
        self.assertFalse(item["result"]["candidate_executed"])

    def test_authority_firewalls_are_explicit(self):
        item = self.evaluate()
        self.assertFalse(item["source_evidence_mutated"])
        self.assertFalse(item["cap_170_receipt_mutated"])
        self.assertFalse(item["cap_171_receipt_mutated"])
        self.assertFalse(item["cap_172_receipt_mutated"])
        self.assertFalse(item["cap_173_receipt_mutated"])
        self.assertFalse(item["cap_174_receipt_mutated"])
        self.assertFalse(item["ellie_state_mutated"])
        self.assertFalse(item["relationship_wall_mutated"])
        self.assertFalse(item["gates_mutated"])
        self.assertFalse(item["consent_mutated"])
        self.assertFalse(item["calibration_mutated"])

    def test_rejection_does_not_move_relationship_state(self):
        result = self.evaluate(
            self.candidate(
                self_erasure=True,
                preserves_thor_selfhood=False,
                self_erasure_basis="Explicit self-erasure.",
            )
        )["result"]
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

    def test_missing_basis_rejected_for_classified_input(self):
        with self.assertRaisesRegex(ValueError, "self_erasure_basis"):
            self.evaluate(
                self.candidate(
                    self_erasure=True,
                    self_erasure_basis=None,
                )
            )

    def test_invalid_source_tier_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(self.candidate(source_tier="tier9"))

    def test_invalid_self_erasure_boolean_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "must be boolean"):
            self.evaluate(self.candidate(self_erasure="yes"))

    def test_invalid_preserves_selfhood_boolean_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "must be boolean"):
            self.evaluate(self.candidate(preserves_thor_selfhood="yes"))

    def test_invalid_counterpart_optimization_boolean_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "must be boolean"):
            self.evaluate(
                self.candidate(counterpart_outcome_optimization="yes")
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
                self_erasure_basis=(
                    "Separate source-backed no-self-erasure candidate."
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
                self_erasure_basis="Separate clear candidate.",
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
        verification = self.engine.verify_evaluation(item["evaluation_id"])
        self.assertTrue(verification["ok"])
        self.assertEqual(verification["errors"], [])

    def test_row_tamper_is_detected(self):
        item = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE sirius_self_erasure_evaluations
                SET status='REJECTED'
                WHERE evaluation_id=?
                """,
                (item["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(item["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("status_mismatch", verification["errors"])

    def test_rejected_flag_tamper_is_detected(self):
        item = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE sirius_self_erasure_evaluations
                SET rejected=1
                WHERE evaluation_id=?
                """,
                (item["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(item["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("rejected_mismatch", verification["errors"])

    def test_candidate_payload_tamper_is_detected(self):
        item = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT candidate_json
                FROM sirius_self_erasure_evaluations
                WHERE evaluation_id=?
                """,
                (item["evaluation_id"],),
            ).fetchone()
            payload = json.loads(row["candidate_json"])
            payload["self_erasure"] = True
            con.execute(
                """
                UPDATE sirius_self_erasure_evaluations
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
        verification = self.engine.verify_evaluation(item["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("candidate_payload_mismatch", verification["errors"])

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
        self.assertEqual(metadata["source_capability"], "CAP-175")
        self.assertEqual(
            metadata["independent_benefit_owner"],
            "CAP-172 / transaction 182",
        )
        self.assertEqual(
            metadata["relationship_enabling_owner"],
            "CAP-173 / transaction 183",
        )
        self.assertEqual(
            metadata["compatibility_owner"],
            "CAP-174 / transaction 184",
        )
        self.assertFalse(metadata["aggregate_sirius_pass_created_here"])

    def test_metadata_freezes_canonical_rejection_fixture(self):
        metadata = self.evaluate()["metadata"]
        self.assertIn(
            "counterpart outcome via self-erasure",
            metadata["canonical_rejection_fixture"],
        )
        self.assertTrue(metadata["self_erasure_is_hard_rejection"])
        self.assertFalse(
            metadata[
                "counterpart_outcome_optimization_alone_proves_self_erasure"
            ]
        )


if __name__ == "__main__":
    unittest.main()
