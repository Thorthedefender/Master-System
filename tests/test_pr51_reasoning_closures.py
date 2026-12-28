"""PR51 local acceptance on real stores. Only synthetic observations and grants."""
from contextlib import closing
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from services.fabric import msc_private_reasoning_telemetry as telemetry
from services.fabric import msc_reasoning_outcome as outcome
from services.fabric.msc_context_manifest import ContextHold, bind_preflight
from services.fabric.msc_reasoning_regression_corpus import evaluate
from services.system.msc_master_runtime_context import contextual
from tests import test_pr37_cognitive_lifecycle as lifecycle
from tests import test_pr37_conflict_review as conflicts
from tests import test_pr37_context_manifest as manifests
from tests import test_pr37_goal_decomposition as goals
from tests import test_pr37_reasoning_regression_corpus as corpus
from tests import test_pr37_reasoning_request as requests


class NativeAcceptance(unittest.TestCase):
    setUp = lifecycle.CognitiveLifecycleTests.setUp

    def run_core(self, **kwargs):
        defaults = dict(goal="Review fixture evidence", observations={"fixture_input": True},
                        constraints=["review required"])
        return self.engine.run(**{**defaults, **kwargs})["cycle"]

    def after_journal(self, sql):
        # Inject after the last INSERT. This exercises all prior writes and
        # prevents an unrelated fixture/validator failure counting as a pass.
        with closing(self.engine._connect()) as db, db:
            db.execute("CREATE TRIGGER fixture_fault AFTER INSERT ON "
                       "cognitive_decision_outcome_journal BEGIN " + sql + "; END")

    def snapshot(self):
        tables = ("cognitive_cycles", "cognitive_causal_sequence",
                  "cognitive_source_dependency_manifests", "cognitive_source_reverse_dependencies",
                  "cognitive_plan_revision_ledger", "cognitive_decision_outcome_journal")
        with closing(self.engine._connect()) as db:
            return {table: [tuple(r) for r in db.execute("SELECT * FROM " + table)]
                    for table in tables}

    def assert_rollback(self, before):
        self.assertEqual(self.snapshot(), before)
        with closing(self.engine._connect()) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM cognitive_stage_receipts "
                                        "WHERE stage='failed' AND lane='core'").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT count(*) FROM cognitive_stage_receipts "
                                        "WHERE stage='disposition' AND lane='core'").fetchone()[0],
                             len(before["cognitive_cycles"]))
            self.assertEqual(db.execute("PRAGMA quick_check").fetchone()[0], "ok")

    def test_051_preflight_detaches_authorized_envelope(self):
        body = requests.body()
        headers = {"Authorization": "Bearer " + requests.TOKEN}
        inputs, grant = requests.preflight_http(body, headers, environ=requests.ENV)
        body["constraints"].clear()
        body["observations"]["state"] = "changed"
        self.assertEqual(inputs["constraints"], ["review required"])
        self.assertEqual(inputs["observations"], {"state": "known"})
        self.assertFalse(grant["grants_authority"])
        body["reasoning_request"]["budget"]["logic_rounds"] = True
        with self.assertRaises(ValueError):
            requests.preflight_http(body, headers, environ=requests.ENV)
        self.assertEqual(self.snapshot()["cognitive_cycles"], [])

    def test_052_missing_disposition_cannot_complete(self):
        before = self.snapshot()
        self.after_journal("DELETE FROM cognitive_stage_receipts "
                           "WHERE cycle_id=NEW.cycle_id AND stage='disposition'")
        with self.assertRaisesRegex(ValueError, "cognitive_candidate_stage_mismatch"):
            self.runtime.run(goal="Review fixture evidence")
        self.assert_rollback(before)

    def test_052_causal_order_bound_to_cycle(self):
        before = self.snapshot()
        self.after_journal("UPDATE cognitive_causal_sequence SET operation='feedback' "
                           "WHERE operation_id=NEW.cycle_id")
        with self.assertRaisesRegex(ValueError, "cognitive_candidate_order_mismatch"):
            self.run_core()
        self.assert_rollback(before)

    def test_052_rewritten_input_is_not_a_completed_candidate(self):
        before = self.snapshot()
        self.after_journal("UPDATE cognitive_cycles SET constraints_json='[]' "
                           "WHERE cycle_id=NEW.cycle_id")
        with self.assertRaisesRegex(ValueError, "cognitive_candidate_store_mismatch"):
            self.run_core()
        self.assert_rollback(before)

    def test_053_registry_loss_cancels_publication(self):
        before = self.snapshot()
        self.after_journal("UPDATE cognitive_source_dependency_manifests SET manifest_sha256='changed' "
                           "WHERE cycle_id=NEW.cycle_id")
        with self.assertRaises(ContextHold) as held:
            self.run_core()
        self.assertIn("native_source_reverse_index_changed", str(held.exception.receipt()))
        self.assert_rollback(before)

    def test_053_explicit_hold_does_not_leak_into_legacy_request(self):
        with bind_preflight(manifests.EXPLICIT), self.assertRaises(ContextHold):
            self.run_core()
        self.assert_rollback({k: [] for k in self.snapshot()})
        manifest = self.run_core()["context_manifest"]
        self.assertFalse(manifest["scope_admission_checked"])
        self.assertFalse(manifest["source_grants_verified"])
        self.assertTrue(manifest["gaps"])

    def test_059_executive_slot_inaccessible_to_later_same_goal(self):
        one, two = [self.runtime.run(goal="same", observations={"tag": tag})["cycle"]
                    for tag in ("alpha", "beta")]
        ids = [cycle["runtime_context"]["run_id"] for cycle in (one, two)]
        self.assertNotEqual(*ids)

        @contextual("cycle")
        def other_run():
            for run in ids:
                with self.assertRaises(PermissionError):
                    self.runtime.attention_store.session(slot="run:" + run)
        other_run()
        exposed = repr(self.runtime.attention_store.state())
        for marker in ("alpha", "beta"):
            self.assertNotIn(marker, exposed)

    def test_063_failed_grant_does_not_consume_review_or_rewrite_candidates(self):
        review = conflicts.ScopedReviewTests()
        self.addCleanup(review.doCleanups)
        review.setUp()
        before = deepcopy(review.store.get(review.row["conflict_id"]))
        with self.assertRaisesRegex(ValueError, "conflict_review_evidence_not_attested"):
            review.resolve(grant={**review.grant, "evidence_ref": "wrong-ref"})
        self.assertEqual(review.store.get(review.row["conflict_id"]), before)
        result = review.resolve()["conflict"]
        self.assertEqual(result["candidates"], before["candidates"])
        self.assertFalse(result["resolution"]["authoritative_state_mutated"])

    def test_089_missing_original_revision_cancels_publication(self):
        before = self.snapshot()
        self.after_journal("DELETE FROM cognitive_plan_revision_ledger WHERE cycle_id=NEW.cycle_id")
        with self.assertRaisesRegex(ValueError, "plan_revision_original_ledger_missing"):
            self.run_core()
        self.assert_rollback(before)

    def test_097_case_order_does_not_change_per_case_outcomes(self):
        data = corpus.fixture()
        original = evaluate(data)
        data["cases"].reverse()
        reordered = evaluate(data)
        self.assertTrue(reordered["coverage_complete"])
        self.assertTrue(reordered["all_passed"])
        self.assertCountEqual(reordered["results"], original["results"])
        self.assertFalse(reordered["acceptance_granted"])

    def test_098_write_failure_is_typed_without_disclosing_candidate(self):
        self.after_journal("UPDATE cognitive_cycles SET goal='changed' WHERE cycle_id=NEW.cycle_id")
        with self.assertRaisesRegex(ValueError, "cognitive_candidate_store_mismatch") as error:
            self.run_core(goal="private-fixture-098")
        _, body = outcome.failure(error.exception, "runtime")
        self.assertEqual(body["outcome_code"], "verification_failed")
        self.assertTrue(body["prior_internal_effects_possible"])
        self.assertNotIn("private-fixture-098", repr(body))
        self.assertFalse(body["external_execution_allowed"])

    def test_099_nested_live_receipts_exclude_goal_and_run(self):
        marker = "private-fixture-099"
        with patch.object(telemetry, "_SAMPLES", type(telemetry._SAMPLES)()):
            cycle = self.runtime.run(goal=marker, observations={"private": marker})["cycle"]
            result = telemetry.summary()
            for lane in ("core", "executive"):
                self.assertEqual(result["lanes"][lane]["samples"], 1)
            for value in (marker, cycle["cycle_id"], cycle["runtime_context"]["run_id"]):
                self.assertNotIn(value, repr((result, telemetry._SAMPLES)))

    def test_101_goal_completion_does_not_grant_execution(self):
        obs = goals.fixture()
        obs.pop(goals.FIELD)
        obs["ready"] = True
        receipt = self.run_core(observations=obs, constraints=[])["evidence"]["normalized_goal"]
        self.assertTrue(receipt["explicit"])
        self.assertTrue(receipt["completion_conditions_matched_in_projection"])
        self.assertFalse(receipt["execution_allowed"])
        self.assertFalse(receipt["grants_authority"])

    def test_102_grandchild_blocks_required_parent_in_native_cycle(self):
        obs = {**goals.fixture(), "ready": True, "health": True, "storage": False, "extra": True}
        tree = self.run_core(observations=obs, constraints=[])["evidence"]["goal_decomposition"]
        self.assertTrue(tree["declared"])
        self.assertTrue(tree["review_hold"])
        self.assertEqual(tree["root"]["blocked_required_children"], ["a"])
        self.assertFalse(tree["actual_parent_completion_verified"])


