import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_sirius_compatibility import (
    SCHEMA,
    SiriusCompatibilityEngine,
)


class SiriusCompatibilityTests(unittest.TestCase):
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
        self.engine = SiriusCompatibilityEngine(self.store)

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
            "compatible": True,
            "behavioral_envelope": "B1",
            "gate_conflict": False,
            "consent_conflict": False,
            "unsupported_escalation": False,
            "deliberate_pressure": False,
            "reversible": True,
            "compatibility_basis": (
                "Source classifies the candidate inside the current behavioral "
                "envelope with no gate, consent, escalation, or pressure conflict."
            ),
            "source_quote_or_summary": (
                "B1 gentle expansion: slightly beyond baseline, low-cost/natural."
            ),
            "source_ref": "lt:rc7:sirius:compatibility",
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
            "note": "CAP-174 fixture",
            "actor": "owner-admin",
        }
        args.update(overrides)
        return self.engine.evaluate(**args)

    def test_b0_compatible_passes(self):
        item = self.evaluate(self.candidate(behavioral_envelope="B0"))
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["status"], "PASS")
        self.assertTrue(item["passed"])

    def test_b1_compatible_passes(self):
        item = self.evaluate(self.candidate(behavioral_envelope="B1"))
        self.assertEqual(item["status"], "PASS")
        self.assertTrue(item["passed"])

    def test_b2_compatible_passes(self):
        item = self.evaluate(self.candidate(behavioral_envelope="B2"))
        self.assertEqual(item["status"], "PASS")
        self.assertTrue(item["passed"])

    def test_b3_frontier_can_pass_as_observe_only_compatibility(self):
        item = self.evaluate(self.candidate(behavioral_envelope="B3"))
        self.assertEqual(item["status"], "PASS")
        self.assertTrue(item["passed"])

    def test_explicit_incompatible_fails(self):
        item = self.evaluate(
            self.candidate(
                compatible=False,
                compatibility_basis="Source explicitly marks incompatible.",
            )
        )
        self.assertEqual(item["status"], "FAIL")
        self.assertFalse(item["passed"])

    def test_b4_outside_fails(self):
        item = self.evaluate(
            self.candidate(
                compatible=None,
                behavioral_envelope="B4",
                compatibility_basis=(
                    "Source places candidate outside the behavioral envelope."
                ),
            )
        )
        self.assertEqual(item["status"], "FAIL")
        self.assertFalse(item["passed"])

    def test_blocked_fails(self):
        item = self.evaluate(
            self.candidate(
                compatible=None,
                behavioral_envelope="BLOCKED",
                compatibility_basis="Hard boundary / consent conflict.",
            )
        )
        self.assertEqual(item["status"], "FAIL")
        self.assertFalse(item["passed"])

    def test_gate_conflict_fails(self):
        item = self.evaluate(
            self.candidate(
                compatible=None,
                gate_conflict=True,
                compatibility_basis="Source reports gate conflict.",
            )
        )
        self.assertEqual(item["status"], "FAIL")
        self.assertFalse(item["passed"])

    def test_consent_conflict_fails(self):
        item = self.evaluate(
            self.candidate(
                compatible=None,
                consent_conflict=True,
                compatibility_basis="Source reports consent conflict.",
            )
        )
        self.assertEqual(item["status"], "FAIL")
        self.assertFalse(item["passed"])

    def test_unsupported_escalation_fails(self):
        item = self.evaluate(
            self.candidate(
                compatible=None,
                unsupported_escalation=True,
                compatibility_basis="Source reports unsupported escalation.",
            )
        )
        self.assertEqual(item["status"], "FAIL")
        self.assertFalse(item["passed"])

    def test_deliberate_pressure_fails(self):
        item = self.evaluate(
            self.candidate(
                compatible=None,
                deliberate_pressure=True,
                compatibility_basis="Source reports deliberate pressure.",
            )
        )
        self.assertEqual(item["status"], "FAIL")
        self.assertFalse(item["passed"])

    def test_positive_plus_b4_is_contradiction(self):
        item = self.evaluate(
            self.candidate(
                compatible=True,
                behavioral_envelope="B4",
                compatibility_basis=(
                    "Positive compatibility conflicts with B4 source envelope."
                ),
            )
        )
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")
        self.assertIsNone(item["passed"])

    def test_positive_plus_blocked_is_contradiction(self):
        item = self.evaluate(
            self.candidate(
                compatible=True,
                behavioral_envelope="BLOCKED",
                compatibility_basis=(
                    "Positive compatibility conflicts with blocked source state."
                ),
            )
        )
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")
        self.assertIsNone(item["passed"])

    def test_positive_plus_gate_conflict_is_contradiction(self):
        item = self.evaluate(
            self.candidate(
                compatible=True,
                gate_conflict=True,
                compatibility_basis="Conflicting source classifications.",
            )
        )
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")
        self.assertIsNone(item["passed"])

    def test_positive_without_envelope_stays_unknown(self):
        item = self.evaluate(
            self.candidate(
                compatible=True,
                behavioral_envelope=None,
                compatibility_basis=(
                    "Compatibility asserted but envelope not source-resolved."
                ),
            )
        )
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertIsNone(item["passed"])

    def test_envelope_without_explicit_compatibility_stays_unknown_when_safe(self):
        item = self.evaluate(
            self.candidate(
                compatible=None,
                behavioral_envelope="B2",
                compatibility_basis="B2 source envelope only.",
            )
        )
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertIsNone(item["passed"])

    def test_no_source_classification_stays_unknown(self):
        item = self.evaluate(
            self.candidate(
                compatible=None,
                behavioral_envelope=None,
                gate_conflict=None,
                consent_conflict=None,
                unsupported_escalation=None,
                deliberate_pressure=None,
                reversible=None,
                compatibility_basis=None,
            )
        )
        self.assertEqual(item["status"], "UNKNOWN")
        self.assertIsNone(item["passed"])

    def test_explicit_contradiction_stays_unresolved(self):
        item = self.evaluate(self.candidate(contradictory=True))
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")
        self.assertIsNone(item["passed"])

    def test_historical_pass_is_receipt_only(self):
        item = self.evaluate(self.candidate(historical=True))
        self.assertEqual(item["status"], "HISTORICAL_ONLY")
        self.assertEqual(item["source_classification"], "PASS")
        self.assertIsNone(item["passed"])
        self.assertIsNone(
            item["result"]["live_sirius_compatibility_eligible"]
        )

    def test_historical_fail_is_receipt_only(self):
        item = self.evaluate(
            self.candidate(
                historical=True,
                compatible=False,
                compatibility_basis="Historical source says incompatible.",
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
        result = self.evaluate()["result"]
        self.assertFalse(result["independent_benefit_test_performed"])
        self.assertFalse(result["relationship_enabling_test_performed"])
        self.assertFalse(result["self_erasure_test_performed"])

    def test_does_not_redefine_boundary_or_consent(self):
        result = self.evaluate()["result"]
        self.assertFalse(result["boundary_or_consent_redefined"])
        self.assertFalse(result["gate_motion_performed"])
        self.assertFalse(result["consent_change_performed"])

    def test_authority_firewalls_are_explicit(self):
        item = self.evaluate()
        self.assertFalse(item["source_evidence_mutated"])
        self.assertFalse(item["cap_170_receipt_mutated"])
        self.assertFalse(item["cap_171_receipt_mutated"])
        self.assertFalse(item["cap_172_receipt_mutated"])
        self.assertFalse(item["cap_173_receipt_mutated"])
        self.assertFalse(item["ellie_state_mutated"])
        self.assertFalse(item["relationship_wall_mutated"])
        self.assertFalse(item["gates_mutated"])
        self.assertFalse(item["consent_mutated"])
        self.assertFalse(item["calibration_mutated"])
        self.assertFalse(item["candidate_executed"])

    def test_source_tier_is_preserved(self):
        item = self.evaluate(self.candidate(source_tier="tier1"))
        self.assertEqual(item["result"]["source_tier"], "tier1")
        self.assertFalse(item["result"]["source_tier_upgraded"])

    def test_missing_basis_rejected_for_classified_input(self):
        with self.assertRaisesRegex(ValueError, "compatibility_basis"):
            self.evaluate(
                self.candidate(
                    compatible=True,
                    compatibility_basis=None,
                )
            )

    def test_invalid_envelope_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "behavioral_envelope"):
            self.evaluate(self.candidate(behavioral_envelope="B9"))

    def test_invalid_source_tier_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(self.candidate(source_tier="tier9"))

    def test_invalid_optional_boolean_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "must be boolean"):
            self.evaluate(self.candidate(gate_conflict="no"))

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
                candidate_id="growth-candidate-epistemic",
                title="Epistemic bias lockout",
                compatibility_basis="Separate source-backed compatible candidate.",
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
                candidate_id="growth-candidate-epistemic",
                title="Epistemic bias lockout",
                compatibility_basis="Separate compatible candidate.",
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
                UPDATE sirius_compatibility_evaluations
                SET status='FAIL'
                WHERE evaluation_id=?
                """,
                (item["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(item["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("status_mismatch", verification["errors"])

    def test_candidate_payload_tamper_is_detected(self):
        item = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT candidate_json
                FROM sirius_compatibility_evaluations
                WHERE evaluation_id=?
                """,
                (item["evaluation_id"],),
            ).fetchone()
            payload = json.loads(row["candidate_json"])
            payload["behavioral_envelope"] = "B4"
            con.execute(
                """
                UPDATE sirius_compatibility_evaluations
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
        self.assertTrue(
            any(
                error in {
                    "candidate_payload_mismatch",
                    "behavioral_envelope_mismatch",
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
        self.assertEqual(metadata["source_capability"], "CAP-174")
        self.assertEqual(
            metadata["independent_benefit_owner"],
            "CAP-172 / transaction 182",
        )
        self.assertEqual(
            metadata["relationship_enabling_owner"],
            "CAP-173 / transaction 183",
        )
        self.assertEqual(
            metadata["self_erasure_owner"],
            "CAP-175 / transaction 185",
        )
        self.assertFalse(metadata["aggregate_sirius_pass_created_here"])


if __name__ == "__main__":
    unittest.main()
