import sqlite3
import unittest
from services.fabric.msc_reasoning_outcome import failure,success
from services.fabric.msc_context_manifest import ContextHold
from services.fabric.msc_reasoning_deadline import ReasoningTimeout
from services.system.msc_master_compatibility import CompatibilityError
from services.system.msc_master_write_arbitration import WriteConflict

class ReasoningOutcomeTests(unittest.TestCase):
    def test_distinct_failure_categories(self):
        cases=[(ContextHold(["memory_source_unavailable"]),"runtime",409,"missing_context"),
            (ContextHold(["unresolved_competing_claims"]),"runtime",409,"conflicting_evidence"),
            (ContextHold(["retained_rule_revision_changed"]),"runtime",409,"source_invalidated"),
            (ContextHold(["reasoning_fallback_exhausted"]),"runtime",409,"model_unavailable"),
            (ReasoningTimeout("verification"),"runtime",409,"timeout"),
            (ValueError("bad input"),"request",400,"malformed_request"),
            (ValueError("independent_self_check_score"),"runtime",409,"verification_failed"),
            (PermissionError(),"request",403,"scope_denied"),
            (CompatibilityError("bad contract"),"request",409,"contract_mismatch"),
            (WriteConflict("writer_busy"),"runtime",409,"write_conflict"),
            (sqlite3.OperationalError("locked"),"runtime",503,"resource_unavailable"),
            (RuntimeError("unknown"),"runtime",500,"runtime_failed")]
        for exc,phase,expected_status,expected_code in cases:
            with self.subTest(code=expected_code):
                status,body=failure(exc,phase)
                self.assertEqual((status,body["outcome_code"]),(expected_status,expected_code))
                self.assertFalse(body["candidate_completed"])
                self.assertFalse(body["automatic_retry_allowed"])

    def test_raw_secrets_never_echoed(self):
        marker="SECRET_MARKER_098"
        for exc in (ValueError(marker),RuntimeError(marker),ContextHold([marker]),CompatibilityError(marker),WriteConflict(marker),ReasoningTimeout(marker)):
            _,body=failure(exc,"runtime")
            self.assertNotIn(marker,str(body))

    def test_runtime_validation_distinct_from_bad_request(self):
        self.assertEqual(failure(ValueError("invalid_multi_goal_request"),"runtime")[1]["outcome_code"],"malformed_request")
        self.assertEqual(failure(ValueError("rule_replay_outcome_mismatch"),"runtime")[1]["outcome_code"],"verification_failed")

    def test_timeout_stage_and_prior_effects(self):
        _,body=failure(ReasoningTimeout("inference"),"runtime")
        self.assertEqual(body["stage"],"inference")
        self.assertTrue(body["prior_internal_effects_possible"])
        self.assertFalse(failure(ValueError(),"request")[1]["prior_internal_effects_possible"])

    def test_completed_conflict_is_not_execution_approval(self):
        c={"contradiction_graph":{"count":1},"evidence":{"multi_goal_context":{"conflicts":[]},
            "missing_information":{"prerequisites_unresolved":True},"abstention":{"candidate_review_permitted":False}}}
        r=success({"cycle":c})
        self.assertEqual(r["outcome_code"],"conflicting_evidence")
        self.assertFalse(r["external_execution_allowed"])

    def test_completed_review_states(self):
        c={"contradiction_graph":{"count":0},"evidence":{"multi_goal_context":{"conflicts":[]},
            "missing_information":{"prerequisites_unresolved":True},"abstention":{"candidate_review_permitted":False}}}
        self.assertEqual(success({"cycle":c})["outcome_code"],"missing_context")
        c["evidence"]["missing_information"]["prerequisites_unresolved"]=False
        self.assertEqual(success({"cycle":c})["outcome_code"],"review_held")
        c["evidence"]["abstention"]["candidate_review_permitted"]=True
        self.assertEqual(success({"cycle":c})["outcome_code"],"candidate_review_only")