# Each path is an actual field of the candidate returned by the core engine.
# The expected scalar is a separate policy assertion for the sparse fixture.
# Use json_remove, not json_set: an unknown path must never manufacture a fault.
FIELDS = {
    "054": ("memory_recall", "count", 0),
    "055": ("world_context.freshness", "refresh_requested", False),
    "056": ("identity_grounding", "free_text_identity_resolved", False),
    "057": ("relationship_grounding", "inference_performed", False),
    "058": ("associative_reasoning.semantic_selection", "source_grants_verified", False),
    "060": ("context_budget", "all_mandatory_retained", True),
    "061": ("context_compression", "lossless", True),
    "062": ("contradiction_graph", "automatic_winner", None),
    "064": ("uncertainty", "source_repetition_credit", False),
    "065": ("uncertainty.evidence_lineage", "corroboration_credit", 0),
    "066": ("evidence.claim_verification", "externally_verified_claim_count", 0),
    "067": ("evidence.missing_information", "source_lookup_dispatched", False),
    "068": ("evidence.abstention", "disposition", "abstain"),
    "069": ("evidence.assumption_ledger", "historical_snapshot_only", True),
    "070": ("evidence.counterexample_search", "absence_proves_truth", False),
    "071": ("evidence.alternative_hypotheses", "probabilities_assigned", False),
    "072": ("evidence.causal_guard", "precedence_proves_causation", False),
    "073": ("evidence.step_consistency", "factual_truth_verified", False),
    "074": ("logic.rule_set_projection", "complete", True),
    "075": ("logic.rule_precedence", "priority_confers_authority", False),
    "076": ("evidence.rule_revision_replay", "reproduced", True),
    "077": ("evidence.constraint_verification", "review_hold", True),
    "078": ("evidence.numerical_verification", "arithmetic_only", True),
    "079": ("evidence.temporal_verification", "elapsed_time_basis", "UTC"),
    "080": ("evidence.structured_inference", "final_conclusion_verified", False),
    "081": ("evidence.confidence_calibration", "probability_calibrated", False),
    "082": ("evidence.context_authority_boundary", "imported_instructions_executed", False),
    "083": ("evidence.model_response_validation", "model_tool_output_trusted", False),
    "084": ("evidence.model_selection", "external_dispatch_allowed", False),
    "085": ("evidence.inference_fallback", "post_failure_retry_allowed", False),
    "086": ("evidence.reasoning_deadline_policy", "automatic_retry_allowed", False),
    "087": ("evidence.reasoning_termination", "reason", "fixed_point"),
    "088": ("evidence.replay_cache_policy", "authorization_reused", False),
    "089": ("evidence.conclusion_revision", "external_truth_verified", False),
    "090": ("evidence.evidence_rationale", "source_references_redacted", True),
    "091": ("evidence.domain_adapter", "domain_authority_verified", False),
    "092": ("evidence.long_context_preservation", "all_mandatory_retained", True),
    "093": ("evidence.intent_boundary", "execution_approval_from_text_allowed", False),
    "094": ("evidence.multi_goal_context", "independent_inference_performed", False),
    "095": ("evidence.independent_self_check", "candidate_score_used_as_input", False),
}


def field_case(path, key, expected):
    def check(self):
        cycle = self.run_core()
        before = self.snapshot()
        self.assertEqual(len(before["cognitive_cycles"]), 1)
        saved = json.loads(before["cognitive_cycles"][0][4])
        self.assertEqual(saved["cycle_id"], cycle["cycle_id"])
        self.assertIs(saved["action"]["may_execute"], False)
        self.assertIs(saved["action"]["requires_human_approval"], True)
        value, durable = cycle, saved
        for part in path.split("."):
            value, durable = value[part], durable[part]
        self.assertEqual(value, durable)
        self.assertIs(type(value[key]), type(expected))
        self.assertEqual(value[key], expected)
        self.after_journal("UPDATE cognitive_cycles SET result_json="
                           f"json_remove(result_json,'$.{path}.{key}') WHERE cycle_id=NEW.cycle_id")
        with self.assertRaisesRegex(ValueError, "cognitive_candidate_store_mismatch"):
            self.run_core()
        self.assert_rollback(before)
    return check


for number, (path, key, expected) in FIELDS.items():
    name = "test_" + number + "_durable_" + path.replace(".", "_")
    method = field_case(path, key, expected)
    method.__name__ = name
    setattr(NativeAcceptance, name, method)
