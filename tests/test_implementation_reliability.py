import tempfile
import unittest
from pathlib import Path

from services.relational.msc_implementation_reliability import (
    AUTHORITY_LAW,
    ERROR,
    SCHEMA,
    ImplementationReliabilityEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class ImplementationReliabilityEngineTests(unittest.TestCase):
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
        self.engine = ImplementationReliabilityEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def promise(
        self,
        *,
        branch_id="promise-1",
        link_key="update-thread-1",
        promise_or_plan=True,
        observed_at="2026-09-24T18:00:00Z",
        source_ref="C04:2026-09-24:promise",
        source_tier="tier2",
        source_identity="conversation-derived:C04",
    ):
        return {
            "branch_id": branch_id,
            "link_key": link_key,
            "promise_or_plan": promise_or_plan,
            "observed_at": observed_at,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_identity": source_identity,
        }

    def follow(
        self,
        *,
        branch_id="follow-1",
        link_key="update-thread-1",
        observed=True,
        observed_at="2026-09-25T18:00:00Z",
        source_ref="C04:2026-09-25:follow-through",
        source_tier="tier2",
        source_identity="conversation-derived:C04",
    ):
        return {
            "branch_id": branch_id,
            "link_key": link_key,
            "follow_through_observed": observed,
            "observed_at": observed_at,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_identity": source_identity,
        }

    def evaluate(self, **overrides):
        payload = {
            "relation_id": self.relation_id,
            "horizon_kind": "CURRENT",
            "promise_branch": self.promise(),
            "follow_through_branch": self.follow(),
        }
        payload.update(overrides)
        return self.engine.evaluate(**payload)

    def test_linked_later_follow_through_creates_positive_reliability_evidence(self):
        result = self.evaluate()
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "LINKED_FOLLOW_THROUGH_RELIABILITY_EVIDENCE",
        )
        self.assertEqual(result["status"], "STATE_RESOLVED")
        self.assertEqual(result["reliability_signal_kind"], "POSITIVE_FOLLOW_THROUGH")
        self.assertTrue(result["reliability_evidence_eligible"])
        self.assertTrue(result["verification"]["ok"])
        self.assertEqual(result["metadata"]["source_rules"], ["CO-032", "SP3-006"])
        self.assertEqual(result["metadata"]["authority_laws"], [AUTHORITY_LAW])

    def test_pending_promise_stays_unresolved_not_negative(self):
        result = self.evaluate(follow_through_branch=None)
        self.assertEqual(result["result_state"], "PROMISE_PENDING_FOLLOW_THROUGH")
        self.assertEqual(result["status"], "UNRESOLVED_PENDING")
        self.assertEqual(result["reliability_signal_kind"], "PENDING")
        self.assertFalse(result["reliability_evidence_eligible"])
        self.assertFalse(
            result["metadata"]["missing_follow_through_is_negative_reliability_evidence"]
        )

    def test_explicit_no_follow_through_is_not_negative_reliability_inference(self):
        result = self.evaluate(
            follow_through_branch=self.follow(observed=False),
        )
        self.assertEqual(
            result["result_state"],
            "LINKED_FOLLOW_THROUGH_NOT_OBSERVED",
        )
        self.assertEqual(result["reliability_signal_kind"], "NO_RELIABILITY_SIGNAL")
        self.assertFalse(result["reliability_evidence_eligible"])
        self.assertFalse(
            result["metadata"]["missing_follow_through_is_negative_reliability_evidence"]
        )

    def test_unlinked_follow_through_gets_no_reliability_credit(self):
        result = self.evaluate(
            follow_through_branch=self.follow(link_key="different-thread"),
        )
        self.assertEqual(
            result["result_state"],
            "UNLINKED_BRANCH_NO_RELIABILITY_EVIDENCE",
        )
        self.assertFalse(result["reliability_evidence_eligible"])
        self.assertFalse(
            result["metadata"]["unlinked_follow_through_is_reliability_evidence"]
        )

    def test_nonpromise_branch_gets_no_reliability_credit(self):
        result = self.evaluate(
            promise_branch=self.promise(promise_or_plan=False),
        )
        self.assertEqual(
            result["result_state"],
            "NOT_PROMISE_OR_PLAN_NO_RELIABILITY_EVIDENCE",
        )
        self.assertFalse(result["reliability_evidence_eligible"])

    def test_same_time_follow_through_rejected(self):
        with self.assertRaisesRegex(ValueError, "must be later"):
            self.evaluate(
                follow_through_branch=self.follow(
                    observed_at="2026-09-24T18:00:00Z"
                )
            )

    def test_earlier_follow_through_rejected(self):
        with self.assertRaisesRegex(ValueError, "must be later"):
            self.evaluate(
                follow_through_branch=self.follow(
                    observed_at="2026-09-23T18:00:00Z"
                )
            )

    def test_explicit_boolean_forms_normalize(self):
        for promise_value, follow_value in [
            ("YES", "OBSERVED"),
            ("TRUE", "CONFIRMED"),
            (1, 1),
        ]:
            result = self.evaluate(
                promise_branch=self.promise(
                    branch_id="promise-" + str(promise_value),
                    promise_or_plan=promise_value,
                ),
                follow_through_branch=self.follow(
                    branch_id="follow-" + str(follow_value),
                    observed=follow_value,
                ),
            )
            self.assertTrue(result["reliability_evidence_eligible"])

    def test_invalid_promise_boolean_rejected(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.evaluate(
                promise_branch=self.promise(promise_or_plan="MAYBE"),
            )

    def test_invalid_follow_boolean_rejected(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.evaluate(
                follow_through_branch=self.follow(observed="MAYBE"),
            )

    def test_missing_promise_provenance_rejected(self):
        promise = self.promise()
        promise["source_ref"] = ""
        with self.assertRaisesRegex(ValueError, "promise_branch requires"):
            self.evaluate(promise_branch=promise)

    def test_missing_follow_through_provenance_rejected(self):
        follow = self.follow()
        follow["source_identity"] = ""
        with self.assertRaisesRegex(ValueError, "follow_through_branch requires"):
            self.evaluate(follow_through_branch=follow)

    def test_source_native_values_are_preserved(self):
        result = self.evaluate(
            promise_branch=self.promise(promise_or_plan="YES"),
            follow_through_branch=self.follow(observed="CONFIRMED"),
        )
        self.assertEqual(
            result["promise_branch"]["promise_or_plan_source_native"],
            "YES",
        )
        self.assertEqual(
            result["follow_through_branch"][
                "follow_through_observed_source_native"
            ],
            "CONFIRMED",
        )
        self.assertTrue(result["promise_branch"]["promise_or_plan"])
        self.assertTrue(
            result["follow_through_branch"]["follow_through_observed"]
        )

    def test_equivalent_evaluation_deduplicates_after_verification(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["verification"]["ok"])

    def test_later_follow_through_creates_new_receipt_and_preserves_pending_receipt(self):
        pending = self.evaluate(follow_through_branch=None)
        completed = self.evaluate()
        self.assertNotEqual(pending["evaluation_id"], completed["evaluation_id"])
        self.assertEqual(pending["result_state"], "PROMISE_PENDING_FOLLOW_THROUGH")
        self.assertEqual(
            completed["result_state"],
            "LINKED_FOLLOW_THROUGH_RELIABILITY_EVIDENCE",
        )
        self.assertTrue(
            self.engine.verify_evaluation(pending["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.engine.verify_evaluation(completed["evaluation_id"])["ok"]
        )

    def test_changed_source_creates_new_receipt(self):
        first = self.evaluate()
        changed_follow = self.follow(
            branch_id="follow-2",
            source_ref="C04:2026-09-25:follow-through:corrected",
        )
        second = self.evaluate(follow_through_branch=changed_follow)
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.engine.verify_evaluation(second["evaluation_id"])["ok"]
        )

    def test_current_and_historical_horizons_are_separate(self):
        current = self.evaluate(horizon_kind="CURRENT")
        historical = self.evaluate(horizon_kind="HISTORICAL")
        self.assertNotEqual(current["evaluation_id"], historical["evaluation_id"])
        self.assertEqual(current["horizon_kind"], "CURRENT")
        self.assertEqual(historical["horizon_kind"], "HISTORICAL")
        self.assertFalse(
            historical["metadata"]["historical_signal_can_self_promote_current"]
        )

    def test_tamper_detection_blocks_deduplicated_readback(self):
        first = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE implementation_reliability_evaluations
                SET reliability_signal_kind='PENDING'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("reliability_signal_kind_mismatch", verification["errors"])
        self.assertIn("source_manifest_sha256_mismatch", verification["errors"])
        with self.assertRaisesRegex(
            RuntimeError,
            "existing evaluation readback verification failed",
        ):
            self.evaluate()

    def test_evaluation_does_not_mutate_relational_state(self):
        before = self.store.state(self.relation_id)
        self.evaluate()
        after = self.store.state(self.relation_id)
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])

    def test_authority_and_scope_firewalls_are_explicit(self):
        result = self.evaluate()
        metadata = result["metadata"]
        self.assertTrue(metadata["reliability_signal_remains_context"])
        self.assertFalse(metadata["reliability_signal_is_current_hidden_state_fact"])
        self.assertFalse(metadata["reliability_signal_is_relationship_state"])
        self.assertFalse(metadata["reliability_signal_is_formal_selection"])
        self.assertFalse(metadata["reliability_signal_is_enactment"])
        self.assertFalse(metadata["reliability_signal_is_consent"])
        self.assertFalse(metadata["evaluation_mutates_context_records"])
        self.assertFalse(metadata["evaluation_mutates_relationship_state"])
        self.assertFalse(metadata["evaluation_mutates_wall_state"])
        self.assertFalse(metadata["evaluation_mutates_gate_state"])
        self.assertFalse(metadata["evaluation_mutates_consent"])
        self.assertFalse(metadata["evaluation_mutates_behavioral_selection"])
        self.assertFalse(metadata["evaluation_mutates_formal_selection"])
        self.assertFalse(metadata["evaluation_mutates_enactment"])
        self.assertFalse(metadata["evaluation_mutates_calibration"])
        self.assertFalse(metadata["evaluation_mutates_current_hidden_state"])

    def test_list_filters_and_required_identity_validation(self):
        current = self.evaluate()
        historical = self.evaluate(
            horizon_kind="HISTORICAL",
            promise_branch=self.promise(
                branch_id="promise-historical",
                link_key="history-thread",
            ),
            follow_through_branch=self.follow(
                branch_id="follow-historical",
                link_key="history-thread",
            ),
        )
        current_rows = self.engine.list_evaluations(
            self.relation_id,
            horizon_kind="CURRENT",
            link_key="update-thread-1",
        )
        historical_rows = self.engine.list_evaluations(
            self.relation_id,
            horizon_kind="HISTORICAL",
            link_key="history-thread",
        )
        self.assertEqual(
            [row["evaluation_id"] for row in current_rows],
            [current["evaluation_id"]],
        )
        self.assertEqual(
            [row["evaluation_id"] for row in historical_rows],
            [historical["evaluation_id"]],
        )
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                horizon_kind="CURRENT",
                promise_branch=self.promise(),
            )
        with self.assertRaisesRegex(ValueError, "CURRENT or HISTORICAL"):
            self.evaluate(horizon_kind="FUTURE")


if __name__ == "__main__":
    unittest.main()
